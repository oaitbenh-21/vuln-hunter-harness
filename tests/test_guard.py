"""Network guard tests: DNS resolution, validation, pinning, and guarded TLS."""

from __future__ import annotations

import socket
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.guard import GuardedConnectError, resolve_and_validate  # noqa: E402
from vulnhunter.misconfig import check_tls_config  # noqa: E402
from vulnhunter.scope import Scope  # noqa: E402


def scope(in_scope=None, authorized=True, local_lab=False):
    return Scope(authorized=authorized, in_scope=list(in_scope or []), out_of_scope=[], local_lab=local_lab)


def _resolv(ip):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 0))]


class ResolveAndValidateTests(unittest.TestCase):
    def test_literal_ip_passthrough(self):
        self.assertEqual(resolve_and_validate(scope(["203.0.113.5"], local_lab=True), "203.0.113.5", 443), "203.0.113.5")

    def test_literal_private_ip_blocked_without_lab(self):
        with self.assertRaises(GuardedConnectError):
            resolve_and_validate(scope(["127.0.0.1"]), "127.0.0.1", 443)

    def test_public_hostname_resolves_to_ip(self):
        with mock.patch("socket.getaddrinfo", return_value=_resolv("8.8.8.8")):
            self.assertEqual(resolve_and_validate(scope(["example.com"]), "example.com", 443), "8.8.8.8")

    def test_private_resolution_blocked(self):
        # DNS rebinding: an in-scope hostname resolving to loopback is denied.
        with mock.patch("socket.getaddrinfo", return_value=_resolv("127.0.0.1")):
            with self.assertRaises(GuardedConnectError):
                resolve_and_validate(scope(["example.com"]), "example.com", 443)

    def test_rfc1918_resolution_blocked(self):
        with mock.patch("socket.getaddrinfo", return_value=_resolv("10.0.0.8")):
            with self.assertRaises(GuardedConnectError):
                resolve_and_validate(scope(["example.com"]), "example.com", 443)

    def test_ipv4_mapped_ipv6_resolution_blocked(self):
        with mock.patch("socket.getaddrinfo", return_value=[(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::ffff:127.0.0.1", 0, 0, 0))]):
            with self.assertRaises(GuardedConnectError):
                resolve_and_validate(scope(["example.com"]), "example.com", 443)

    def test_dns_failure_blocked(self):
        with mock.patch("socket.getaddrinfo", side_effect=socket.gaierror):
            with self.assertRaises(GuardedConnectError):
                resolve_and_validate(scope(["example.com"]), "example.com", 443)

    def test_known_local_hostname_allowed(self):
        with mock.patch("socket.getaddrinfo", return_value=_resolv("127.0.0.1")):
            self.assertEqual(resolve_and_validate(scope(["localhost"], local_lab=True), "localhost", 8081), "127.0.0.1")

    def test_known_local_hostname_blocked_without_lab(self):
        with mock.patch("socket.getaddrinfo", return_value=_resolv("127.0.0.1")):
            with self.assertRaises(GuardedConnectError):
                resolve_and_validate(scope(["localhost"]), "localhost", 8081)

    def test_cloud_metadata_blocked_even_in_lab(self):
        with mock.patch("socket.getaddrinfo", return_value=_resolv("169.254.169.254")):
            with self.assertRaises(GuardedConnectError):
                resolve_and_validate(scope(["metadata.local"], local_lab=True), "metadata.local", 80)

    def test_mixed_public_private_answers_blocked(self):
        answers = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 0)), (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 0))]
        with mock.patch("socket.getaddrinfo", return_value=answers):
            with self.assertRaises(GuardedConnectError):
                resolve_and_validate(scope(["example.com"]), "example.com", 443)


class GuardedTlsTests(unittest.TestCase):
    def test_refuses_without_scope(self):
        result = check_tls_config("example.com")
        self.assertFalse(result["ok"])
        self.assertIn("guard unavailable", result["error"])

    def test_blocked_when_resolving_to_private(self):
        with mock.patch("socket.getaddrinfo", return_value=_resolv("127.0.0.1")):
            result = check_tls_config("example.com", scope=scope(["example.com"]))
        self.assertFalse(result["ok"])
        self.assertIn("private", result["error"])


if __name__ == "__main__":
    unittest.main()
