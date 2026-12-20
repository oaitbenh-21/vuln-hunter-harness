"""Program scope parsing and the deterministic authorization guard.

Every outbound request in VulnHunter passes through :class:`ScopeGuard`. The guard
is intentionally conservative: when the program is not explicitly authorized, or a
host does not match an in-scope pattern (and is not excluded), the request is
denied. Exclusions always win over inclusions.
"""

from __future__ import annotations

import fnmatch
import ipaddress
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse

from .url_policy import TargetValidationError, normalize_target

from .utils import (
    host_in_cidr,
    is_private_host,
    normalize_host,
    read_text,
    strip_port,
    url_host,
)


IN_SCOPE_HEADINGS = ("in scope", "in-scope", "allowed", "targets", "assets", "included")
OUT_SCOPE_HEADINGS = ("out of scope", "out-of-scope", "excluded", "prohibited", "not in scope", "deny")


@dataclass
class ScopeDecision:
    allowed: bool
    reason: str
    host: str = ""
    matched_pattern: str = ""
    reason_code: str = ""

    def __bool__(self) -> bool:
        return self.allowed

    def to_dict(self) -> dict[str, object]:
        return {
            "allowed": self.allowed,
            "reason": self.reason,
            "reason_code": self.reason_code,
            "host": self.host,
            "matched_pattern": self.matched_pattern,
        }


