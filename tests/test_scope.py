"""Scope engine tests: matching, exclusions, normalization, CIDR, authorization."""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.scope import Scope, ScopeDecision  # noqa: E402


def scope(in_scope=None, out_of_scope=None, authorized=True, local_lab=False) -> Scope:
    return Scope(
        authorized=authorized,
        in_scope=list(in_scope or []),
        out_of_scope=list(out_of_scope or []),
        local_lab=local_lab,
    )


class ExactDomainMatching(unittest.TestCase):
    def test_exact_matches_apex_only(self):
        s = scope(in_scope=["=example.com"])
        self.assertTrue(s.check("https://example.com/").allowed)
        self.assertFalse(s.check("https://api.example.com/").allowed)

    def test_exact_is_case_and_dot_insensitive(self):
        s = scope(in_scope=["=example.com"])
        self.assertTrue(s.check("https://EXAMPLE.com/").allowed)
        self.assertTrue(s.check("https://example.com./").allowed)


class SubdomainMatching(unittest.TestCase):
    def test_bare_domain_matches_subdomains(self):
        s = scope(in_scope=["example.com"])
        self.assertTrue(s.check("https://example.com/").allowed)
        self.assertTrue(s.check("https://api.example.com/").allowed)
        self.assertTrue(s.check("https://a.b.example.com/").allowed)

    def test_bare_domain_does_not_match_suffix_confusion(self):
        s = scope(in_scope=["example.com"])
        self.assertFalse(s.check("https://example.com.evil.com/").allowed)
        self.assertFalse(s.check("https://evil-example.com/").allowed)

    def test_wildcard_matches_subdomains_not_apex(self):
        s = scope(in_scope=["*.example.com"])
        self.assertTrue(s.check("https://api.example.com/").allowed)
        self.assertFalse(s.check("https://example.com/").allowed)


class UrlNormalization(unittest.TestCase):
    def test_url_host_extracted(self):
        s = scope(in_scope=["example.com"])
        self.assertTrue(s.check("https://example.com/path?x=1").allowed)

    def test_bare_host_and_port(self):
        s = scope(in_scope=["example.com"])
        self.assertTrue(s.check("example.com").allowed)
        self.assertTrue(s.check("example.com:8443").allowed)

    def test_trailing_dot_and_case_folded(self):
        s = scope(in_scope=["example.com"])
        self.assertTrue(s.check("https://Example.COM.").allowed)


class IpAndCidrMatching(unittest.TestCase):
    def test_cidr_in_scope(self):
        s = scope(in_scope=["203.0.113.0/24"], local_lab=True)
        self.assertTrue(s.check("http://203.0.113.5/").allowed)
        self.assertFalse(s.check("http://203.0.114.5/").allowed)

    def test_exact_ip(self):
        s = scope(in_scope=["203.0.113.10"], local_lab=True)
        self.assertTrue(s.check("http://203.0.113.10/").allowed)
        self.assertFalse(s.check("http://203.0.113.11/").allowed)


class ExclusionPrecedence(unittest.TestCase):
    def test_exclusion_wins_over_inclusion(self):
        s = scope(in_scope=["example.com"], out_of_scope=["status.example.com"])
        self.assertFalse(s.check("https://status.example.com/").allowed)
        self.assertTrue(s.check("https://example.com/").allowed)

    def test_exclusion_wins_even_when_not_authorized(self):
        # Exclusions are checked before the authorization gate.
        s = scope(in_scope=["example.com"], out_of_scope=["status.example.com"], authorized=False)
        d = s.check("https://status.example.com/")
        self.assertFalse(d.allowed)
        self.assertIn("out-of-scope", d.reason)


class InvalidTargets(unittest.TestCase):
    def test_empty_target(self):
        d = scope(in_scope=["example.com"]).check("")
        self.assertFalse(d.allowed)
        self.assertIn("parse", d.reason)

    def test_scheme_only(self):
        d = scope(in_scope=["example.com"]).check("http://")
        self.assertFalse(d.allowed)


class AuthorizationGating(unittest.TestCase):
    def test_not_authorized_blocks_everything_in_scope(self):
        s = scope(in_scope=["example.com"], authorized=False)
        d = s.check("https://example.com/")
        self.assertFalse(d.allowed)
        self.assertIn("authorized", d.reason)

    def test_authorized_allows_in_scope(self):
        s = scope(in_scope=["example.com"], authorized=True)
        self.assertTrue(s.check("https://example.com/").allowed)


