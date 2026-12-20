"""Fail-closed network guard: DNS resolution, validation and connection pinning.

Every byte the harness sends to a target goes through here. A hostname is resolved
**once**, every resolved address is validated against the egress policy, and the
connection is then dialled to the validated address directly (pinning) so a
subsequent DNS rebind cannot redirect the connection after validation (TOCTOU
defense). Private/loopback addresses require an explicit local-lab scope; cloud
metadata/link-local, multicast and unspecified addresses are always denied.
"""

from __future__ import annotations

import http.client
import ipaddress
import socket
import urllib.request
from typing import Any

from .scope import Scope
from .utils import strip_port


class GuardedConnectError(RuntimeError):
    """Raised when a connection is denied by the egress/scope guard."""


def _unmap(ip: ipaddress.IPv4Address | ipaddress.IPv6Address):
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return ip.ipv4_mapped
        value = int(ip)
        if 1 < value < 2**32:
            return ipaddress.IPv4Address(value)
    return ip


def validate_resolved_ip(scope: Scope | None, value: str) -> str | None:
    """Validate one resolved IP address; return a denial reason or None."""
    if scope is None:
        return "scope is required for network access"
    try:
        raw = value.strip()
        if raw.startswith("[") and raw.endswith("]"):
            raw = raw[1:-1]
        ip = _unmap(ipaddress.ip_address(raw.split("%", 1)[0]))
    except ValueError:
        return f"invalid resolved address {value!r}"

    if ip.is_multicast:
        return f"address {ip} is multicast"
    if ip.is_unspecified:
        return f"address {ip} is unspecified"
    if ip.is_link_local:
        return f"address {ip} is link-local/metadata and always denied"
    if ip.is_reserved and not ip.is_loopback:
        return f"address {ip} is reserved and denied"

    local_lab = bool(getattr(scope, "local_lab", False))
    if ip.is_loopback or ip.is_private:
        if local_lab:
            return None
        return f"{ip} is private/reserved and requires an explicit local_lab scope"
    return None


def resolve_and_validate(scope: Scope, host: str, port: int) -> str:
    """Resolve ``host`` to one validated address to dial.

    Every returned address must pass validation (mixed public/private DNS answers
    are rejected). Literal IPs are validated too. The returned address is pinned
    by the caller.
    """
    h = strip_port(host)
    if not h:
        raise GuardedConnectError("unparseable host")
    if scope is None:
        raise GuardedConnectError("scope is required for network access")

    literal = None
    try:
        literal = ipaddress.ip_address(h)
    except ValueError:
        pass
    if literal is not None:
        reason = validate_resolved_ip(scope, str(literal))
        if reason:
            raise GuardedConnectError(reason)
        return str(literal)

    try:
        infos = socket.getaddrinfo(h, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise GuardedConnectError(f"DNS resolution failed for {h}: {exc}") from exc
    ips = [info[4][0] for info in infos]
    if not ips:
        raise GuardedConnectError(f"no address for {h}")
    for ip in ips:
        reason = validate_resolved_ip(scope, str(ip))
        if reason:
            raise GuardedConnectError(f"{h} resolves to {ip}: {reason}")
    return str(ips[0])


def guarded_open_connection(
    scope: Scope, host: str, port: int, timeout: float | None = None
) -> socket.socket:
    """Resolve, validate and dial — returns a socket connected to the pinned address."""
    ip = resolve_and_validate(scope, host, port)
    return socket.create_connection((ip, port), timeout=timeout)


class _GuardedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host, port=None, scope: Scope | None = None, **kw: Any) -> None:
        super().__init__(host, port, **kw)
        self._scope = scope

    def connect(self) -> None:
        ip = resolve_and_validate(self._scope, self.host, self.port)  # type: ignore[arg-type]
        self.sock = socket.create_connection((ip, self.port), self.timeout, self.source_address)
        if self._tunnel_host:
            self._tunnel()


class _GuardedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, port=None, scope: Scope | None = None, **kw: Any) -> None:
        super().__init__(host, port, **kw)
        self._scope = scope

    def connect(self) -> None:
        ip = resolve_and_validate(self._scope, self.host, self.port)  # type: ignore[arg-type]
        self.sock = socket.create_connection((ip, self.port), self.timeout, self.source_address)
        if self._tunnel_host:
            self._tunnel()
        server_hostname = self._tunnel_host or self.host
        self.sock = self._context.wrap_socket(self.sock, server_hostname=server_hostname)


class _GuardedHTTPHandler(urllib.request.HTTPHandler):
    def __init__(self, scope: Scope, **kw: Any) -> None:
        super().__init__(**kw)
        self._scope = scope

    def http_open(self, req: urllib.request.Request):
        return self.do_open(self._conn, req)

    def _conn(self, host: str, timeout=None, **kw: Any):
        return _GuardedHTTPConnection(host, timeout=timeout, scope=self._scope, **kw)


class _GuardedHTTPSHandler(urllib.request.HTTPSHandler):
    def __init__(self, scope: Scope, **kw: Any) -> None:
        super().__init__(**kw)
        self._scope = scope

    def https_open(self, req: urllib.request.Request):
        return self.do_open(self._conn, req, context=self._context)

    def _conn(self, host: str, timeout=None, **kw: Any):
        return _GuardedHTTPSConnection(host, timeout=timeout, scope=self._scope, **kw)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None


def build_guarded_opener(scope: Scope, verify_tls: bool = True) -> urllib.request.OpenerDirector:
    """Build an opener whose every connection is scope- and egress-guarded and
    pinned to a validated address. Proxies are disabled (ProxyHandler({})) and
    redirects are not followed automatically."""
    handlers: list[Any] = [
        _NoRedirect(),
        urllib.request.ProxyHandler({}),  # never honour HTTP(S)_PROXY
        _GuardedHTTPHandler(scope),
    ]
    if verify_tls:
        handlers.append(_GuardedHTTPSHandler(scope))
    else:
        import ssl

        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        handlers.append(_GuardedHTTPSHandler(scope, context=ctx))
    return urllib.request.build_opener(*handlers)
