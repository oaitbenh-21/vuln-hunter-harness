"""Fail-closed network guard: DNS resolution, validation and connection pinning.

Every byte the harness sends to a target goes through here. A hostname is resolved
**once**, every resolved address is validated against the private/egress policy, and
the connection is then dialled to the validated address directly (pinning) so a
subsequent DNS rebind cannot redirect the connection after validation (TOCTOU
defense). This is independent of any LLM — the engine enforces it mechanically.
"""

from __future__ import annotations

import http.client
import ipaddress
import socket
import urllib.request
from typing import Any

from .scope import Scope
from .utils import is_private_host, strip_port


class GuardedConnectError(RuntimeError):
    """Raised when a connection is denied by the egress/scope guard."""


def resolve_and_validate(scope: Scope, host: str, port: int) -> str:
    """Resolve ``host`` to one validated address to dial.

    Raises :class:`GuardedConnectError` when the host is unparseable, fails to
    resolve, or resolves to a private/reserved address that is not an explicitly
    scoped local hostname (DNS-rebinding / SSRF defense). The caller is responsible
    for having run ``scope.check`` on the URL first; this function enforces the
    IP-level egress policy independently.
    """
    h = strip_port(host)
    if not h:
        raise GuardedConnectError("unparseable host")

    # Literal IP: return as-is (scope.check already authorized/denied it).
    try:
        ipaddress.ip_address(h)
        return h
    except ValueError:
        pass

    try:
        infos = socket.getaddrinfo(h, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise GuardedConnectError(f"DNS resolution failed for {h}: {exc}") from exc
    ips = [info[4][0] for info in infos]
    if not ips:
        raise GuardedConnectError(f"no address for {h}")

    # Known-local hostnames are expected to resolve to private addresses and were
    # already explicitly authorized by scope.check.
    if h in ("localhost", "localhost.localdomain") or h.endswith(".local"):
        return ips[0]

    for ip in ips:
        if is_private_host(ip):
            raise GuardedConnectError(f"{h} resolves to private/reserved address {ip}")
    return ips[0]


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
        ip = resolve_and_validate(self._scope, self.host, self.port)
        self.sock = socket.create_connection((ip, self.port), self.timeout, self.source_address)
        if self._tunnel_host:
            self._tunnel()


class _GuardedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, port=None, scope: Scope | None = None, **kw: Any) -> None:
        super().__init__(host, port, **kw)
        self._scope = scope

    def connect(self) -> None:
        ip = resolve_and_validate(self._scope, self.host, self.port)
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
