"""Scope-guarded HTTP client with rate limiting, retries and audit logging."""

from __future__ import annotations

import ipaddress
import json
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

from .audit import AuditLog
from .authorization import AuthorizationService, normalize_profile
from .guard import GuardedConnectError, build_guarded_opener, validate_resolved_ip
from .rate_limit import BudgetExceeded, RateLimiter, RequestCancelled, RequestGovernor
from .scope import Scope, ScopeViolation
from .url_policy import TargetValidationError, normalize_url
from .utils import human_duration, is_private_host, strip_port, url_host


SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
STATE_CHANGING = {"POST", "PUT", "PATCH", "DELETE"}


@dataclass
class Response:
    url: str
    status: int
    reason: str = ""
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""
    elapsed: float = 0.0
    redirect_chain: list[str] = field(default_factory=list)
    error: str = ""
    blocked: bool = False
    reason_code: str = ""
    raw_headers: list[tuple[str, str]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 400

    def header(self, name: str, default: str = "") -> str:
        name = name.lower()
        for k, v in self.headers.items():
            if k.lower() == name:
                return v
        return default

    @property
    def text(self) -> str:
        encoding = "utf-8"
        ctype = self.header("content-type")
        if "charset=" in ctype:
            encoding = ctype.split("charset=", 1)[1].split(";", 1)[0].strip() or "utf-8"
        try:
            return self.body.decode(encoding, errors="replace")
        except LookupError:
            return self.body.decode("utf-8", errors="replace")

    def json(self) -> Any:
        try:
            return json.loads(self.text)
        except (json.JSONDecodeError, ValueError):
            return None

    def excerpt(self, limit: int = 2000) -> str:
        text = self.text
        return text if len(text) <= limit else text[:limit] + "\n... [truncated]"

    def request_line(self, method: str) -> str:
        return f"{method.upper()} {urllib.parse.urlsplit(self.url).path or '/'} HTTP/1.1"


def _build_opener(scope: Scope, verify_tls: bool) -> urllib.request.OpenerDirector:
    # Every connection is scope/egress-guarded and pinned to a validated address;
    # proxies are disabled; redirects are never followed automatically.
    return build_guarded_opener(scope, verify_tls)


def _origin_key(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


class HttpClient:
    def __init__(
        self,
        scope: Scope,
        audit: AuditLog,
        *,
        user_agent: str = "VulnHunter/1.0",
        timeout: float = 15.0,
        max_retries: int = 2,
        max_redirects: int = 5,
        max_body_bytes: int = 2 * 1024 * 1024,
        verify_tls: bool = True,
        follow_redirects: bool = False,
        allow_state_changing: bool = False,
        rps: float | None = None,
        block_private_unless_scoped: bool = True,
        profile: str | None = None,
        authorization: AuthorizationService | None = None,
        budget: RequestGovernor | None = None,
        scope_loader: Callable[[], Scope] | None = None,
        cancel_event: threading.Event | None = None,
        deadline_monotonic: float | None = None,
        max_requests_per_run: int | None = None,
    ) -> None:
        self.scope = scope
        self.audit = audit
        self.user_agent = user_agent
        self.timeout = timeout
        self.max_retries = max(0, max_retries)
        self.max_redirects = max(0, max_redirects)
        self.max_body_bytes = max_body_bytes
        self.verify_tls = verify_tls
        self.follow_redirects = follow_redirects
        self.allow_state_changing = bool(allow_state_changing)
        self.block_private_unless_scoped = block_private_unless_scoped
        requested_profile = profile if profile not in (None, "") else (scope.execution_profile or "")
        if not requested_profile:
            requested_profile = "controlled_proof" if self.allow_state_changing else "active_safe"
        self.profile = normalize_profile(requested_profile) or requested_profile
        self.cancel_event = cancel_event
        self.deadline_monotonic = deadline_monotonic
        self.required_headers = {
            str(k).strip(): str(v).strip()
            for k, v in getattr(scope, "required_headers", {}).items()
            if str(k).strip() and str(v).strip()
        }
        self.required_user_agent_contains = list(
            getattr(scope, "required_user_agent_contains", []) or []
        )
        self.limiter = RateLimiter(rps if rps is not None else scope.rps)
        self.authorization = authorization or AuthorizationService(
            scope,
            profile=self.profile,
            scope_loader=scope_loader,
        )
        if budget is None:
            max_requests = max_requests_per_run
            if max_requests is None:
                max_requests = scope.max_requests_per_run or 2000
            budget = RequestGovernor(
                max_requests=max_requests,
                max_requests_per_minute=scope.max_requests_per_minute,
                max_concurrency=scope.concurrency,
            )
        self.budget = budget
        self._opener = _build_opener(scope, verify_tls)

    # -- public ------------------------------------------------------------
    def get(self, url: str, **kwargs: Any) -> Response:
        return self.request("GET", url, **kwargs)

    def head(self, url: str, **kwargs: Any) -> Response:
        return self.request("HEAD", url, **kwargs)

    def options(self, url: str, **kwargs: Any) -> Response:
        return self.request("OPTIONS", url, **kwargs)

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        body: bytes | str | None = None,
        follow_redirects: bool | None = None,
        timeout: float | None = None,
        max_body_bytes: int | None = None,
        allow_state_changing: bool | None = None,
    ) -> Response:
        method = method.upper()
        state_changing_ok = (
            self.allow_state_changing if allow_state_changing is None else bool(allow_state_changing)
        )
        follow = self.follow_redirects if follow_redirects is None else follow_redirects
        chain: list[str] = []
        current_url = url
        current_method = method
        current_body = body
        hops = 0

        while True:
            try:
                current_url = normalize_url(current_url)
            except TargetValidationError as exc:
                self.audit.request(
                    current_method,
                    str(current_url),
                    allowed=False,
                    reason=exc.reason,
                    host="",
                    reason_code=exc.code,
                    profile=self.profile,
                )
                return Response(
                    url=str(current_url),
                    status=0,
                    error=f"BLOCKED ({exc.code}): {exc.reason}",
                    blocked=True,
                    reason_code=exc.code,
                    headers={},
                    redirect_chain=chain,
                )

            decision = self.authorization.authorize(
                current_url,
                method=current_method,
                allow_state_changing=state_changing_ok,
                deadline_monotonic=self.deadline_monotonic,
            )
            if not decision.allowed:
                self.audit.request(
                    current_method,
                    current_url,
                    allowed=False,
                    reason=decision.reason,
                    host=decision.host,
                    reason_code=decision.reason_code,
                    profile=decision.profile,
                )
                return Response(
                    url=current_url,
                    status=0,
                    error=f"BLOCKED ({decision.reason_code}): {decision.reason}",
                    blocked=True,
                    reason_code=decision.reason_code,
                    headers={},
                    redirect_chain=chain,
                )

            egress_block = self._egress_guard(current_url)
            if egress_block:
                self.audit.request(
                    current_method,
                    current_url,
                    allowed=False,
                    reason=egress_block,
                    host=url_host(current_url),
                    reason_code="egress_blocked",
                    profile=decision.profile,
                )
                return Response(
                    url=current_url,
                    status=0,
                    error=f"BLOCKED (egress_blocked): {egress_block}",
                    blocked=True,
                    reason_code="egress_blocked",
                    headers={},
                    redirect_chain=chain,
                )

            try:
                self.limiter.wait(_origin_key(current_url), cancel_event=self.cancel_event)
            except RequestCancelled as exc:
                self.audit.request(
                    current_method,
                    current_url,
                    allowed=False,
                    reason=str(exc),
                    host=url_host(current_url),
                    reason_code="cancelled",
                    profile=decision.profile,
                )
                return Response(
                    url=current_url,
                    status=0,
                    error=f"BLOCKED (cancelled): {exc}",
                    blocked=True,
                    reason_code="cancelled",
                    headers={},
                    redirect_chain=chain,
                )
            response = self._single_request(
                current_method,
                current_url,
                headers=headers,
                body=current_body,
                timeout=timeout if timeout is not None else self.timeout,
                max_body_bytes=max_body_bytes if max_body_bytes is not None else self.max_body_bytes,
                state_changing_ok=state_changing_ok,
            )
            response.redirect_chain = list(chain)
            if response.blocked:
                return response

            if not follow or response.status not in (301, 302, 303, 307, 308):
                return response

            location = response.header("location")
            if not location:
                return response
            next_url = urllib.parse.urljoin(current_url, location)
            chain.append(current_url)
            hops += 1
            if hops > self.max_redirects:
                response.error = "maximum redirects exceeded"
                return response
            if next_url in chain:
                response.error = "redirect loop detected"
                return response

            # 303 always becomes GET; 301/302 historically become GET
            if response.status in (301, 302, 303) and current_method not in ("GET", "HEAD"):
                current_method = "GET"
                current_body = None
            current_url = next_url

    # -- internals ---------------------------------------------------------
    def _single_request(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str] | None,
        body: bytes | str | None,
        timeout: float,
        max_body_bytes: int,
        state_changing_ok: bool = False,
    ) -> Response:
        ua = self.user_agent
        missing_ua = [tok for tok in self.required_user_agent_contains if tok.lower() not in ua.lower()]
        if missing_ua:
            ua = f"{ua} ({' '.join(missing_ua)})"
        hdrs = {"User-Agent": ua, "Accept": "*/*", "Connection": "close"}
        if headers:
            hdrs.update({k: v for k, v in headers.items()})
        # Program-mandated headers are applied last and cannot be overridden or
        # dropped by an agent or caller-supplied header map.
        for name, value in self.required_headers.items():
            for existing in [k for k in hdrs if k.lower() == name.lower()]:
                del hdrs[existing]
            hdrs[name] = value
        data = body.encode("utf-8") if isinstance(body, str) else body
        req = urllib.request.Request(url, method=method, headers=hdrs, data=data)

        attempts = self.max_retries + 1
        last_error = ""
        start = time.monotonic()
        for attempt in range(attempts):
            decision = self.authorization.authorize(
                url,
                method=method,
                allow_state_changing=state_changing_ok,
                deadline_monotonic=self.deadline_monotonic,
            )
            if not decision.allowed:
                self.audit.request(
                    method,
                    url,
                    allowed=False,
                    reason=decision.reason,
                    host=decision.host,
                    reason_code=decision.reason_code,
                    profile=decision.profile,
                )
                return Response(
                    url=url,
                    status=0,
                    error=f"BLOCKED ({decision.reason_code}): {decision.reason}",
                    blocked=True,
                    reason_code=decision.reason_code,
                    headers={},
                )
            if self.cancel_event is not None and self.cancel_event.is_set():
                return self._cancelled_response(url, decision.profile, method=method)
            effective_timeout = timeout
            if self.deadline_monotonic is not None:
                remaining = self.deadline_monotonic - time.monotonic()
                if remaining <= 0:
                    self.audit.request(
                        method,
                        url,
                        allowed=False,
                        reason="task deadline exceeded",
                        host=url_host(url),
                        reason_code="deadline_exceeded",
                        profile=decision.profile,
                    )
                    return Response(
                        url=url,
                        status=0,
                        error="BLOCKED (deadline_exceeded): task deadline exceeded",
                        blocked=True,
                        reason_code="deadline_exceeded",
                        headers={},
                    )
                effective_timeout = min(timeout, remaining)
            try:
                with self.budget.slot(
                    cancel_event=self.cancel_event,
                    deadline_monotonic=self.deadline_monotonic,
                ):
                    try:
                        with self._opener.open(req, timeout=effective_timeout) as resp:
                            raw = resp.read(max_body_bytes + 1)[:max_body_bytes]
                            elapsed = time.monotonic() - start
                            out = Response(
                                url=url,
                                status=getattr(resp, "status", resp.getcode()),
                                reason=getattr(resp, "reason", ""),
                                headers=dict(resp.headers.items()),
                                raw_headers=list(resp.headers.items()),
                                body=raw,
                                elapsed=elapsed,
                            )
                            self.audit.request(
                                method,
                                url,
                                allowed=True,
                                status=out.status,
                                bytes_seen=len(raw),
                                host=url_host(url),
                                reason_code="ok",
                                profile=decision.profile,
                            )
                            return out
                    except urllib.error.HTTPError as exc:
                        raw = b""
                        try:
                            raw = exc.read(max_body_bytes + 1)[:max_body_bytes]
                        except Exception:  # noqa: BLE001
                            raw = b""
                        elapsed = time.monotonic() - start
                        out = Response(
                            url=url,
                            status=exc.code,
                            reason=str(exc.reason),
                            headers=dict(exc.headers.items()) if exc.headers else {},
                            raw_headers=list(exc.headers.items()) if exc.headers else [],
                            body=raw,
                            elapsed=elapsed,
                        )
                        self.audit.request(
                            method,
                            url,
                            allowed=True,
                            status=out.status,
                            bytes_seen=len(raw),
                            host=url_host(url),
                            reason_code="ok",
                            profile=decision.profile,
                        )
                        if out.status in (429, 500, 502, 503, 504) and attempt < attempts - 1:
                            if self._wait_retry(_retry_delay(out, attempt)):
                                return self._cancelled_response(url, decision.profile, method=method)
                            continue
                        return out
                    except GuardedConnectError as exc:
                        self.audit.request(
                            method,
                            url,
                            allowed=False,
                            reason=str(exc),
                            host=url_host(url),
                            reason_code="egress_blocked",
                            profile=decision.profile,
                        )
                        return Response(
                            url=url,
                            status=0,
                            error=f"BLOCKED (egress_blocked): {exc}",
                            blocked=True,
                            reason_code="egress_blocked",
                            headers={},
                        )
                    except RequestCancelled as exc:
                        return self._cancelled_response(
                            url, decision.profile, str(exc), method=method
                        )
                    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as exc:
                        last_error = str(getattr(exc, "reason", exc))
                        if attempt < attempts - 1:
                            if self._wait_retry(min(2 ** attempt, 5)):
                                return self._cancelled_response(url, decision.profile, method=method)
                            continue
                    except (ssl.SSLError, ssl.CertificateError) as exc:
                        last_error = f"TLS error: {exc}"
                        break
            except RequestCancelled as exc:
                return self._cancelled_response(url, decision.profile, str(exc), method=method)
            except BudgetExceeded as exc:
                self.audit.request(
                    method,
                    url,
                    allowed=False,
                    reason=str(exc),
                    host=url_host(url),
                    reason_code=exc.reason_code,
                    profile=decision.profile,
                )
                return Response(
                    url=url,
                    status=0,
                    error=f"BLOCKED ({exc.reason_code}): {exc}",
                    blocked=True,
                    reason_code=exc.reason_code,
                    headers={},
                )

        elapsed = time.monotonic() - start
        self.audit.request(
            method,
            url,
            allowed=True,
            error=last_error,
            host=url_host(url),
            reason_code="ok",
            profile=self.profile,
        )
        return Response(url=url, status=0, error=last_error, elapsed=elapsed, headers={})

    def _wait_retry(self, delay: float) -> bool:
        if self.cancel_event is not None:
            return self.cancel_event.wait(delay)
        time.sleep(delay)
        return False

    def _cancelled_response(
        self,
        url: str,
        profile: str,
        message: str = "request was cancelled",
        *,
        method: str = "GET",
    ) -> Response:
        self.audit.request(
            method,
            url,
            allowed=False,
            reason=message,
            host=url_host(url),
            reason_code="cancelled",
            profile=profile,
        )
        return Response(
            url=url,
            status=0,
            error=f"BLOCKED (cancelled): {message}",
            blocked=True,
            reason_code="cancelled",
            headers={},
        )

    def probe(self, url: str, **kwargs: Any) -> Response:
        """HEAD, falling back to GET when the server does not implement HEAD."""
        resp = self.head(url, **kwargs)
        if resp.status in (400, 405, 501) or resp.status == 0:
            resp = self.get(url, **kwargs)
        return resp

    def _egress_guard(self, url: str) -> str | None:
        """Independent network-level egress check (DNS-rebinding / SSRF defense).

        Resolves the URL hostname and validates every resolved address through the
        same policy used by the pinned connection guard. No hostname is exempt:
        loopback/private require ``scope.local_lab`` and link-local/metadata
        addresses are always denied.
        """
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname or ""
        if not host:
            return "unparseable host"
        try:
            ipaddress.ip_address(host)
            return validate_resolved_ip(self.scope, host)
        except ValueError:
            pass
        try:
            infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            return f"DNS resolution failed for {host}: {exc}"
        ips = [info[4][0] for info in infos]
        if not ips:
            return f"no address for {host}"
        for ip in ips:
            reason = validate_resolved_ip(self.scope, str(ip))
            if reason:
                return f"host {host} resolves to {reason}"
        return None


