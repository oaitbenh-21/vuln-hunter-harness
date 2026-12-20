"""URL canonicalization and parser-differential regression tests."""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.url_policy import TargetValidationError, normalize_target, normalize_url  # noqa: E402


class NormalizeUrlTests(unittest.TestCase):
    def test_canonicalizes_scheme_host_and_default_path(self):
        self.assertEqual(normalize_url("HTTPS://Example.COM./"), "https://example.com/")

    def test_preserves_explicit_port_and_query(self):
        self.assertEqual(
            normalize_url("http://Example.com:8080/a/b?x=1"),
            "http://example.com:8080/a/b?x=1",
        )

    def test_idna_hostname(self):
        self.assertEqual(normalize_url("https://bücher.example/x"), "https://xn--bcher-kva.example/x")

    def test_ipv6_literal(self):
        self.assertEqual(normalize_url("http://[::1]:8081/x"), "http://[::1]:8081/x")

    def test_rejects_userinfo(self):
        with self.assertRaises(TargetValidationError):
            normalize_url("https://user:pass@example.com/")

    def test_rejects_non_http_scheme(self):
        for url in ("ftp://example.com/", "file:///etc/passwd", "gopher://example.com/"):
            with self.subTest(url=url):
                with self.assertRaises(TargetValidationError):
                    normalize_url(url)

    def test_rejects_control_characters_and_whitespace(self):
        for url in ("https://example.com/a\nb", "https://example.com/a b", "https://example.com/\x00"):
            with self.subTest(url=url):
                with self.assertRaises(TargetValidationError):
                    normalize_url(url)

    def test_rejects_backslashes(self):
        with self.assertRaises(TargetValidationError):
            normalize_url("https://example.com\\@evil.com/")

    def test_rejects_encoded_and_literal_traversal(self):
        for url in (
            "https://example.com/api/../admin",
            "https://example.com/api/%2e%2e/admin",
            "https://example.com/api/%2e%2e%2fadmin",
            "https://example.com/api%2f..%2fadmin",
            "https://example.com/%252e%252e/admin",
        ):
            with self.subTest(url=url):
                with self.assertRaises(TargetValidationError):
                    normalize_url(url)

    def test_rejects_alternate_numeric_ip_forms(self):
        for url in (
            "http://2130706433/",
            "http://0177.0.0.1/",
            "http://0x7f.0.0.1/",
        ):
            with self.subTest(url=url):
                with self.assertRaises(TargetValidationError):
                    normalize_url(url)

    def test_rejects_bad_ports(self):
        for url in ("http://example.com:0/", "http://example.com:65536/", "http://example.com:abc/"):
            with self.subTest(url=url):
                with self.assertRaises(TargetValidationError):
                    normalize_url(url)

    def test_bare_target_normalizes_as_https(self):
        host, url = normalize_target("example.com/path")
        self.assertEqual(host, "example.com")
        self.assertEqual(url, "https://example.com/path")

    def test_rejects_scheme_relative_target(self):
        with self.assertRaises(TargetValidationError):
            normalize_target("//example.com/")


if __name__ == "__main__":
    unittest.main()
