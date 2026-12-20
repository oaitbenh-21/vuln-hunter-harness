"""End-to-end workflow security: transitions, ingest sanitization, validate/report integrity."""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from vulnhunter.config import Workspace, load_config  # noqa: E402
from vulnhunter.evidence import EvidenceService  # noqa: E402
from vulnhunter.models import Evidence, Finding  # noqa: E402
from vulnhunter.report import run as report_run  # noqa: E402
from vulnhunter.storage import Store  # noqa: E402


def write_program(root: pathlib.Path, target: str = "target") -> None:
    program = root / "programs" / target
    program.mkdir(parents=True, exist_ok=True)
    (program / "scope.md").write_text(
        "# Scope\n\nauthorized: true\n\n## In scope\n\n- example.com\n", encoding="utf-8"
    )
    (program / "rules.md").write_text(
        "# Eligible Vulnerabilities\n\n- SQL injection\n", encoding="utf-8"
    )


def workspace(root: pathlib.Path, target: str = "target") -> Workspace:
    return Workspace(root=root, config=load_config(None, root), target=target).ensure()


def run_vh(root: pathlib.Path, *args: str):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "vh"), *args, "--root", str(root), "--target", "target"],
        cwd=str(ROOT),
        text=True,
        capture_output=True,
        timeout=30,
    )
    return proc


def solid_finding(fid: str = "vh-flow") -> Finding:
    return Finding(
        id=fid,
        title="SQL injection on search",
        category="sql-injection",
        severity="high",
        asset="example.com",
        endpoint="https://example.com/search",
        parameter="q",
        description="Search concatenates q into SQL without parameterization.",
        impact="An attacker can read arbitrary database rows and extract sensitive user data.",
        measured_impact="2 of 2 quote payloads returned SQL errors; benign control did not.",
        proof_basis="executed-live",
        reproduction=["Submit ' OR 1=1-- in q"],
        evidence=[Evidence(kind="http", title="SQL error", request="GET /search?q='", response="SQLITE_ERROR")],
    )


class TransitionTests(unittest.TestCase):
    def test_add_findings_cannot_promote_existing_candidate(self):
        root = pathlib.Path(tempfile.mkdtemp())
        store = Store(workspace(root))
        candidate = Finding(id="vh-one", title="SQLi", category="sql-injection", status="candidate")
        store.add_findings([candidate])
        incoming = Finding(
            id="vh-one",
            title="SQLi",
            category="sql-injection",
            status="validated",
            validation={"decision": "confirmed"},
            validation_history=[{"decision": "confirmed"}],
        )
        store.add_findings([incoming])
        stored = store.get_finding("vh-one")
        self.assertEqual(stored.status, "candidate")
        self.assertEqual(stored.validation, {})
        self.assertEqual(stored.validation_history, [])

    def test_upsert_preserves_validated_transition_state(self):
        root = pathlib.Path(tempfile.mkdtemp())
        store = Store(workspace(root))
        original = Finding(
            id="vh-one",
            title="SQLi",
            category="sql-injection",
            status="validated",
            validation={"decision": "confirmed"},
            validation_history=[{"decision": "confirmed"}],
        )
        store.add_findings([original])
        incoming = Finding(id="vh-one", title="SQLi", category="sql-injection", status="candidate")
        store.upsert_finding(incoming)
        stored = store.get_finding("vh-one")
        self.assertEqual(stored.status, "validated")
        self.assertEqual(stored.validation.get("decision"), "confirmed")
        self.assertEqual(len(stored.validation_history), 1)

    def test_ingest_demotes_privileged_status_and_clears_validation(self):
        root = pathlib.Path(tempfile.mkdtemp())
        write_program(root)
        payload = {
            "id": "vh-ingest",
            "title": "SQL injection",
            "category": "sql-injection",
            "asset": "example.com",
            "endpoint": "https://example.com/search",
            "status": "validated",
            "validation": {"decision": "confirmed"},
            "validation_history": [{"decision": "confirmed"}],
            "evidence": [{"kind": "http", "request": "GET /", "response": "200"}],
        }
        source = root / "input.json"
        source.write_text(json.dumps(payload), encoding="utf-8")
        proc = run_vh(root, "ingest", str(source), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        stored = Store(workspace(root)).get_finding("vh-ingest")
        self.assertIsNotNone(stored)
        self.assertEqual(stored.status, "candidate")
        self.assertEqual(stored.validation, {})
        self.assertEqual(stored.validation_history, [])


class ValidateReportFlowTests(unittest.TestCase):
    def test_cli_validate_and_report_require_intact_evidence(self):
        root = pathlib.Path(tempfile.mkdtemp())
        write_program(root)
        ws = workspace(root)
        store = Store(ws)
        finding = solid_finding()
        store.add_findings([finding])
        EvidenceService(ws).attach_to_finding(finding)
        store.replace_finding(finding)

        proc = run_vh(root, "validate", finding.id, "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result["results"][0]["decision"], "confirmed")
        validated = store.get_finding(finding.id)
        self.assertEqual(validated.status, "validated")
        self.assertEqual(validated.validation.get("decision"), "confirmed")
        self.assertEqual(len(validated.validation_history), 1)

        report = report_run(ws, store)
        self.assertEqual(report["count"], 1)
        self.assertTrue(pathlib.Path(report["reports"][0]).exists())

        blob = ws.evidence_dir / validated.evidence[0].path.removeprefix("evidence/")
        blob.chmod(0o644)
        blob.write_bytes(b"tampered")
        report = report_run(ws, store)
        self.assertEqual(report["count"], 0)
        self.assertEqual(report["skipped_integrity"][0]["reason"], "evidence integrity failure")


if __name__ == "__main__":
    unittest.main()
