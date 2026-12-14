"""Validation gate (7-question) tests: promotion, false-positive rejection."""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.models import Evidence, Finding  # noqa: E402
from vulnhunter.scope import Scope  # noqa: E402
from vulnhunter.validate import apply, gate  # noqa: E402


def scoped() -> Scope:
    return Scope(authorized=True, in_scope=["example.com"], out_of_scope=[])


def solid_idor() -> Finding:
    return Finding(
        title="IDOR on user profile",
        category="idor",
        asset="example.com",
        endpoint="https://example.com/api/users/1",
        severity="high",
        confidence=0.7,
        impact="An attacker can read any user's private data by changing the id, exposing PII.",
        preconditions="A low-privilege account with a valid session cookie is required.",
        evidence=[Evidence(kind="http", title="proof", request="GET /api/users/2", response="200 ...")],
    )


class GatePromotion(unittest.TestCase):
    def test_solid_finding_validates(self):
        result = gate(solid_idor(), scoped())
        self.assertEqual(result["decision"], "validated")
        self.assertGreaterEqual(result["confidence"], 0.85)

    def test_apply_promotes_status(self):
        f = solid_idor()
        apply(f, scoped())
        self.assertEqual(f.status, "validated")


class FalsePositiveRejection(unittest.TestCase):
    def test_no_evidence_needs_review(self):
        f = Finding(title="Maybe XSS", category="xss", asset="example.com", endpoint="https://example.com/x")
        result = gate(f, scoped())
        self.assertEqual(result["decision"], "needs_review")
        self.assertLessEqual(result["confidence"], 0.8)

    def test_empty_impact_is_not_validated(self):
        f = solid_idor()
        f.impact = ""
        f.evidence = []
        result = gate(f, scoped())
        self.assertNotEqual(result["decision"], "validated")

    def test_out_of_scope_is_rejected(self):
        f = solid_idor()
        f.endpoint = "https://other.com/api/users/1"
        result = gate(f, scoped())
        self.assertEqual(result["decision"], "rejected")
        self.assertLessEqual(result["confidence"], 0.1)


class InfoOnlyClassification(unittest.TestCase):
    def test_misconfiguration_is_informational(self):
        f = Finding(
            title="Missing CSP",
            category="misconfiguration",
            asset="example.com",
            endpoint="https://example.com/",
            impact="A missing header weakens defense in depth but has no direct exploit.",
        )
        result = gate(f, scoped())
        self.assertEqual(result["decision"], "informational")


if __name__ == "__main__":
    unittest.main()
