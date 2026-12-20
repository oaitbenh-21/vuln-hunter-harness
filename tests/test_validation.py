"""Canonical validation tests: decisions, fail-closed evidence and transitions."""

from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.config import Workspace, load_config  # noqa: E402
from vulnhunter.evidence import EvidenceService  # noqa: E402
from vulnhunter.models import Evidence, Finding  # noqa: E402
from vulnhunter.policy import PERMISSION, PROHIBITION, ProgramPolicy, ProgramRule  # noqa: E402
from vulnhunter.scope import Scope  # noqa: E402
from vulnhunter.storage import Store  # noqa: E402
from vulnhunter.validation import DECISIONS, validate_finding  # noqa: E402


def scope(in_scope=("example.com",), authorized=True):
    return Scope(authorized=authorized, in_scope=list(in_scope), out_of_scope=[])


def policy(eligible=None, prohibited=None, authorized=True):
    rules = []
    for c in eligible or []:
        rules.append(ProgramRule("eligible_vulnerabilities", PERMISSION, c, "rules.md:1", "high"))
    for c in prohibited or []:
        rules.append(ProgramRule("prohibited_vulnerabilities", PROHIBITION, c, "rules.md:2", "high"))
    if not rules:
        rules.append(ProgramRule("eligible_vulnerabilities", PERMISSION, "SQL injection", "rules.md:1", "high"))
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
        parameter="q",
        impact="An attacker can read arbitrary database rows and extract sensitive user data.",
        description="Search concatenates the q parameter into SQL without parameterization.",
        measured_impact="2 of 2 quote payloads returned SQL errors; 1 of 1 benign control did not.",
        proof_basis="executed-live",
        reproduction=["Submit ' OR 1=1-- in q"],
        evidence=[Evidence(kind="http", title="SQL error", request="GET /search?q='", response="SQLITE_ERROR: near ORDER")],
    )
    defaults.update(kw)
    return Finding(**defaults)


def prepare(*findings):
    """Persist findings and their evidence into an isolated evidence store."""
    ws = Workspace(root=tempfile.mkdtemp(), config=load_config(), target="target").ensure()
    store = Store(ws)
    store.add_findings(list(findings))
    service = EvidenceService(ws)
    for f in findings:
        service.attach_to_finding(f)
        store.replace_finding(f)
    return ws, service


def run_validation(target, scope_obj=None, policy_obj=None, existing=()):
    all_findings = [target, *existing]
    ws, _ = prepare(*all_findings)
    return validate_finding(
        target,
        scope_obj if scope_obj is not None else scope(),
        policy_obj if policy_obj is not None else policy(eligible=["SQL injection"]),
        list(existing),
        ws=ws,
    )


