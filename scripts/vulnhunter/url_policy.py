"""Deterministic target canonicalization and URL safety checks.

Outbound requests must use an unambiguous HTTP(S) URL. These checks reject
userinfo, control characters, malformed IP literals, encoded path traversals,
and other parser-differential tricks before scope or authorization decisions are
made. Scope matching receives the canonical URL produced here.
"""

from __future__ import annotations

import ipaddress
import re
from urllib.parse import unquote, urlsplit, urlunsplit


class TargetValidationError(ValueError):
    """Raised when a target cannot be safely canonically normalized."""

    def __init__(self, reason: str, code: str = "invalid_target") -> None:
        super().__init__(reason)
        self.reason = reason
        self.code = code


_CONTROL_RE = re.compile(r"[\x00-\x20\x7f]")
_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_NUMERIC_HOST_RE = re.compile(r"^(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+))*$", re.I)


def _reject(reason: str, code: str = "invalid_target") -> None:
    raise TargetValidationError(reason, code)


def canonical_ipliteral(host: str) -> str | None:
    """Return a canonical IP string when *host* is a literal IP, else None."""
    raw = host.strip()
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    try:
        ip = ipaddress.ip_address(raw)
    except ValueError:
        return None
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return str(ip)


def normalize_hostname(host: str) -> str:
    """Validate and canonicalize a DNS hostname or IP literal."""
    if not isinstance(host, str):
        _reject("host is not a string")
    h = host.strip()
    if not h:
        _reject("empty host")
    if any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in h) or "\\" in h or "/" in h or "@" in h:
        _reject("host contains a forbidden character")
    if "%" in h:
        _reject("percent-encoded host is not allowed")
    ip = canonical_ipliteral(h)
    if ip is not None:
        return ip
    if _NUMERIC_HOST_RE.match(h):
        _reject("non-canonical numeric IP literal is not allowed")
    h = h.rstrip(".")
    if not h:
        _reject("empty host")
    try:
        ascii_host = h.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        _reject(f"invalid internationalized hostname: {exc}")
    if len(ascii_host) > 253:
        _reject("hostname is too long")
    labels = ascii_host.split(".")
    if any(not label or len(label) > 63 or not _LABEL_RE.match(label) for label in labels):
        _reject("invalid hostname label")
    if ascii_host in {"localhost", "localhost.localdomain"} or ascii_host.endswith(".localhost") or ascii_host.endswith(".local"):
        return ascii_host
    return ascii_host


def _validate_path(path: str) -> str:
    path = path or "/"
    if "\\" in path:
        _reject("backslash in path is not allowed")
    lowered = path.lower()
    if "%25" in lowered:
        _reject("double-encoded path is not allowed")
    if "%2f" in lowered or "%5c" in lowered:
        _reject("encoded path separator is not allowed")
    decoded = unquote(path)
    if _CONTROL_RE.search(decoded):
        _reject("encoded control character in path is not allowed")
    if "\\" in decoded:
        _reject("encoded backslash in path is not allowed")
    if any(part in (".", "..") for part in path.split("/")):
        _reject("dot-segment path traversal is not allowed")
    if any(part in (".", "..") for part in decoded.split("/")):
        _reject("encoded dot-segment path traversal is not allowed")
    if not path.startswith("/"):
        path = "/" + path
    return path


def normalize_url(raw: str) -> str:
    """Return a canonical absolute http(s) URL or raise TargetValidationError."""
    if not isinstance(raw, str):
        _reject("target URL must be a string")
    s = raw.strip()
    if not s:
        _reject("empty target URL")
    if _CONTROL_RE.search(s):
        _reject("control character or whitespace in URL is not allowed")
    if "\\" in s:
        _reject("backslash in URL is not allowed")
    try:
        parts = urlsplit(s)
    except ValueError as exc:
        _reject(f"malformed URL: {exc}")
    scheme = (parts.scheme or "").lower()
    if scheme not in ("http", "https"):
        _reject("only http and https URLs are allowed")
    if not parts.netloc:
        _reject("URL has no host")
    if "@" in parts.netloc or "\\" in parts.netloc:
        _reject("userinfo in URL is not allowed")
    netloc = parts.netloc
    if netloc.startswith("["):
        if "]" not in netloc:
            _reject("malformed IPv6 host literal")
        host_part, rest = netloc[1:].split("]", 1)
    else:
        host_part, sep, port_part = netloc.partition(":")
        rest = (":" + port_part) if sep else ""
        if ":" in port_part:
            _reject("malformed host/port")
    if "%" in host_part:
        _reject("percent-encoded host is not allowed")
    host = normalize_hostname(host_part)
    port: int | None = None
    if rest:
        if not rest.startswith(":") or not rest[1:].isdigit():
            _reject("malformed port")
        port = int(rest[1:])
        if port < 1 or port > 65535:
            _reject("port is out of range")
    try:
        # Accessing .port also rejects malformed numeric ports consistently.
        parsed_port = parts.port
    except ValueError as exc:
        _reject(f"malformed port: {exc}")
    if parsed_port is not None and port != parsed_port:
        _reject("ambiguous port")
    path = _validate_path(parts.path)
    query = parts.query
    if query:
        if _CONTROL_RE.search(unquote(query)):
            _reject("control character in query is not allowed")
    host_out = f"[{host}]" if ":" in host else host
    netloc_out = host_out + (f":{port}" if port is not None else "")
    return urlunsplit((scheme, netloc_out, path, query, ""))


def normalize_target(target: str) -> tuple[str, str]:
    """Return ``(canonical_host, canonical_url)`` for a scope-check target.

    Absolute http(s) URLs are strictly normalized. Bare host[/path] targets are
    normalized as https URLs for matching, preserving the legacy scope CLI syntax.
    """
    if not isinstance(target, str):
        _reject("target must be a string")
    t = target.strip()
    if not t:
        _reject("empty target")
    if "://" in t:
        url = normalize_url(t)
    elif t.startswith("//"):
        _reject("scheme-relative URLs are not allowed")
    else:
        # Bare host syntax: reject userinfo/control/backslash before normalizing.
        if _CONTROL_RE.search(t) or "\\" in t or "@" in t:
            _reject("invalid bare target")
        url = normalize_url("https://" + t)
    parts = urlsplit(url)
    host = normalize_hostname(parts.hostname or "")
    return host, url
