"""Security misconfiguration analysis: headers, CORS, cookies, TLS, disclosure."""

from __future__ import annotations

import socket
import ssl
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

from .guard import guarded_open_connection
from .http_client import HttpClient, Response
from .models import Evidence, Finding
from .utils import url_host


SECURITY_HEADERS = {
    "strict-transport-security": {
        "title": "Missing HTTP Strict Transport Security (HSTS)",
        "severity": "low",
        "impact": "Downgrade and cookie-hijacking attacks become easier on hostile networks.",
        "remediation": "Send `Strict-Transport-Security: max-age=31536000; includeSubDomains` over HTTPS.",
    },
    "content-security-policy": {
        "title": "Missing Content-Security-Policy",
        "severity": "low",
        "impact": "Absent CSP removes a defense-in-depth control against script injection.",
        "remediation": "Define a restrictive Content-Security-Policy and report-only rollout before enforcement.",
    },
    "x-content-type-options": {
        "title": "Missing X-Content-Type-Options: nosniff",
        "severity": "informational",
        "impact": "Some browsers may MIME-sniff responses, enabling certain content-type confusion attacks.",
        "remediation": "Send `X-Content-Type-Options: nosniff`.",
    },
    "referrer-policy": {
        "title": "Missing Referrer-Policy",
        "severity": "informational",
        "impact": "Sensitive URL data can leak to third parties through the Referer header.",
        "remediation": "Send `Referrer-Policy: strict-origin-when-cross-origin` (or stricter).",
    },
    "permissions-policy": {
        "title": "Missing Permissions-Policy",
        "severity": "informational",
        "impact": "Powerful browser features are not explicitly restricted.",
        "remediation": "Send a Permissions-Policy that disables unused features.",
    },
    "x-frame-options": {
        "title": "Missing X-Frame-Options / frame-ancestors",
        "severity": "low",
        "impact": "The page may be framed, enabling clickjacking if no CSP frame-ancestors is set.",
        "remediation": "Send `X-Frame-Options: DENY` or a CSP `frame-ancestors` directive.",
        "skip_if_header": "content-security-policy",
    },
}


def analyze(
    url: str,
    client: HttpClient,
    *,
    origin: str = "https://vulnhunter.invalid",
    check_tls: bool = True,
) -> list[Finding]:
    findings: list[Finding] = []
    resp = client.get(url)
    if resp.status == 0:
        return findings

    headers = {k.lower(): v for k, v in resp.headers.items()}
    host = url_host(url)

    findings.extend(_security_headers(resp, headers, host))
    findings.extend(_cors(url, client, headers, origin))
    findings.extend(_cookies(resp, headers, host))
    findings.extend(_server_disclosure(resp, headers, host))
    if check_tls and urlsplit(url).scheme == "https":
        tls = check_tls_config(host, scope=client.scope)
        if tls.get("finding"):
            findings.append(tls["finding"])
    return findings


def _security_headers(resp: Response, headers: dict[str, str], host: str) -> list[Finding]:
    out: list[Finding] = []
    csp = headers.get("content-security-policy", "")
    for name, meta in SECURITY_HEADERS.items():
        if name in headers:
            if name == "x-frame-options":
                continue
            continue
        skip_if = meta.get("skip_if_header")
        if skip_if and headers.get(skip_if):
            continue
        # HSTS only applies to HTTPS
        if name == "strict-transport-security" and not resp.url.startswith("https://"):
            continue
        if name == "x-frame-options" and "frame-ancestors" in csp:
            continue
        out.append(
            Finding(
                title=meta["title"],
                category="misconfiguration",
                severity=meta["severity"],
                confidence=0.95,
                status="informational" if meta["severity"] == "informational" else "candidate",
                asset=host,
                endpoint=resp.url,
                method="GET",
                description=(
                    f"The response from {resp.url} does not include the `{name}` security header. "
                    "This is an observation about hardening; it is only exploitable in combination with "
                    "another weakness."
                ),
                impact=meta["impact"],
                remediation=meta["remediation"],
                agent="misconfiguration",
                tags=["headers", "hardening"],
                evidence=[
                    Evidence(
                        kind="http",
                        title=f"Response headers for {resp.url}",
                        request=f"GET {resp.url}",
                        response=_header_dump(resp),
                    )
                ],
            )
        )
    return out


