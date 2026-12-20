"""Execution authorization: profiles, lifecycle, policy and structured denials."""

from __future__ import annotations

import pathlib
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.authorization import AuthorizationService  # noqa: E402
from vulnhunter.policy import ProgramPolicy, ProgramRule  # noqa: E402
from vulnhunter.scope import Scope  # noqa: E402


def make_scope(**overrides):
    data = dict(authorized=True, in_scope=["example.com"], out_of_scope=[])
    data.update(overrides)
    return Scope(**data)


class AuthorizationLifecycleTests(unittest.TestCase):
    def test_allows_authorized_in_scope_request(self):
        d = AuthorizationService(make_scope()).authorize("https://example.com/")
        self.assertTrue(d.allowed)
        self.assertEqual(d.reason_code, "ok")
        self.assertEqual(d.profile, "active_safe")

    def test_invalid_target_denied(self):
        d = AuthorizationService(make_scope()).authorize("https://user@example.com/")
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason_code, "invalid_target")

    def test_not_authorized_denied(self):
        d = AuthorizationService(make_scope(authorized=False)).authorize("https://example.com/")
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason_code, "not_authorized")

    def test_revoked_authorization_denied(self):
        scope = make_scope(revoked=True, revocation_reason="engagement closed")
        d = AuthorizationService(scope).authorize("https://example.com/")
        self.assertEqual(d.reason_code, "authorization_revoked")
        self.assertIn("engagement closed", d.reason)

    def test_expired_authorization_denied(self):
        scope = make_scope(authorization_expires_at="2030-01-01T00:00:00Z")
        now = datetime(2031, 1, 1, tzinfo=timezone.utc).timestamp()
        d = AuthorizationService(scope, clock=lambda: now).authorize("https://example.com/")
        self.assertEqual(d.reason_code, "authorization_expired")

    def test_invalid_expiry_configuration_fails_closed(self):
        scope = make_scope(authorization_expires_at="not-a-date")
        d = AuthorizationService(scope).authorize("https://example.com/")
        self.assertEqual(d.reason_code, "invalid_configuration")

    def test_scope_loader_revocation_takes_effect_immediately(self):
        holder = {"scope": make_scope()}
        service = AuthorizationService(holder["scope"], scope_loader=lambda: holder["scope"])
        self.assertTrue(service.authorize("https://example.com/").allowed)
        holder["scope"] = make_scope(revoked=True)
        d = service.authorize("https://example.com/")
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason_code, "authorization_revoked")

    def test_scope_loader_failure_fails_closed(self):
        def broken():
            raise OSError("disk unavailable")

        d = AuthorizationService(make_scope(), scope_loader=broken).authorize("https://example.com/")
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason_code, "invalid_configuration")

    def test_unknown_profile_denied(self):
        d = AuthorizationService(make_scope(), profile="yolo").authorize("https://example.com/")
        self.assertEqual(d.reason_code, "profile_unknown")

    def test_task_deadline_enforced(self):
        service = AuthorizationService(make_scope(), monotonic=lambda: 100.0)
        d = service.authorize("https://example.com/", deadline_monotonic=99.0)
        self.assertEqual(d.reason_code, "deadline_exceeded")


class AuthorizationProfileTests(unittest.TestCase):
    def test_safe_methods_allowed_in_passive_and_active_safe(self):
        for profile in ("passive", "active_safe"):
            service = AuthorizationService(make_scope(), profile=profile)
            for method in ("GET", "HEAD", "OPTIONS"):
                self.assertTrue(service.authorize("https://example.com/", method=method).allowed)

    def test_state_changing_requires_controlled_proof(self):
        d = AuthorizationService(make_scope(), profile="active_safe").authorize(
            "https://example.com/", method="POST", allow_state_changing=True
        )
        self.assertFalse(d.allowed)
        self.assertEqual(d.reason_code, "state_changing_requires_controlled_proof")

    def test_controlled_proof_requires_explicit_approval_per_request(self):
        service = AuthorizationService(make_scope(), profile="controlled_proof")
        denied = service.authorize("https://example.com/", method="POST")
        self.assertEqual(denied.reason_code, "state_changing_not_approved")
        allowed = service.authorize(
            "https://example.com/", method="POST", allow_state_changing=True
        )
        self.assertTrue(allowed.allowed)

    def test_unknown_method_denied(self):
        d = AuthorizationService(make_scope()).authorize("https://example.com/", method="TRACE")
        self.assertEqual(d.reason_code, "method_unknown")

    def test_private_target_requires_lab_code(self):
        scope = make_scope(in_scope=["127.0.0.1"], local_lab=False)
        d = AuthorizationService(scope).authorize("http://127.0.0.1/")
        self.assertEqual(d.reason_code, "private_target_requires_lab")

    def test_lab_profile_allows_explicit_private_target(self):
        scope = make_scope(in_scope=["127.0.0.1"], local_lab=True)
        d = AuthorizationService(scope).authorize("http://127.0.0.1/")
        self.assertTrue(d.allowed)


class AuthorizationPolicyTests(unittest.TestCase):
    def _policy(self, authorized=True, rules=None):
        return ProgramPolicy(
            program="test",
            platform="private",
            authorized=authorized,
            authorization_reference="written-approval",
            scope={},
            rules=list(rules or []),
        )

    def test_unauthorized_policy_denies(self):
        service = AuthorizationService(make_scope(), policy=self._policy(authorized=False))
        d = service.authorize("https://example.com/")
        self.assertEqual(d.reason_code, "policy_denied")

    def test_unknown_class_requires_approval(self):
        service = AuthorizationService(make_scope(), policy=self._policy())
        d = service.authorize("https://example.com/", vuln_class="sqli")
        self.assertEqual(d.reason_code, "policy_approval_required")
        allowed = service.authorize("https://example.com/", vuln_class="sqli", approval=True)
        self.assertTrue(allowed.allowed)

    def test_prohibited_class_denied_even_with_approval(self):
        rule = ProgramRule(
            category="prohibited_vulnerabilities",
            classification="explicit_prohibition",
            text="denial of service",
            source="rules.md:1",
            confidence="high",
        )
        service = AuthorizationService(make_scope(), policy=self._policy(rules=[rule]))
        d = service.authorize(
            "https://example.com/", vuln_class="denial of service", approval=True
        )
        self.assertEqual(d.reason_code, "policy_denied")


if __name__ == "__main__":
    unittest.main()