def _retry_delay(resp: Response, attempt: int) -> float:
    retry_after = resp.header("retry-after")
    if retry_after:
        try:
            return min(float(retry_after), 30.0)
        except ValueError:
            pass
    return min(2.0 ** attempt, 10.0)


def client_from_config(
    scope: Scope,
    audit: AuditLog,
    config: dict[str, Any],
    *,
    scope_loader: Callable[[], Scope] | None = None,
    cancel_event: threading.Event | None = None,
) -> HttpClient:
    http = config.get("http", {})
    safety = config.get("safety", {})
    profile = str(safety.get("execution_profile") or "") or None
    max_requests = int(
        scope.max_requests_per_run
        or safety.get("max_requests_per_run")
        or 2000
    )
    max_concurrency = scope.concurrency
    cfg_concurrency = safety.get("global_concurrency")
    if cfg_concurrency:
        max_concurrency = min(max_concurrency, int(cfg_concurrency))
    max_rpm = scope.max_requests_per_minute
    cfg_rpm = safety.get("max_requests_per_minute")
    if cfg_rpm:
        max_rpm = min(max_rpm, int(cfg_rpm))
    budget = RequestGovernor(
        max_requests=max_requests,
        max_requests_per_minute=max_rpm,
        max_concurrency=max_concurrency,
    )
    return HttpClient(
        scope,
        audit,
        user_agent=http.get("user_agent", "VulnHunter/1.0"),
        timeout=float(scope.timeout or http.get("timeout_seconds", 15)),
        max_retries=int(scope.max_retries if scope.max_retries is not None else http.get("max_retries", 2)),
        max_redirects=int(http.get("max_redirects", 5)),
        max_body_bytes=int(http.get("max_body_bytes", 2 * 1024 * 1024)),
        verify_tls=bool(http.get("verify_tls", True)),
        follow_redirects=bool(http.get("follow_redirects", False)),
        allow_state_changing=bool(safety.get("allow_state_changing_methods", False)),
        rps=float(scope.rps or 0),
        profile=profile,
        budget=budget,
        scope_loader=scope_loader,
        cancel_event=cancel_event,
    )
