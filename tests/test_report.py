"""Report generation tests: markdown, JSON, evidence, secret redaction."""

from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.config import Workspace, load_config  # noqa: E402
from vulnhunter.models import Evidence, Finding  # noqa: E402
from vulnhunter.report import render_finding, render_index, run as report_run, run_json, write_finding_report  # noqa: E402
from vulnhunter.storage import Store  # noqa: E402


def make_store():
    tmp = tempfile.mkdtemp()
    ws = Workspace(root=tmp, config=load_config(), target="target").ensure()
    return Store(ws), ws


class MarkdownRendering(unittest.TestCase):
    def test_render_contains_required_sections(self):
        f = Finding(
            title="Open redirect on login",
            category="open-redirect",
            severity="medium",
            asset="example.com",
            endpoint="https://example.com/login",
            description="The login endpoint reflects the next parameter.",
            impact="Attackers can phish credentials.",
            remediation="Validate the redirect target against an allow-list.",
        )
        md = render_finding(f)
        self.assertIn("# Open redirect on login", md)
        self.assertIn("## Summary", md)
        self.assertIn("## Impact", md)
        self.assertIn("## Remediation", md)
        self.assertIn("| Severity | **Medium** |", md)

    def test_evidence_included_and_redacted(self):
        f = Finding(
            title="Leak",
            category="information-disclosure",
            evidence=[
                Evidence(kind="http", title="capture", request="GET /x", response="Authorization: Bearer secretvalue123"),
            ],
        )
        md = render_finding(f)
        self.assertIn("## Evidence", md)
        self.assertNotIn("secretvalue123", md)
        self.assertIn("<redacted>", md)


class JsonExport(unittest.TestCase):
    def test_run_json_is_valid_list(self):
        store, _ = make_store()
        store.add_findings([Finding(title="A", category="xss", asset="example.com")])
        data = json.loads(run_json(store))
        self.assertIsInstance(data, list)
        self.assertEqual(data[0]["title"], "A")

    def test_run_json_single_finding(self):
        store, _ = make_store()
        f = Finding(title="B", category="xss", asset="example.com")
        store.add_findings([f])
        obj = json.loads(run_json(store, f.id))
        self.assertEqual(obj["id"], f.id)


class FileOutput(unittest.TestCase):
    def test_write_finding_report_creates_file(self):
        store, ws = make_store()
        f = Finding(title="Reported bug", severity="high", category="xss", asset="example.com")
        path = write_finding_report(ws, f)
        self.assertTrue(path.exists())
        self.assertIn("Reported bug", path.read_text(encoding="utf-8"))


class IndexRendering(unittest.TestCase):
    def test_index_counts(self):
        findings = [
            Finding(title="one", severity="high", category="xss", asset="a.com"),
            Finding(title="two", severity="low", category="xss", asset="a.com"),
        ]
        idx = render_index(findings, program="p")
        self.assertIn("| High | 1 |", idx)
        self.assertIn("| Low | 1 |", idx)

    def test_empty_index(self):
        idx = render_index([], program="p")
        self.assertIn("No findings recorded", idx)


class ProfessionalReportTests(unittest.TestCase):
    def test_render_has_behavior_and_impact_sections(self):
        f = Finding(
            title="Reflected XSS",
            category="xss",
            severity="high",
            asset="a.com",
            description="Search reflects the q parameter.",
            impact="Session hijacking via credential theft.",
            observed_impact="A script tag executed in the returned DOM.",
            remediation="Encode output contextually.",
        )
        md = render_finding(f)
        for section in ("## Severity rationale", "## Expected behavior", "## Actual behavior", "### Observed impact", "### Potential impact"):
            self.assertIn(section, md)
        self.assertIn("A script tag executed", md)

    def test_policy_refs_rendered(self):
        f = Finding(title="X", category="xss", asset="a.com")
        md = render_finding(f, policy_refs=["rules.md:1: XSS is eligible"])
        self.assertIn("## Program policy", md)
        self.assertIn("rules.md:1", md)

    def test_never_auto_submits(self):
        # Reports are files only and are marked for operator review, never auto-submitted.
        f = Finding(title="X", category="xss", asset="a.com")
        md = render_finding(f)
        self.assertIn("never submitted automatically", md)


