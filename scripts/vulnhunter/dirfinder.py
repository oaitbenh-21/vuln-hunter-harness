"""Safe content and directory discovery with filtering and soft-404 handling."""

from __future__ import annotations

import random
import re
import string
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin, urlsplit

from .config import Workspace
from .http_client import HttpClient
from .models import Evidence, Finding
from .storage import Store
from .utils import ensure_dir, html_title, read_text, url_host, write_text


SENSITIVE_EXTENSIONS = (
    ".bak", ".backup", ".old", ".orig", ".save", ".swp", ".tmp",
    ".sql", ".db", ".sqlite", ".dump",
    ".zip", ".tar", ".tar.gz", ".tgz", ".rar", ".7z",
    ".env", ".ini", ".conf", ".config", ".yml", ".yaml",
    ".log", ".pem", ".key", ".p12", ".pfx",
)

SENSITIVE_MARKERS = {
    ".git": ("Exposed .git directory", "high"),
    ".svn": ("Exposed .svn directory", "medium"),
    ".env": ("Exposed environment file", "high"),
    "swagger": ("Exposed API documentation (Swagger)", "informational"),
    "api-docs": ("Exposed API documentation", "informational"),
    "openapi": ("Exposed OpenAPI specification", "informational"),
    "graphql": ("GraphQL endpoint exposed", "informational"),
    "phpinfo": ("PHP information disclosure page", "medium"),
    "admin": ("Administrative interface reachable", "informational"),
    "manager": ("Application manager interface reachable", "informational"),
    "console": ("Management console reachable", "informational"),
    "debug": ("Debug endpoint reachable", "low"),
    "actuator": ("Spring Actuator endpoint reachable", "medium"),
    "backup": ("Backup path reachable", "medium"),
    "dump": ("Potential data dump path reachable", "medium"),
}


@dataclass
class DirResult:
    url: str
    status: int
    length: int
    title: str = ""
    content_type: str = ""
    location: str = ""
    interesting: str = ""
    severity: str = ""
    soft_404: bool = False
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


@dataclass
class DirScan:
    base_url: str
    results: list[DirResult] = field(default_factory=list)
    tested: int = 0
    blocked: int = 0
    baseline: list[dict[str, Any]] = field(default_factory=list)

    def hits(self) -> list[DirResult]:
        return [r for r in self.results if not r.soft_404 and r.status and not r.error]

    def interesting(self) -> list[DirResult]:
        return [r for r in self.results if r.interesting]


def load_wordlist(path: str) -> list[str]:
    entries: list[str] = []
    for line in read_text(path).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        entries.append(line.lstrip("/"))
    return entries


def _random_path(length: int = 12) -> str:
    alphabet = string.ascii_lowercase + string.digits
    return "".join(random.choice(alphabet) for _ in range(length))