class DecisionTests(unittest.TestCase):
    def test_confirmed_when_all_checks_pass(self):
        d = run_validation(finding())
        self.assertEqual(d.decision, "confirmed")
        self.assertGreaterEqual(d.confidence, 0.85)

    def test_out_of_scope(self):
        d = run_validation(finding(endpoint="https://evil.com/x"), policy_obj=policy(eligible=["SQL injection"]))
        self.assertEqual(d.decision, "out_of_scope")

    def test_missing_scope_fails_closed(self):
        ws, _ = prepare(finding())
        d = validate_finding(finding(), None, policy(eligible=["SQL injection"]), ws=ws)
        self.assertEqual(d.decision, "out_of_scope")

    def test_unauthorized_scope_fails_closed(self):
        d = run_validation(finding(), scope_obj=scope(authorized=False))
        self.assertEqual(d.decision, "out_of_scope")

    def test_missing_policy_fails_closed(self):
        ws, _ = prepare(finding())
        d = validate_finding(finding(), scope(), None, ws=ws)
        self.assertEqual(d.decision, "ineligible")

    def test_approval_gated_class_is_not_confirmed_by_silence(self):
        policy_obj = policy(eligible=["XSS"])
        d = run_validation(finding(category="sql-injection"), policy_obj=policy_obj)
        self.assertEqual(d.decision, "ineligible")

    def test_ineligible(self):
        d = run_validation(finding(), policy_obj=policy(prohibited=["SQL injection"]))
        self.assertEqual(d.decision, "ineligible")

    def test_false_positive_info_only_without_impact(self):
        d = run_validation(
            finding(id="vh-info", category="information-disclosure", impact="", measured_impact="", evidence=[]),
            policy_obj=policy(eligible=["Information disclosure"]),
        )
        self.assertEqual(d.decision, "false_positive")

    def test_duplicate(self):
        existing = [finding(id="vh-other")]
        d = run_validation(finding(), existing=existing)
        self.assertEqual(d.decision, "duplicate")

    def test_distinct_parameter_is_not_duplicate(self):
        existing = [finding(id="vh-other", parameter="other")]
        d = run_validation(finding(), existing=existing)
        self.assertEqual(d.decision, "confirmed")

    def test_needs_more_evidence_without_evidence(self):
        d = run_validation(finding(evidence=[], reproduction=[]))
        self.assertEqual(d.decision, "needs_more_evidence")

    def test_static_analysis_is_never_confirmed(self):
        d = run_validation(finding(proof_basis="static-analysis-unexecuted"))
        self.assertEqual(d.decision, "needs_more_evidence")

    def test_missing_proof_basis_is_not_confirmed(self):
        d = run_validation(finding(proof_basis=""))
        self.assertEqual(d.decision, "needs_more_evidence")

    def test_missing_measured_impact_is_not_confirmed(self):
        d = run_validation(finding(measured_impact=""))
        self.assertEqual(d.decision, "needs_more_evidence")

    def test_unarchived_inline_evidence_is_not_confirmed(self):
        target = finding()
        ws = Workspace(root=tempfile.mkdtemp(), config=load_config(), target="target").ensure()
        d = validate_finding(
            target, scope(), policy(eligible=["SQL injection"]), ws=ws
        )
        self.assertEqual(d.decision, "needs_more_evidence")
        self.assertTrue(any(c.step == "evidence integrity verified" and not c.passed for c in d.checks))

    def test_tampered_evidence_is_not_confirmed(self):
        target = finding()
        ws, service = prepare(target)
        blob = ws.evidence_dir / target.evidence[0].path.removeprefix("evidence/")
        blob.chmod(0o644)
        blob.write_bytes(b"tampered")
        d = validate_finding(
            target, scope(), policy(eligible=["SQL injection"]), ws=ws
        )
        self.assertEqual(d.decision, "needs_more_evidence")

    def test_decision_is_valid_vocabulary(self):
        d = run_validation(finding())
        self.assertIn(d.decision, DECISIONS)

    def test_reasoning_and_evidence_refs_present(self):
        d = run_validation(finding())
        self.assertTrue(d.reasoning)
        self.assertTrue(d.evidence_refs)
        self.assertTrue(all(c.step for c in d.checks))


class RecordValidationRoundtripTests(unittest.TestCase):
    def test_roundtrip_via_artex_tool(self):
        from vulnhunter.artex import ArtexTools

        ws, _ = prepare(finding())
        program = ws.program_dir
        program.mkdir(parents=True, exist_ok=True)
        (program / "scope.md").write_text(
            "# Scope\n\nauthorized: true\n\n## In scope\n\n- example.com\n", encoding="utf-8"
        )
        (program / "rules.md").write_text(
            "# Eligible Vulnerabilities\n\n- SQL injection\n", encoding="utf-8"
        )
        store = Store(ws)
        f = store.get_finding("vh-test")
        tools = ArtexTools(ws, scope(), store=store, agent="validator")
        d = validate_finding(f, scope(), policy(eligible=["SQL injection"]), store.load_findings(), ws=ws)
        self.assertEqual(d.decision, "confirmed")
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
        updated = store.get_finding(f.id)
        self.assertEqual(updated.status, "validated")
        self.assertEqual(len(updated.validation_history), 1)

    def test_non_validator_cannot_record_validation(self):
        from vulnhunter.artex import ArtexToolError, ArtexTools

        ws, _ = prepare(finding())
        tools = ArtexTools(ws, scope(), store=Store(ws), agent="worker")
        with self.assertRaises(ArtexToolError):
            tools.call("record_validation", {"finding_id": "vh-test", "decision": "confirmed"})

    def test_caller_cannot_forge_confirmed_decision(self):
        from vulnhunter.artex import ArtexToolError, ArtexTools

        ws, _ = prepare(finding(proof_basis="static-analysis-unexecuted"))
        tools = ArtexTools(ws, scope(), store=Store(ws), agent="validator")
        with self.assertRaises(ArtexToolError):
            tools.call(
                "record_validation",
                {"finding_id": "vh-test", "decision": "confirmed", "reasoning": "trust me"},
            )


if __name__ == "__main__":
    unittest.main()
