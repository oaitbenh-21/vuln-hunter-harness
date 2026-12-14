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
from vulnhunter.report import render_finding, render_index, run_json, write_finding_report  # noqa: E402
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


if __name__ == "__main__":
    unittest.main()