class PortRestriction(unittest.TestCase):
    def test_host_port_pattern_matches_explicit_port_only(self):
        s = scope(in_scope=["example.com:8443"])
        self.assertTrue(s.check("https://example.com:8443/").allowed)
        self.assertFalse(s.check("https://example.com:443/").allowed)
        self.assertFalse(s.check("https://example.com/").allowed)

    def test_url_pattern_restricts_port(self):
        s = scope(in_scope=["http://localhost:8081/*"], local_lab=True)
        self.assertTrue(s.check("http://localhost:8081/x").allowed)
        self.assertFalse(s.check("http://localhost:8082/x").allowed)


class PrivateHostBlocking(unittest.TestCase):
    def test_private_host_blocked_unless_scoped(self):
        s = scope(in_scope=["example.com"], authorized=True)
        self.assertFalse(s.check("http://127.0.0.1/").allowed)
        self.assertFalse(s.check("http://192.168.1.1/").allowed)

    def test_private_host_allowed_when_explicitly_scoped(self):
        s = scope(in_scope=["127.0.0.1"], authorized=True, local_lab=True)
        self.assertTrue(s.check("http://127.0.0.1/").allowed)

    def test_private_host_requires_explicit_lab_profile(self):
        s = scope(in_scope=["127.0.0.1"], authorized=True, local_lab=False)
        d = s.check("http://127.0.0.1/")
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason_code, "private_target_requires_lab")


class Ipv6HostBlocking(unittest.TestCase):
    def test_ipv6_loopback_blocked_unless_scoped(self):
        s = scope(in_scope=["example.com"], authorized=True)
        self.assertFalse(s.check("http://[::1]/").allowed)

    def test_ipv6_private_blocked_unless_scoped(self):
        s = scope(in_scope=["example.com"], authorized=True)
        self.assertFalse(s.check("http://[fd00::1]/").allowed)

    def test_ipv6_link_local_blocked_unless_scoped(self):
        s = scope(in_scope=["example.com"], authorized=True)
        self.assertFalse(s.check("http://[fe80::1]/").allowed)

    def test_ipv4_mapped_ipv6_loopback_blocked(self):
        s = scope(in_scope=["example.com"], authorized=True)
        self.assertFalse(s.check("http://[::ffff:127.0.0.1]/").allowed)

    def test_ipv4_mapped_ipv6_private_blocked(self):
        s = scope(in_scope=["example.com"], authorized=True)
        self.assertFalse(s.check("http://[::ffff:192.168.1.1]/").allowed)

    def test_ipv6_explicitly_scoped_allowed(self):
        s = scope(in_scope=["::1"], authorized=True, local_lab=True)
        self.assertTrue(s.check("http://[::1]/").allowed)


class PrivateHostDetection(unittest.TestCase):
    def test_ipv4_mapped_loopback_is_private(self):
        from vulnhunter.utils import is_private_host

        self.assertTrue(is_private_host("::ffff:127.0.0.1"))

    def test_ipv4_mapped_rfc1918_is_private(self):
        from vulnhunter.utils import is_private_host

        self.assertTrue(is_private_host("::ffff:10.0.0.1"))

    def test_unspecified_and_multicast_are_private(self):
        from vulnhunter.utils import is_private_host

        self.assertTrue(is_private_host("0.0.0.0"))
        self.assertTrue(is_private_host("224.0.0.1"))


class HtmlCommentStripping(unittest.TestCase):
    def test_documentation_examples_are_not_scope(self):
        d = pathlib.Path(__file__).resolve().parent / "fixtures" / "commented_scope"
        s = Scope.from_directory(d)
        # The scope.md comment block lists example patterns that must not leak in.
        self.assertEqual(s.in_scope, ["example.com", "*.example.com"])

    def test_wildcard_survives_cleaning(self):
        s = Scope(authorized=True, in_scope=["*.example.com"], out_of_scope=[])
        self.assertTrue(s.check("https://api.example.com/").allowed)
        self.assertFalse(s.check("https://example.com/").allowed)


class ScopeDecisionSerialization(unittest.TestCase):
    def test_to_dict_shape(self):
        d = scope(in_scope=["example.com"]).check("https://example.com/")
        self.assertIsInstance(d, ScopeDecision)
        self.assertIn("allowed", d.to_dict())
        self.assertIn("reason", d.to_dict())


if __name__ == "__main__":
    unittest.main()
