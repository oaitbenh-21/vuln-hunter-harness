"""HTTP client safety tests using a local loopback server.

Covers: redirect scope-escape blocking, state-changing method blocking, and
out-of-scope blocking. The loopback server is a local test application, never an
unrelated public website.
"""

from __future__ import annotations

import pathlib
import socket
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.audit import AuditLog  # noqa: E402
from vulnhunter.http_client import HttpClient, _build_opener  # noqa: E402
from vulnhunter.scope import Scope  # noqa: E402


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/redirect-out":
            self.send_response(302)
            self.send_header("Location", "http://example.com/")
            self.end_headers()
        elif self.path == "/redirect-ok":
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.end_headers()
        elif self.path == "/ok":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"ok")
        else:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"x")

    def do_POST(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):  # silence request logging
        pass


class HttpClientSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.tmp = tempfile.mkdtemp()
        cls.scope = Scope(authorized=True, in_scope=["127.0.0.1"], out_of_scope=[])
        cls.client = HttpClient(
            cls.scope,
            AuditLog(pathlib.Path(cls.tmp) / "audit.jsonl"),
            follow_redirects=True,
            allow_state_changing=False,
            rps=0,
        )

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def base(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def test_in_scope_get_succeeds(self):
        resp = self.client.get(self.base("/ok"))
        self.assertFalse(resp.blocked)
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.text, "ok")

    def test_in_scope_redirect_is_followed(self):
        resp = self.client.get(self.base("/redirect-ok"))
        self.assertFalse(resp.blocked)
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.text, "ok")

    def test_redirect_escaping_scope_is_blocked(self):
        resp = self.client.get(self.base("/redirect-out"))
        self.assertTrue(resp.blocked)
        self.assertIn("BLOCKED", resp.error)
        # The out-of-scope hop must never be fetched.
        self.assertNotIn("example.com", [u for u in resp.redirect_chain])

    def test_state_changing_method_blocked_by_default(self):
        resp = self.client.request("POST", self.base("/ok"))
        self.assertTrue(resp.blocked)
        self.assertIn("state-changing", resp.error)

    def test_out_of_scope_host_blocked_before_network(self):
        resp = self.client.get("https://example.com/")
        self.assertTrue(resp.blocked)
        self.assertIn("BLOCKED", resp.error)


class ProxyBypassTests(unittest.TestCase):
    def test_proxy_env_is_ignored(self):
        # The engine must never route scope-guarded requests through HTTP(S)_PROXY.
        # ProxyHandler({}) means "no proxy" and skips getproxies(); the default
        # ProxyHandler would read the environment. Assert getproxies is never read.
        scope = Scope(authorized=True, in_scope=["example.com"], out_of_scope=[])
        with mock.patch("urllib.request.getproxies", return_value={"http": "http://evil-proxy:8080"}) as getproxies:
            _build_opener(scope, verify_tls=True)
        getproxies.assert_not_called()


class EgressGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        scope = Scope(authorized=True, in_scope=["example.com"], out_of_scope=[])
        self.client = HttpClient(scope, AuditLog(pathlib.Path(self.tmp) / "audit.jsonl"), rps=0)

    def test_skips_literal_ip(self):
        self.assertIsNone(self.client._egress_guard("http://127.0.0.1/"))

    def test_skips_known_local_hostname(self):
        # localhost/.local are handled explicitly by the scope guard.
        self.assertIsNone(self.client._egress_guard("http://localhost:8081/"))

    def test_public_resolution_is_allowed(self):
        with mock.patch("socket.getaddrinfo", return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 0))]):
            self.assertIsNone(self.client._egress_guard("http://example.com/"))

    def test_private_resolution_is_blocked(self):
        with mock.patch("socket.getaddrinfo", return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]):
            reason = self.client._egress_guard("http://example.com/")
        self.assertIsNotNone(reason)
        self.assertIn("private", reason)

    def test_dns_rebinding_blocked_end_to_end(self):
        # In-scope hostname that resolves to a private address must be blocked
        # before any connection is made.
        with mock.patch("socket.getaddrinfo", return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.10", 0))]):
            resp = self.client.get("http://example.com/")
        self.assertTrue(resp.blocked)
        self.assertIn("egress", resp.error)


if __name__ == "__main__":
    unittest.main()
