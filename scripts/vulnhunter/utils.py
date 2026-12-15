"""Small shared helpers: path handling, ids, slugs, time, redaction."""

from __future__ import annotations

import contextlib
import hashlib
import html
import os
import re
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def utc_now() -> str:
    """ISO-8601 UTC timestamp with a trailing Z."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def slugify(value: str, max_len: int = 60) -> str:
    value = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip().lower())
    value = re.sub(r"-{2,}", "-", value).strip("-._")
    return (value or "item")[:max_len]


def stable_id(*parts: Any, length: int = 12) -> str:
    """Deterministic short id from arbitrary parts."""
    joined = "\x00".join(str(p) for p in parts)
    return hashlib.sha256(joined.encode("utf-8", "replace")).hexdigest()[:length]


def finding_id(title: str, asset: str = "", category: str = "") -> str:
    return "vh-" + stable_id(title.strip().lower(), asset.strip().lower(), category.strip().lower())


def ensure_dir(path: os.PathLike[str] | str) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def read_text(path: os.PathLike[str] | str, default: str = "") -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return default


def write_text(path: os.PathLike[str] | str, content: str) -> Path:
    """Write a file atomically (temp file + rename) so a crash never leaves a
    half-written JSON/evidence file behind. All VulnHunter state goes through this."""
    p = Path(path)
    ensure_dir(p.parent)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=f".{p.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.replace(tmp, p)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    return p


def uniq(items: Iterable[Any]) -> list[Any]:
    seen: set[Any] = set()
    out: list[Any] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def normalize_host(host: str) -> str:
    host = host.strip().lower().rstrip(".")
    if host.startswith("[") and "]" in host:
        host = host[1 : host.index("]")]
    return host


def strip_port(host: str) -> str:
    host = normalize_host(host)
    if host.count(":") == 1:
        return host.split(":", 1)[0]
    return host


def url_host(url: str) -> str:
    try:
        return normalize_host(urlparse(url).hostname or "")
    except ValueError:
        return ""


def host_in_cidr(host: str, cidr: str) -> bool:
    import ipaddress

    try:
        return ipaddress.ip_address(host) in ipaddress.ip_network(cidr, strict=False)
    except ValueError:
        return False


def is_private_host(host: str) -> bool:
    import ipaddress

    h = strip_port(host)
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        return h in {"localhost", "localhost.localdomain"} or h.endswith(".local")

    if ip.version == 6:
        # IPv4-mapped (::ffff:a.b.c.d) and IPv4-compatible (::a.b.c.d) forms are
        # IPv4 addresses in disguise; evaluate their private-ness as IPv4 so they
        # cannot be used to smuggle a loopback/RFC1918 address past the guard.
        mapped = ip.ipv4_mapped
        if mapped is not None:
            ip = mapped
        elif 1 < int(ip) < 2**32:
            ip = ipaddress.IPv4Address(int(ip))

    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def redact_secrets(text: str) -> str:
    """Mask obvious credentials before writing evidence to disk."""
    patterns = [
        (r"(?i)(authorization:\s*(?:bearer|basic|token)\s+)([A-Za-z0-9._~+/=-]{8,})", r"\1<redacted>"),
        (r"(?i)(cookie:\s*)([^\n]+)", r"\1<redacted>"),
        (r'(?i)("(?:password|passwd|secret|api[_-]?key|token|authorization)"\s*:\s*")([^"]{4,})(")', r"\1<redacted>\3"),
        (r"(?i)([?&](?:password|passwd|secret|api[_-]?key|token|access_token|id_token)=)([^&\s]{4,})", r"\1<redacted>"),
        (r"(?i)(x-api-key:\s*)([^\s]+)", r"\1<redacted>"),
    ]
    out = text
    for pat, repl in patterns:
        out = re.sub(pat, repl, out)
    return out


def safe_filename(value: str, max_len: int = 120) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", value)
    return value[:max_len].strip("._") or "file"


def truncate(value: str, limit: int = 4000) -> str:
    if len(value) <= limit:
        return value
    return value[:limit] + f"\n... [truncated {len(value) - limit} chars]"


def html_title(body: str) -> str:
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", body)
    if not m:
        return ""
    return html.unescape(re.sub(r"\s+", " ", m.group(1))).strip()[:200]


def human_duration(seconds: float) -> str:
    if seconds < 1:
        return f"{int(seconds * 1000)}ms"
    return f"{seconds:.2f}s"


class Timer:
    def __enter__(self) -> "Timer":
        self.start = time.monotonic()
        return self

    def __exit__(self, *exc: object) -> None:
        self.elapsed = time.monotonic() - self.start