def _cors(url: str, client: HttpClient, headers: dict[str, str], origin: str) -> list[Finding]:
    out: list[Finding] = []
    probe = client.get(url, headers={"Origin": origin})
    h = {k.lower(): v for k, v in probe.headers.items()}
    acao = h.get("access-control-allow-origin", "")
    acac = h.get("access-control-allow-credentials", "").lower()
    if not acao:
        return out

    reflected = acao == origin or acao == "*"
    if not reflected:
        return out

    if acao == "*" and acac == "true":
        severity, title = "medium", "CORS misconfiguration: wildcard origin with credentials"
    elif acao == origin and acac == "true":
        severity, title = "high", "CORS misconfiguration: arbitrary origin reflected with credentials"
    elif acao == origin:
        severity, title = "medium", "CORS misconfiguration: arbitrary origin reflected"
    else:
        severity, title = "low", "Permissive CORS policy (wildcard origin)"
        if not _cors_sensitive_endpoint(url, probe):
            return out

    out.append(
        Finding(
            title=title,
            category="cors",
            severity=severity,
            confidence=0.65 if acac == "true" else 0.5,
            status="needs_review",
            asset=url_host(url),
            endpoint=url,
            method="GET",
            description=(
                f"A request with `Origin: {origin}` returned `Access-Control-Allow-Origin: {acao}`"
                + (f" and `Access-Control-Allow-Credentials: {acac}`" if acac else "")
                + ". If this endpoint serves authenticated or sensitive data, a malicious origin may read it."
            ),
            impact=(
                "A cross-origin attacker page could read responses from this endpoint on behalf of a logged-in "
                "victim, potentially exposing account data or enabling actions gated only by CORS."
            ),
            preconditions="Victim must visit the attacker page while authenticated; endpoint must return sensitive data.",
            remediation=(
                "Allow only trusted, exact origins. Never reflect arbitrary Origin values. Do not combine "
                "`Access-Control-Allow-Origin: *` with credentials."
            ),
            agent="misconfiguration",
            tags=["cors"],
            evidence=[
                Evidence(
                    kind="http",
                    title="CORS probe",
                    request=f"GET {url}\\nOrigin: {origin}",
                    response=_header_dump(probe),
                )
            ],
        )
    )
    return out


def _cors_sensitive_endpoint(url: str, resp: Response) -> bool:
    path = urlsplit(url).path.lower()
    markers = ("api", "account", "user", "profile", "admin", "me", "session", "token", "billing", "order")
    if any(m in path for m in markers):
        return True
    ctype = resp.header("content-type").lower()
    return "json" in ctype and resp.status == 200


def _cookies(resp: Response, headers: dict[str, str], host: str) -> list[Finding]:
    out: list[Finding] = []
    raw = [v for k, v in resp.raw_headers if k.lower() == "set-cookie"]
    if not raw and headers.get("set-cookie"):
        raw = [headers["set-cookie"]]
    for cookie in raw:
        name = cookie.split("=", 1)[0].strip() if "=" in cookie else "cookie"
        low = cookie.lower()
        problems: list[str] = []
        if "secure" not in low:
            problems.append("missing Secure")
        if "httponly" not in low:
            problems.append("missing HttpOnly")
        if "samesite" not in low:
            problems.append("missing SameSite")
        if not problems:
            continue
        severity = "low" if ("Secure" in problems and "HttpOnly" in problems) else "informational"
        out.append(
            Finding(
                title=f"Cookie `{name}` missing security attributes",
                category="misconfiguration",
                severity=severity,
                confidence=0.9,
                status="informational" if severity == "informational" else "candidate",
                asset=host,
                endpoint=resp.url,
                method="GET",
                description=f"Set-Cookie for `{name}` has {', '.join(problems)}.",
                impact="Weak cookie attributes increase exposure to session theft or CSRF, depending on the cookie's role.",
                remediation="Set `Secure`, `HttpOnly` and an explicit `SameSite` attribute on sensitive cookies.",
                agent="misconfiguration",
                tags=["cookies", "session"],
                evidence=[Evidence(kind="http", title="Set-Cookie", response=cookie)],
            )
        )
    return out


