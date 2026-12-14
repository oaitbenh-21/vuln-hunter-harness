"""HTTP client safety tests using a local loopback server.

Covers: redirect scope-escape blocking, state-changing method blocking, and
out-of-scope blocking. The loopback server is a local test application, never an
unrelated public website.
"""

from __future__ import annotations

import pathlib
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.audit import AuditLog  # noqa: E402
from vulnhunter.http_client import HttpClient  # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
