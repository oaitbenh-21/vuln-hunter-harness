"""Independent validation tests: six decisions, scope/eligibility, false positive, duplicate."""

from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.models import Evidence, Finding  # noqa: E402
from vulnhunter.policy import PERMISSION, PROHIBITION, ProgramPolicy, ProgramRule  # noqa: E402
from vulnhunter.scope import Scope  # noqa: E402
from vulnhunter.validation import DECISIONS, validate_finding  # noqa: E402


def scope(in_scope=("example.com",)):
    return Scope(authorized=True, in_scope=list(in_scope), out_of_scope=[])


def policy(eligible=None, prohibited=None, authorized=True):
    rules = []
    for c in eligible or []:
        rules.append(ProgramRule("eligible_vulnerabilities", PERMISSION, c, "rules.md:1", "high"))
    for c in prohibited or []:
        rules.append(ProgramRule("prohibited_vulnerabilities", PROHIBITION, c, "rules.md:2", "high"))
    return ProgramPolicy(
        program="t", platform="private", authorized=authorized, authorization_reference="",
        scope={"in_scope": ["example.com"], "out_of_scope": [], "rate_limits": {}}, rules=rules,
    )


def finding(**kw):
    defaults = dict(
        id="vh-test",
        title="SQL injection on search",
        category="sql-injection",
        endpoint="https://example.com/search",
        impact="An attacker can read arbitrary database rows and extract sensitive user data.",
        description="Search concatenates the q parameter into SQL without parameterization.",
        reproduction=["Submit ' OR 1=1-- in q"],
        evidence=[Evidence(kind="http", title="SQL error", request="GET /search?q='", response="SQLITE_ERROR: near ORDER")],
    )
    defaults.update(kw)
    return Finding(**defaults)


class DecisionTests(unittest.TestCase):
    def test_confirmed_when_all_checks_pass(self):
        d = validate_finding(finding(), scope(), policy(eligible=["SQL injection"]))
        self.assertEqual(d.decision, "confirmed")
        self.assertGreaterEqual(d.confidence, 0.85)

    def test_out_of_scope(self):
        d = validate_finding(finding(endpoint="https://evil.com/x"), scope(), policy(eligible=["SQL injection"]))
        self.assertEqual(d.decision, "out_of_scope")

    def test_ineligible(self):
        d = validate_finding(finding(), scope(), policy(prohibited=["SQL injection"]))
        self.assertEqual(d.decision, "ineligible")

    def test_false_positive_info_only_without_impact(self):
        d = validate_finding(
            finding(id="vh-info", category="information-disclosure", impact="", evidence=[]),
            scope(), policy(eligible=["Information disclosure"]),
        )
        self.assertEqual(d.decision, "false_positive")

    def test_duplicate(self):
        existing = [finding(id="vh-other")]
        d = validate_finding(finding(), scope(), policy(eligible=["SQL injection"]), existing)
        self.assertEqual(d.decision, "duplicate")

    def test_needs_more_evidence_without_evidence(self):
        d = validate_finding(finding(evidence=[], reproduction=[]), scope(), policy(eligible=["SQL injection"]))
        self.assertEqual(d.decision, "needs_more_evidence")

    def test_decision_is_valid_vocabulary(self):
        d = validate_finding(finding(), scope(), policy(eligible=["SQL injection"]))
        self.assertIn(d.decision, DECISIONS)

    def test_reasoning_and_evidence_refs_present(self):
        d = validate_finding(finding(), scope(), policy(eligible=["SQL injection"]))
        self.assertTrue(d.reasoning)
        self.assertTrue(d.evidence_refs)
        self.assertTrue(all(c.step for c in d.checks))


class RecordValidationRoundtripTests(unittest.TestCase):
    def test_roundtrip_via_artex_tool(self):
        from vulnhunter.artex import ArtexTools
        from vulnhunter.config import Workspace, load_config
        from vulnhunter.storage import Store

        tmp = tempfile.mkdtemp()
        ws = Workspace(root=tmp, config=load_config(), target="target").ensure()
        store = Store(ws)
        f = finding()
        store.add_findings([f])
        tools = ArtexTools(ws, scope(), store=store, agent="validator")
        d = validate_finding(f, scope(), policy(eligible=["SQL injection"]))
        tools.call("record_validation", {
            "finding_id": f.id,
            "decision": d.decision,
            "reasoning": d.reasoning,
            "evidence_refs": d.evidence_refs,
            "checks": [c.to_dict() for c in d.checks],
        })
        stored = tools.call("list_validations", {})
        self.assertEqual(len(stored["validations"]), 1)
        self.assertEqual(stored["validations"][0]["decision"], d.decision)
        # the finding status was updated
        updated = store.get_finding(f.id)
        self.assertEqual(updated.status, "validated")


if __name__ == "__main__":
    unittest.main()