def _server_disclosure(resp: Response, headers: dict[str, str], host: str) -> list[Finding]:
    out: list[Finding] = []
    disclosed = []
    for h in ("server", "x-powered-by", "x-aspnet-version", "x-generator"):
        value = headers.get(h)
        if value and any(ch.isdigit() for ch in value):
            disclosed.append(f"{h}: {value}")
    if disclosed:
        out.append(
            Finding(
                title="Version information disclosed in response headers",
                category="information-disclosure",
                severity="informational",
                confidence=0.95,
                status="informational",
                asset=host,
                endpoint=resp.url,
                method="GET",
                description="Responses disclose software versions: " + "; ".join(disclosed),
                impact="Version disclosure helps attackers target known vulnerabilities but is not exploitable alone.",
                remediation="Remove or genericize version headers (Server, X-Powered-By, X-AspNet-Version).",
                agent="misconfiguration",
                tags=["info-disclosure", "headers"],
                evidence=[Evidence(kind="http", title="Disclosing headers", response="\n".join(disclosed))],
            )
        )
    return out


def check_tls_config(host: str, port: int = 443, scope=None) -> dict[str, Any]:
    result: dict[str, Any] = {"host": host, "port": port, "ok": False}
    if scope is None:
        result["error"] = "scope guard unavailable (refusing unguarded connection)"
        return result
    try:
        ctx = ssl.create_default_context()
        sock = guarded_open_connection(scope, host, port, timeout=10)
        with ctx.wrap_socket(sock, server_hostname=host) as tls:
            cert = tls.getpeercert()
            result.update(
                {
                    "ok": True,
                    "version": tls.version(),
                    "cipher": tls.cipher()[0] if tls.cipher() else "",
                    "subject": dict(x[0] for x in cert.get("subject", [])),
                    "issuer": dict(x[0] for x in cert.get("issuer", [])),
                    "not_after": cert.get("notAfter", ""),
                    "subject_alt_names": [v for k, v in cert.get("subjectAltName", []) if k == "DNS"],
                }
            )
    except Exception as exc:  # noqa: BLE001
        result["error"] = str(exc)
        return result

    version = result.get("version", "")
    if version in ("TLSv1", "TLSv1.1"):
        result["finding"] = Finding(
            title=f"Obsolete TLS version negotiated ({version})",
            category="tls",
            severity="medium",
            confidence=0.9,
            status="candidate",
            asset=host,
            endpoint=f"https://{host}:{port}/",
            description=f"The server negotiated {version}, which is deprecated and considered insecure.",
            impact="Deprecated TLS versions have known cryptographic weaknesses and are disallowed by modern compliance baselines.",
            remediation="Disable TLS 1.0/1.1 and require TLS 1.2+ with strong cipher suites.",
            agent="misconfiguration",
            tags=["tls"],
            evidence=[Evidence(kind="tls", title="TLS handshake", notes=str(result))],
        )

    not_after = result.get("not_after", "")
    if not_after:
        try:
            expiry = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
            days = (expiry - datetime.now(timezone.utc)).days
            result["days_to_expiry"] = days
            if days < 0:
                result["finding"] = Finding(
                    title="Expired TLS certificate",
                    category="tls",
                    severity="medium",
                    confidence=0.95,
                    status="candidate",
                    asset=host,
                    endpoint=f"https://{host}:{port}/",
                    description=f"The TLS certificate expired on {not_after}.",
                    impact="Browsers and clients will reject the certificate, and users may be trained to bypass warnings.",
                    remediation="Renew and deploy the certificate before expiry; automate renewal.",
                    agent="misconfiguration",
                    tags=["tls"],
                    evidence=[Evidence(kind="tls", title="Certificate", notes=str(result))],
                )
        except ValueError:
            pass
    return result


def _header_dump(resp: Response) -> str:
    lines = [f"HTTP/1.1 {resp.status} {resp.reason}"]
    lines.extend(f"{k}: {v}" for k, v in resp.raw_headers)
    lines.append("")
    lines.append(resp.excerpt(1500))
    return "\n".join(lines)
