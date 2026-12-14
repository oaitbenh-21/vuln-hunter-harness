"""Secret redaction tests."""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.utils import redact_secrets  # noqa: E402


class RedactTests(unittest.TestCase):
    def test_authorization_header(self):
        out = redact_secrets("Authorization: Bearer abcdef1234567890")
        self.assertNotIn("abcdef1234567890", out)
        self.assertIn("<redacted>", out)

    def test_cookie_header(self):
        out = redact_secrets("Cookie: session=secretvalue123")
        self.assertNotIn("secretvalue123", out)

    def test_query_token(self):
        out = redact_secrets("GET /x?access_token=deadbeef1234")
        self.assertNotIn("deadbeef1234", out)

    def test_json_secret_field(self):
        out = redact_secrets('{"password": "hunter2", "user": "a"}')
        self.assertNotIn("hunter2", out)

    def test_x_api_key(self):
        out = redact_secrets("X-Api-Key: abcdefghijklmnop")
        self.assertNotIn("abcdefghijklmnop", out)

    def test_benign_text_untouched(self):
        text = "GET /health HTTP/1.1\nHost: example.com"
        self.assertEqual(redact_secrets(text), text)


if __name__ == "__main__":
    unittest.main()