def _baseline(base_url: str, client: HttpClient, samples: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for _ in range(max(1, samples)):
        url = urljoin(base_url.rstrip("/") + "/", f"vh-{_random_path()}")
        resp = client.get(url, headers={"Accept": "text/html,*/*"})
        out.append(
            {
                "url": url,
                "status": resp.status,
                "length": len(resp.body),
                "title": html_title(resp.text),
            }
        )
    return out


def _is_soft_404(resp, baseline: list[dict[str, Any]], tolerance: float = 0.02) -> bool:
    if not baseline:
        return False
    length = len(resp.body)
    title = html_title(resp.text)
    for b in baseline:
        if resp.status != b["status"]:
            continue
        base_len = b["length"] or 1
        if abs(length - base_len) / max(base_len, 1) <= tolerance:
            return True
        if title and title == b.get("title") and resp.status == 200:
            return True
    return False


def _classify(path: str, resp) -> tuple[str, str]:
    low_path = path.lower()
    for marker, (label, severity) in SENSITIVE_MARKERS.items():
        if marker in low_path:
            return label, severity
    for ext in SENSITIVE_EXTENSIONS:
        if low_path.endswith(ext):
            return f"Potentially sensitive file ({ext}) reachable", "medium"
    body = resp.text[:20000]
    if "Index of /" in body or "<title>Index of" in body:
        return "Directory listing enabled", "low"
    return "", ""


def discover(
    base_url: str,
    wordlist: list[str],
    client: HttpClient,
    *,
    extensions: list[str] | None = None,
    status_allow: list[int] | None = None,
    exclude_lengths: list[int] | None = None,
    match_regex: str = "",
    exclude_regex: str = "",
    concurrency: int = 3,
    max_urls: int = 2000,
    soft_404_samples: int = 2,
) -> DirScan:
    if "://" not in base_url:
        base_url = "https://" + base_url
    base_url = base_url.rstrip("/") + "/"
    extensions = extensions or [""]
    status_allow = status_allow or [200, 204, 301, 302, 307, 401, 403, 405]
    exclude_lengths = set(exclude_lengths or [])
    match_re = re.compile(match_regex) if match_regex else None
    exclude_re = re.compile(exclude_regex) if exclude_regex else None

    scan = DirScan(base_url=base_url)
    scan.baseline = _baseline(base_url, client, soft_404_samples)

    paths: list[str] = []
    for entry in wordlist:
        for ext in extensions:
            candidate = entry if not ext else entry.rstrip("/") + ext
            if entry.endswith("/") and ext:
                candidate = entry + ext.lstrip(".")
            paths.append(candidate)
    paths = list(dict.fromkeys(paths))[:max_urls]

    def test(path: str) -> DirResult | None:
        url = urljoin(base_url, path.lstrip("/"))
        decision = client.scope.check(url)
        if not decision.allowed:
            return None
        # Use HEAD for sensitive file extensions so we do not download secrets.
        method = "HEAD" if any(path.lower().endswith(e) for e in SENSITIVE_EXTENSIONS) else "GET"
        resp = client.request(method, url, headers={"Accept": "*/*"})
        if resp.blocked:
            return None
        length = int(resp.header("content-length") or len(resp.body) or 0)
        result = DirResult(
            url=url,
            status=resp.status,
            length=length,
            title="" if method == "HEAD" else html_title(resp.text),
            content_type=resp.header("content-type"),
            location=resp.header("location"),
            error=resp.error,
        )
        if resp.status not in status_allow:
            return result
        if length in exclude_lengths:
            return result
        if exclude_re and exclude_re.search(resp.text[:20000]):
            return result
        if match_re and not match_re.search(resp.text[:20000]):
            return result
        if method != "HEAD" and _is_soft_404(resp, scan.baseline):
            result.soft_404 = True
            return result
        label, severity = _classify(path, resp)
        result.interesting = label
        result.severity = severity
        return result

    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        futures = {pool.submit(test, p): p for p in paths}
        for fut in as_completed(futures):
            scan.tested += 1
            try:
                result = fut.result()
            except Exception as exc:  # noqa: BLE001
                scan.results.append(DirResult(url=futures[fut], status=0, error=str(exc)))
                continue
            if result is not None:
                scan.results.append(result)
    scan.results.sort(key=lambda r: (r.status == 0, -(r.length or 0), r.url))
    return scan


def findings_from_scan(scan: DirScan) -> list[Finding]:
    out: list[Finding] = []
    for r in scan.interesting():
        if not r.interesting:
            continue
        severity = r.severity or "informational"
        confidence = 0.7
        if severity in ("high", "medium"):
            confidence = 0.6  # existence confirmed; exploitability still needs review
        out.append(
            Finding(
                title=r.interesting,
                category="exposure",
                severity=severity,
                confidence=confidence,
                status="needs_review" if severity != "informational" else "informational",
                asset=url_host(r.url),
                endpoint=r.url,
                method="GET",
                description=(
                    f"Path discovery found `{r.url}` returning HTTP {r.status} "
                    f"({r.length} bytes, {r.content_type or 'unknown content-type'})."
                ),
                impact=(
                    "Exposed files or interfaces can leak source code, configuration, credentials or data. "
                    "This candidate must be reviewed to confirm the content is sensitive and accessible to "
                    "the assessed identity."
                ),
                remediation=(
                    "Remove the exposed resource from the web root, require authentication, and deny access "
                    "at the reverse proxy."
                ),
                agent="dir_finder",
                tags=["content-discovery", "exposure"],
                evidence=[
                    Evidence(
                        kind="http",
                        title="Discovery hit",
                        request=f"GET {r.url}" if not any(r.url.lower().endswith(e) for e in SENSITIVE_EXTENSIONS) else f"HEAD {r.url}",
                        response=f"HTTP {r.status}\ncontent-type: {r.content_type}\ncontent-length: {r.length}\nlocation: {r.location}",
                    )
                ],
            )
        )
    return out


def run(
    ws: Workspace,
    store: Store,
    client: HttpClient,
    *,
    base_url: str,
    wordlist_path: str,
    extensions: list[str] | None = None,
    concurrency: int = 3,
    max_urls: int = 2000,
    match_regex: str = "",
    exclude_regex: str = "",
) -> dict[str, Any]:
    ensure_dir(ws.endpoints_dir)
    entries = load_wordlist(wordlist_path)
    scan = discover(
        base_url,
        entries,
        client,
        extensions=extensions,
        concurrency=concurrency,
        max_urls=max_urls,
        match_regex=match_regex,
        exclude_regex=exclude_regex,
    )
    host = url_host(scan.base_url)
    payload = {
        "base_url": scan.base_url,
        "tested": scan.tested,
        "hits": [r.to_dict() for r in scan.hits()],
        "interesting": [r.to_dict() for r in scan.interesting()],
        "baseline": scan.baseline,
    }
    store.write_json(f"endpoints/dirs-{host}.json", payload)
    lines = [f"{r.status}\t{r.length}\t{r.url}\t{r.interesting}" for r in scan.hits()]
    write_text(ws.endpoints_dir / f"dirs-{host}.txt", "\n".join(lines) + ("\n" if lines else ""))

    findings = findings_from_scan(scan)
    if findings:
        store.add_findings(findings)
    store.mark_module("dir_finder", "done", host=host, tested=scan.tested, hits=len(scan.hits()))
    return payload