@dataclass
class Scope:
    program: str = ""
    platform: str = ""
    authorized: bool = False
    authorization_reference: str = ""
    in_scope: list[str] = field(default_factory=list)
    out_of_scope: list[str] = field(default_factory=list)
    rules: list[str] = field(default_factory=list)
    forbidden_actions: list[str] = field(default_factory=list)
    rps: float = 5.0
    concurrency: int = 3
    max_requests_per_minute: int = 120
    max_retries: int = 2
    timeout: float = 15.0
    notes: str = ""
    # Program-mandated request headers / User-Agent constraints. When set, the
    # guarded HTTP client injects them on every request and they cannot be
    # overridden by an agent or CLI header flag.
    required_headers: dict[str, str] = field(default_factory=dict)
    required_user_agent_contains: list[str] = field(default_factory=list)
    # Elevated-risk deny rules (e.g. customer-owned infrastructure / IP space).
    # Evaluated after out_of_scope and before in_scope; never overridable.
    deny_hosts: list[str] = field(default_factory=list)
    deny_cidrs: list[str] = field(default_factory=list)
    source_files: list[str] = field(default_factory=list)
    # Execution profile and lifecycle controls. Empty profile means the engine
    # chooses a safe default (active_safe unless a legacy caller explicitly
    # enables state-changing methods).
    execution_profile: str = ""
    local_lab: bool = False
    revoked: bool = False
    revocation_reason: str = ""
    authorization_expires_at: str = ""
    max_requests_per_run: int = 0

    # -- parsing -----------------------------------------------------------
    @classmethod
    def from_directory(cls, program_dir: str | Path) -> "Scope":
        d = Path(program_dir)
        if not d.exists():
            raise FileNotFoundError(f"Program directory not found: {d}")

        scope_json = d / "scope.json"
        if scope_json.exists():
            return cls.from_json(scope_json)

        scope = cls()
        scope.program = d.name
        scope.source_files = []
        for name in ("program.md", "scope.md", "out_of_scope.md", "rules.md"):
            f = d / name
            if not f.exists():
                continue
            scope.source_files.append(str(f))
            text = _strip_html_comments(read_text(f))
            if name == "out_of_scope.md":
                scope.out_of_scope.extend(_parse_bullets(text, default_section="out"))
            elif name == "rules.md":
                scope.rules.extend(_parse_bullets(text, default_section="rules"))
                scope.forbidden_actions.extend(_parse_bullets(text, default_section="forbidden"))
            elif name == "program.md":
                meta = _parse_meta(text)
                scope.program = meta.get("program", scope.program) or scope.program
                scope.platform = meta.get("platform", scope.platform)
                scope.notes = text
            else:  # scope.md
                scope.in_scope.extend(_parse_bullets(text, default_section="in"))
                scope.out_of_scope.extend(_parse_scoped_bullets(text, OUT_SCOPE_HEADINGS))
                meta = _parse_meta(text)
                scope.authorized = _as_bool(meta.get("authorized"), scope.authorized)
                scope.authorization_reference = meta.get(
                    "authorization_reference", scope.authorization_reference
                )
                scope.program = meta.get("program", scope.program) or scope.program
                scope.platform = meta.get("platform", scope.platform)
                scope.rps = float(meta.get("rps", scope.rps))
                scope.concurrency = int(meta.get("concurrency", scope.concurrency))
                scope.max_requests_per_minute = int(
                    meta.get("max_requests_per_minute", meta.get("max_rpm", scope.max_requests_per_minute))
                )
                scope.max_retries = int(meta.get("max_retries", scope.max_retries))
                scope.timeout = float(meta.get("timeout", scope.timeout))
                scope.execution_profile = meta.get("execution_profile", scope.execution_profile)
                scope.local_lab = _as_bool(meta.get("local_lab", scope.local_lab), scope.local_lab)
                scope.revoked = _as_bool(meta.get("revoked", scope.revoked), scope.revoked)
                scope.revocation_reason = meta.get("revocation_reason", scope.revocation_reason)
                scope.authorization_expires_at = meta.get(
                    "authorization_expires_at", scope.authorization_expires_at
                )
                if "max_requests_per_run" in meta:
                    scope.max_requests_per_run = int(meta["max_requests_per_run"])

        scope.in_scope = _clean_patterns(scope.in_scope)
        scope.out_of_scope = _clean_patterns(scope.out_of_scope)
        return scope

    @classmethod
    def from_json(cls, path: str | Path) -> "Scope":
        data = json.loads(read_text(path) or "{}")
        scope = cls(
            program=data.get("program", ""),
            platform=data.get("platform", ""),
            authorized=bool(data.get("authorized", False)),
            authorization_reference=data.get("authorization_reference", ""),
            in_scope=list(data.get("in_scope", [])),
            out_of_scope=list(data.get("out_of_scope", [])),
            rules=list(data.get("rules", [])),
            forbidden_actions=list(data.get("forbidden_actions", [])),
            rps=float(data.get("rps", 5.0)),
            concurrency=int(data.get("concurrency", 3)),
            max_requests_per_minute=int(data.get("max_requests_per_minute", 120)),
            max_retries=int(data.get("max_retries", 2)),
            timeout=float(data.get("timeout", 15.0)),
            execution_profile=str(data.get("execution_profile", "") or ""),
            local_lab=bool(data.get("local_lab", False)),
            revoked=bool(data.get("revoked", False)),
            revocation_reason=str(data.get("revocation_reason", "") or ""),
            authorization_expires_at=str(data.get("authorization_expires_at", "") or ""),
            max_requests_per_run=int(data.get("max_requests_per_run", 0) or 0),
            notes=data.get("notes", ""),
            required_headers=_clean_headers(data.get("required_headers")),
            required_user_agent_contains=_clean_strings(
                data.get("required_user_agent_contains") or data.get("required_user_agent")
            ),
            deny_hosts=_clean_patterns(data.get("deny_hosts", []) or []),
            deny_cidrs=_clean_strings(data.get("deny_cidrs")),
            source_files=[str(path)],
        )
        scope.in_scope = _clean_patterns(scope.in_scope)
        scope.out_of_scope = _clean_patterns(scope.out_of_scope)
        return scope

    def to_dict(self) -> dict[str, object]:
        return {
            "program": self.program,
            "platform": self.platform,
            "authorized": self.authorized,
            "authorization_reference": self.authorization_reference,
            "in_scope": self.in_scope,
            "out_of_scope": self.out_of_scope,
            "rules": self.rules,
            "forbidden_actions": self.forbidden_actions,
            "rps": self.rps,
            "concurrency": self.concurrency,
            "max_requests_per_minute": self.max_requests_per_minute,
            "max_retries": self.max_retries,
            "timeout": self.timeout,
            "notes": self.notes,
            "required_headers": dict(self.required_headers),
            "required_user_agent_contains": list(self.required_user_agent_contains),
            "deny_hosts": list(self.deny_hosts),
            "deny_cidrs": list(self.deny_cidrs),
            "source_files": self.source_files,
            "execution_profile": self.execution_profile,
            "local_lab": self.local_lab,
            "revoked": self.revoked,
            "revocation_reason": self.revocation_reason,
            "authorization_expires_at": self.authorization_expires_at,
            "max_requests_per_run": self.max_requests_per_run,
        }

    # -- matching ----------------------------------------------------------
    def _deny_match(self, host: str, url: str = "") -> tuple[bool, str]:
        h = normalize_host(host)
        for cidr in self.deny_cidrs:
            try:
                if host_in_cidr(h, cidr):
                    return True, f"host '{h}' is inside denied range '{cidr}'"
            except ValueError:
                continue
        try:
            ip = ipaddress.ip_address(h)
        except ValueError:
            ip = None
        for pattern in self.deny_hosts:
            p = pattern.strip().lower()
            if not p:
                continue
            try:
                if ip is not None and ip in ipaddress.ip_network(p, strict=False):
                    return True, f"host '{h}' is inside denied range '{p}'"
            except ValueError:
                pass
            if _pattern_matches(p, h, url):
                return True, f"host '{h}' matches deny pattern '{pattern}'"
        return False, ""

    def _host_covered(self, host: str) -> str:
        for pattern in self.in_scope:
            if _pattern_host_matches(pattern, host):
                return pattern
        return ""

    def is_excluded(self, host: str, url: str = "") -> tuple[bool, str]:
        for pattern in self.out_of_scope:
            if _pattern_matches(pattern, host, url):
                return True, pattern
        return False, ""

    def is_included(self, host: str, url: str = "") -> tuple[bool, str]:
        for pattern in self.in_scope:
            if _pattern_matches(pattern, host, url):
                return True, pattern
        return False, ""

    def authorization_status(self, now: datetime | None = None) -> tuple[bool, str, str]:
        """Return ``(ok, reason_code, reason)`` for the program's authorization."""
        if self.revoked:
            reason = "authorization has been revoked"
            if self.revocation_reason:
                reason += f": {self.revocation_reason}"
            return False, "authorization_revoked", reason
        if not self.authorized:
            return (
                False,
                "not_authorized",
                "program is not marked authorized (set 'authorized: true' only after you have "
                "explicit permission to test)",
            )
        if self.authorization_expires_at:
            try:
                raw = self.authorization_expires_at.strip()
                parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
            except ValueError:
                return False, "invalid_configuration", "authorization_expires_at is not a valid ISO-8601 timestamp"
            current = now or datetime.now(timezone.utc)
            if current.tzinfo is None:
                current = current.replace(tzinfo=timezone.utc)
            if current >= parsed.astimezone(timezone.utc):
                return False, "authorization_expired", f"authorization expired at {self.authorization_expires_at}"
        return True, "ok", "authorized"

    def check(self, target: str, *, now: datetime | None = None) -> ScopeDecision:
        """Return whether an outbound request to *target* (URL or host) is allowed."""
        try:
            host, url = normalize_target(target)
        except TargetValidationError as exc:
            return ScopeDecision(False, f"could not parse target: {exc.reason}", "", "", exc.code)
        if not host:
            return ScopeDecision(False, "could not parse target host", host, "", "invalid_target")

        excluded, pattern = self.is_excluded(host, url)
        if excluded:
            return ScopeDecision(
                False, f"host matches out-of-scope pattern '{pattern}'", host, pattern, "out_of_scope"
            )

        denied, deny_reason = self._deny_match(host, url)
        if denied:
            return ScopeDecision(False, deny_reason, host, "", "denied_host")

        ok, code, reason = self.authorization_status(now)
        if not ok:
            return ScopeDecision(False, reason, host, "", code)

        included, pattern = self.is_included(host, url)
        if not included:
            host_pattern = self._host_covered(host)
            if host_pattern:
                return ScopeDecision(
                    False,
                    f"host '{host}' is covered by '{host_pattern}' but the URL path is not "
                    "under any in-scope path prefix",
                    host,
                    host_pattern,
                    "out_of_scope",
                )
            return ScopeDecision(
                False, "host is not covered by any in-scope pattern", host, "", "out_of_scope"
            )

        if is_private_host(host) and not self.local_lab:
            return ScopeDecision(
                False,
                "private/loopback target requires the explicit local_lab profile",
                host,
                pattern,
                "private_target_requires_lab",
            )

        return ScopeDecision(True, f"in scope via '{pattern}'", host, pattern, "ok")

    def require(self, target: str) -> ScopeDecision:
        decision = self.check(target)
        if not decision.allowed:
            raise ScopeViolation(target, decision.reason)
        return decision