class MeasuredImpactAndValidationRenderingTests(unittest.TestCase):
    def test_measured_impact_and_proof_basis_rendered(self):
        f = Finding(
            title="IDOR on invoices",
            category="idor",
            severity="high",
            asset="api.example.com",
            measured_impact="3 of 20 invoice ids returned another tenant's rows; 17 denied.",
            proof_basis="executed-live",
            counterevidence="Only tested ids from the same region; cross-region pending.",
        )
        md = render_finding(f)
        self.assertIn("## Measured impact", md)
        self.assertIn("3 of 20 invoice ids returned another tenant's rows", md)
        self.assertIn("**Proof basis:** executed-live", md)
        self.assertIn("### Counterevidence considered", md)

    def test_current_validation_schema_rendered(self):
        f = Finding(title="XSS", category="xss", asset="a.com")
        validation = {
            "decision": "confirmed",
            "confidence": 0.9,
            "reasoning": "Reproduced live with a negative control.",
            "checks": [
                {"step": "scope", "passed": True, "reason": "host in scope"},
                {"step": "proof_basis", "passed": True, "reason": "executed-live"},
            ],
            "evidence_refs": ["evidence/x/req.txt"],
        }
        f.validation = validation
        md = render_finding(f)
        self.assertIn("**Decision:** `confirmed`", md)
        self.assertIn("| scope | pass | host in scope |", md)
        self.assertIn("| proof_basis | pass | executed-live |", md)
        self.assertIn("Reproduced live with a negative control.", md)
        self.assertIn("evidence/x/req.txt", md)


class ConfirmedOnlyTests(unittest.TestCase):
    def test_run_reports_only_validated(self):
        from vulnhunter.evidence import EvidenceService

        store, ws = make_store()
        confirmed = Finding(
            id="vh-confirmed",
            title="Confirmed XSS",
            category="xss",
            asset="a.com",
            status="validated",
            evidence=[Evidence(kind="http", title="proof", request="GET /?q=<svg>", response="200 reflected")],
            validation={"decision": "confirmed", "reasoning": "verified"},
        )
        candidate = Finding(id="vh-candidate", title="Candidate XSS", category="xss", asset="a.com", status="candidate")
        store.add_findings([confirmed, candidate])
        EvidenceService(ws).attach_to_finding(confirmed)
        store.replace_finding(confirmed)
        result = report_run(ws, store)
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["skipped_unconfirmed"], 1)

    def test_run_refuses_tampered_or_unvalidated_evidence(self):
        from vulnhunter.evidence import EvidenceService

        store, ws = make_store()
        forged = Finding(
            id="vh-forged",
            title="Forged XSS",
            category="xss",
            asset="a.com",
            status="validated",
            evidence=[Evidence(kind="http", title="proof", request="GET /", response="200")],
            validation={"decision": "confirmed"},
        )
        store.add_findings([forged])
        EvidenceService(ws).attach_to_finding(forged)
        store.replace_finding(forged)
        blob = ws.evidence_dir / forged.evidence[0].path.removeprefix("evidence/")
        blob.chmod(0o644)
        blob.write_bytes(b"tampered")
        result = report_run(ws, store)
        self.assertEqual(result["count"], 0)
        self.assertEqual(result["skipped_integrity"][0]["reason"], "evidence integrity failure")

    def test_run_refuses_validated_status_without_canonical_validation(self):
        store, ws = make_store()
        forged = Finding(
            id="vh-status-only",
            title="Status only",
            category="xss",
            asset="a.com",
            status="validated",
            evidence=[Evidence(kind="http", title="proof", request="GET /", response="200")],
        )
        store.add_findings([forged])
        result = report_run(ws, store)
        self.assertEqual(result["count"], 0)
        self.assertEqual(result["skipped_integrity"][0]["reason"], "missing canonical confirmed validation")


if __name__ == "__main__":
    unittest.main()
