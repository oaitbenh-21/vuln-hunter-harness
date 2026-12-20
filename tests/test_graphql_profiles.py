"""GraphQL transport is profile-gated: introspection uses POST."""

from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.audit import AuditLog  # noqa: E402
from vulnhunter.graphql import _post_graphql, introspect  # noqa: E402
from vulnhunter.http_client import HttpClient  # noqa: E402
from vulnhunter.scope import Scope  # noqa: E402


class _GraphQLHandler(BaseHTTPRequestHandler):
    calls = 0

    def do_POST(self):
        type(self).calls += 1
        length = int(self.headers.get("Content-Length", "0"))
        self.rfile.read(length)
        payload = {
            "data": {
                "__schema": {
                    "queryType": {"name": "Query"},
                    "mutationType": None,
                    "types": [
                        {
                            "name": "Query",
                            "kind": "OBJECT",
                            "fields": [
                                {
                                    "name": "ping",
                                    "args": [],
                                    "type": {"name": "String", "kind": "SCALAR", "ofType": None},
                                }
                            ],
                        }
                    ],
                }
            }
        }
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class GraphQLProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _GraphQLHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.tmp = tempfile.mkdtemp()
        cls.scope = Scope(authorized=True, in_scope=["127.0.0.1"], out_of_scope=[], local_lab=True)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        _GraphQLHandler.calls = 0

    def endpoint(self):
        return f"http://127.0.0.1:{self.port}/graphql"

    def client(self, profile):
        return HttpClient(
            self.scope,
            AuditLog(pathlib.Path(self.tmp) / f"{profile}-audit.jsonl"),
            profile=profile,
            rps=0,
        )

    def test_safe_profiles_block_graphql_post_before_network(self):
        for profile in ("passive", "active_safe"):
            resp = _post_graphql(self.client(profile), self.endpoint(), "{__typename}")
            self.assertTrue(resp.blocked, profile)
            self.assertEqual(resp.reason_code, "state_changing_requires_controlled_proof")
        self.assertEqual(_GraphQLHandler.calls, 0)

    def test_controlled_proof_allows_graphql_post_and_introspection(self):
        client = self.client("controlled_proof")
        schema = introspect(client, self.endpoint())
        self.assertTrue(schema["introspection_enabled"])
        self.assertIn("Query", schema["types"])
        self.assertEqual(_GraphQLHandler.calls, 1)


if __name__ == "__main__":
    unittest.main()