class ScopeViolation(RuntimeError):
    def __init__(self, target: str, reason: str) -> None:
        super().__init__(f"BLOCKED {target}: {reason}")
        self.target = target
        self.reason = reason


# ---------------------------------------------------------------------------
# parsing helpers
# ---------------------------------------------------------------------------


def _strip_html_comments(text: str) -> str:
    """Remove HTML comment blocks so documentation examples are not parsed as scope."""
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)


def _as_bool(value: object, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y", "authorized", "approved"}


def _clean_patterns(patterns: Iterable[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in patterns:
        p = _clean_pattern(raw)
        if not p:
            continue
        if p.lower().startswith(("in scope", "out of scope", "authorization", "rate limits")):
            continue
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def _clean_pattern(raw: str) -> str:
    p = (raw or "").strip()
    # Strip markdown emphasis/underscore artifacts but never the leading `*` of a
    # wildcard pattern such as `*.example.com`.
    p = p.strip("`-_ \t")
    p = re.sub(r"\s+#.*$", "", p)  # trailing hash comment
    p = re.sub(r"\s+\(.*?\)\s*$", "", p)  # trailing parenthetical
    p = p.strip().strip("`-_ ")
    # Collapse markdown bold/italic markers only when they are not wildcards.
    if p.startswith("**") and p.endswith("**") and not p.startswith("**."):
        p = p[2:-2]
    elif p.startswith("*") and p.endswith("*") and len(p) > 1 and not p.startswith("*."):
        p = p[1:-1]
    return p


def _parse_meta(text: str) -> dict[str, str]:
    meta: dict[str, str] = {}
    for line in text.splitlines():
        m = re.match(r"^\s*([A-Za-z][A-Za-z0-9_ -]{1,40})\s*[:=]\s*(.+?)\s*$", line)
        if not m:
            continue
        key = m.group(1).strip().lower().replace(" ", "_").replace("-", "_")
        value = m.group(2).strip().strip("`\"'")
        if key in {
            "program",
            "platform",
            "authorized",
            "authorization_reference",
            "rps",
            "concurrency",
            "max_requests_per_minute",
            "max_rpm",
            "max_retries",
            "timeout",
            "execution_profile",
            "local_lab",
            "revoked",
            "revocation_reason",
            "authorization_expires_at",
            "max_requests_per_run",
        }:
            meta[key] = value
    return meta


def _split_sections(text: str) -> list[tuple[str, list[str]]]:
    """Split markdown into (lowercased heading, lines)."""
    sections: list[tuple[str, list[str]]] = [("", [])]
    for line in text.splitlines():
        if re.match(r"^\s{0,3}#{1,6}\s+", line):
            heading = re.sub(r"^\s{0,3}#{1,6}\s+", "", line).strip().lower()
            sections.append((heading, []))
        else:
            sections[-1][1].append(line)
    return sections


def _parse_bullets(text: str, default_section: str = "in") -> list[str]:
    section = default_section
    out: list[str] = []
    for heading, lines in _split_sections(text):
        if heading:
            if any(k in heading for k in OUT_SCOPE_HEADINGS):
                section = "out"
            elif any(k in heading for k in IN_SCOPE_HEADINGS):
                section = "in"
            elif "forbid" in heading or "prohibit" in heading or "not allowed" in heading:
                section = "forbidden"
            elif "rule" in heading:
                section = "rules"
            else:
                section = "other"
        for line in lines:
            if not re.match(r"^\s*[-*+]\s+", line):
                continue
            if section != default_section:
                continue
            value = re.sub(r"^\s*[-*+]\s+", "", line).strip()
            if value:
                out.append(value)
    return out


def _parse_scoped_bullets(text: str, headings: tuple[str, ...]) -> list[str]:
    out: list[str] = []
    for heading, lines in _split_sections(text):
        if not any(k in heading for k in headings):
            continue
        for line in lines:
            if re.match(r"^\s*[-*+]\s+", line):
                out.append(re.sub(r"^\s*[-*+]\s+", "", line).strip())
    return out


def _target_parts(target: str) -> tuple[str, str]:
    try:
        return normalize_target(target)
    except TargetValidationError:
        return "", ""


def _url_port(url: str) -> int | None:
    if not url or "://" not in url:
        return None
    try:
        return urlparse(url).port
    except ValueError:
        return None


def _clean_headers(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    out: dict[str, str] = {}
    for k, v in value.items():
        name = str(k).strip()
        val = str(v).strip()
        if name and val:
            out[name] = val
    return out


def _clean_strings(value: object) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    out: list[str] = []
    for item in value:
        s = str(item).strip()
        if s and s not in out:
            out.append(s)
    return out


def _split_url_pattern(pattern: str) -> tuple[str, str, int | None, str, str] | None:
    """Parse an in-scope URL pattern into (scheme, host_pattern, port, path, query)."""
    try:
        parsed = urlparse(pattern)
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return None
    try:
        port = parsed.port
    except ValueError:
        return None
    return (
        parsed.scheme,
        normalize_host(parsed.hostname),
        443 if parsed.scheme == "https" and port is None else (80 if parsed.scheme == "http" and port is None else port),
        parsed.path or "",
        parsed.query or "",
    )


def _url_pattern_matches(pattern: str, host: str, url: str) -> bool:
    split = _split_url_pattern(pattern)
    if split is None:
        candidate = (url or ("https://" + normalize_host(host))).lower()
        return fnmatch.fnmatchcase(candidate, pattern)
    scheme, phost, pport, ppath, pquery = split
    candidate = url or ("https://" + normalize_host(host))
    if "://" not in candidate:
        candidate = "https://" + candidate
    try:
        c = urlparse(candidate)
    except ValueError:
        return False
    if not c.hostname:
        return False
    if (c.scheme or "https").lower() != scheme:
        return False
    chost = normalize_host(c.hostname)
    if not fnmatch.fnmatchcase(chost, phost):
        return False
    try:
        cport = c.port
    except ValueError:
        return False
    cport = 443 if c.scheme == "https" and cport is None else (80 if c.scheme == "http" and cport is None else cport)
    if cport != pport:
        return False
    # Root path (empty or "/") scopes the whole host.
    if ppath in ("", "/"):
        return True
    cpath = c.path or "/"
    if "*" in ppath or "?" in ppath:
        prefix = re.split(r"[*?]", ppath, maxsplit=1)[0]
        if not cpath.startswith(prefix):
            return False
        if not fnmatch.fnmatchcase(cpath, ppath):
            return False
        # fnmatch lets a trailing `*` span `/` so subtree paths match as well.
        return True
    raw = ppath.rstrip("/")
    if cpath == raw or cpath == raw + "/" or cpath.startswith(raw + "/"):
        if pquery and not fnmatch.fnmatchcase(c.query or "", pquery):
            return False
        return True
    return False


def _pattern_host_matches(pattern: str, host: str) -> bool:
    """True when the pattern covers ``host`` (ignoring any URL path restriction)."""
    p = (pattern or "").strip().lower()
    if not p:
        return False
    h = normalize_host(host)
    if p.startswith("="):
        return h == normalize_host(p[1:])
    if p.startswith(("http://", "https://")):
        split = _split_url_pattern(p)
        if split is None:
            return False
        phost = split[1]
        return fnmatch.fnmatchcase(h, phost)
    return _pattern_matches(pattern, host, "")


def _pattern_matches(pattern: str, host: str, url: str) -> bool:
    p = (pattern or "").strip().lower()
    if not p:
        return False
    h = normalize_host(host)

    # explicit exact-domain marker
    if p.startswith("="):
        return h == normalize_host(p[1:])

    # URL patterns: scheme + host pattern + path prefix
    if p.startswith(("http://", "https://")):
        return _url_pattern_matches(p, host, url)

    # CIDR / IP
    try:
        ipaddress.ip_network(p, strict=False)
        return host_in_cidr(h, p)
    except ValueError:
        pass
    try:
        ipaddress.ip_address(p)
        return h == p
    except ValueError:
        pass

    # bare host:port pattern (e.g. `example.com:8443`): only the explicit port matches
    if ":" in p and not p.startswith(("http://", "https://", "[")):
        ph, _, pp = p.rpartition(":")
        if ph and pp.isdigit():
            port = _url_port(url)
            return h == ph and port == int(pp)

    # wildcard subdomain: `*.example.com` matches subdomains only, not the apex
    if p.startswith("*."):
        suffix = p[2:]
        return h.endswith("." + suffix)

    # path-only pattern -> compare against URL path/prefix
    if "/" in p and not p.startswith("*"):
        candidate = url.lower()
        return candidate.startswith(p) or ("/" + p) in candidate

    # bare domain: match host and subdomains
    if "*" in p or "?" in p:
        return fnmatch.fnmatchcase(h, p)
    return h == p or h.endswith("." + p)


def _explicitly_scoped(patterns: list[str], host: str, url: str) -> bool:
    h = normalize_host(host)
    for p in patterns:
        pl = p.lower()
        if pl.startswith(("http://", "https://")):
            if h in pl:
                return True
        elif pl.startswith(("=", "*")) or "/" in pl:
            if _pattern_matches(p, h, url):
                return True
        elif pl == h or pl == strip_port(h) or h.endswith("." + pl):
            return True
        else:
            try:
                if ipaddress.ip_address(pl) == ipaddress.ip_address(h):
                    return True
            except ValueError:
                try:
                    if ipaddress.ip_address(h) in ipaddress.ip_network(pl, strict=False):
                        return True
                except ValueError:
                    continue
    return False
