"""Compatibility facade tests: the 7-question gate is backed by canonical validation."""

from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.config import Workspace, load_config  # noqa: E402
from vulnhunter.evidence import EvidenceService  # noqa: E402
from vulnhunter.models import Evidence, Finding  # noqa: E402
from vulnhunter.policy import PERMISSION, ProgramPolicy, ProgramRule  # noqa: E402
from vulnhunter.scope import Scope  # noqa: E402
from vulnhunter.storage import Store  # noqa: E402
from vulnhunter.validate import apply, gate  # noqa: E402


def scoped() -> Scope:
    return Scope(authorized=True, in_scope=["example.com"], out_of_scope=[])


def policy(category="IDOR"):
    return ProgramPolicy(
        program="t",
        platform="private",
        authorized=True,
        authorization_reference="",
        scope={"in_scope": ["example.com"], "out_of_scope": [], "rate_limits": {}},
        rules=[ProgramRule("eligible_vulnerabilities", PERMISSION, category, "rules.md:1", "high")],
    )


def solid_idor() -> Finding:
    return Finding(
        title="IDOR on user profile",
        category="idor",
        asset="example.com",
        endpoint="https://example.com/api/users/1",
        severity="high",
        confidence=0.7,
        description="The profile endpoint returns another user's record when the numeric id is changed.",
        impact="An attacker can read any user's private data by changing the id, exposing PII.",
        measured_impact="1 of 1 cross-user requests returned another user's private record; control denied.",
        proof_basis="executed-live",
        preconditions="A low-privilege account with a valid session cookie is required.",
        reproduction=["Authenticate as user 1", "Request /api/users/2 and observe user 2 data"],
        evidence=[Evidence(kind="http", title="proof", request="GET /api/users/2", response="200 ...")],
    )


def evaluate(f: Finding, policy_obj=None):
    ws = Workspace(root=tempfile.mkdtemp(), config=load_config(), target="target").ensure()
    store = Store(ws)
    store.add_findings([f])
    EvidenceService(ws).attach_to_finding(f)
    store.replace_finding(f)
    return gate(
        f,
        scoped(),
        policy_obj if policy_obj is not None else policy(),
        ws=ws,
    )


class GatePromotion(unittest.TestCase):
    def test_solid_finding_validates(self):
        result = evaluate(solid_idor())
        self.assertEqual(result["decision"], "validated")
        self.assertGreaterEqual(result["confidence"], 0.85)

    def test_apply_promotes_status(self):
        f = solid_idor()
        ws = Workspace(root=tempfile.mkdtemp(), config=load_config(), target="target").ensure()
        store = Store(ws)
        store.add_findings([f])
        EvidenceService(ws).attach_to_finding(f)
        store.replace_finding(f)
        apply(f, scoped(), policy(), ws=ws)
        self.assertEqual(f.status, "validated")


class FalsePositiveRejection(unittest.TestCase):
    def test_no_evidence_needs_review(self):
        f = Finding(title="Maybe XSS", category="xss", asset="example.com", endpoint="https://example.com/x")
        result = evaluate(f, policy("XSS"))
        self.assertEqual(result["decision"], "needs_review")
        self.assertLessEqual(result["confidence"], 0.8)

    def test_empty_impact_is_not_validated(self):
        f = solid_idor()
        f.impact = ""
        f.evidence = []
        result = evaluate(f)
        self.assertNotEqual(result["decision"], "validated")

    def test_out_of_scope_is_rejected(self):
        f = solid_idor()
        f.endpoint = "https://other.com/api/users/1"
        result = evaluate(f)
        self.assertEqual(result["decision"], "rejected")


class InfoOnlyClassification(unittest.TestCase):
    def test_misconfiguration_is_informational(self):
        f = Finding(
            title="Missing CSP",
            category="misconfiguration",
            asset="example.com",
            endpoint="https://example.com/",
            impact="A missing header weakens defense in depth but has no direct exploit.",
        )
        result = evaluate(f, policy("Misconfiguration"))
        self.assertEqual(result["decision"], "informational")


if __name__ == "__main__":
    unittest.main()
