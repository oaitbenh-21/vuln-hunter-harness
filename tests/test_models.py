"""Data model and CVSS tests."""

from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.cvss import Cvss31, severity_from_score, severity_rank  # noqa: E402
from vulnhunter.models import Asset, Evidence, Finding, PlanTask  # noqa: E402


class CvssTests(unittest.TestCase):
    def test_known_critical_vector(self):
        v = Cvss31.parse("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H")
        self.assertEqual(v.base_score(), 9.8)

    def test_zero_impact_is_zero(self):
        v = Cvss31.parse("CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:N")
        self.assertEqual(v.base_score(), 0.0)

    def test_severity_from_score(self):
        self.assertEqual(severity_from_score(9.8), "critical")
        self.assertEqual(severity_from_score(7.5), "high")
        self.assertEqual(severity_from_score(5.0), "medium")
        self.assertEqual(severity_from_score(3.0), "low")
        self.assertEqual(severity_from_score(0.0), "informational")

    def test_severity_rank_order(self):
        self.assertGreater(severity_rank("critical"), severity_rank("high"))
        self.assertGreater(severity_rank("high"), severity_rank("medium"))
        self.assertGreater(severity_rank("medium"), severity_rank("low"))
        self.assertGreater(severity_rank("low"), severity_rank("informational"))


class FindingTests(unittest.TestCase):
    def test_id_is_stable(self):
        a = Finding(title="XSS in search", asset="example.com", category="xss")
        b = Finding(title="XSS in search", asset="example.com", category="xss")
        self.assertEqual(a.id, b.id)

    def test_severity_derived_from_cvss(self):
        f = Finding(title="RCE", cvss_vector="CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H")
        self.assertEqual(f.severity, "critical")

    def test_round_trip(self):
        f = Finding(
            title="Open redirect",
            category="open-redirect",
            severity="medium",
            asset="example.com",
            endpoint="https://example.com/login",
            evidence=[Evidence(kind="http", title="redirect", request="GET /login", response="302 Location: //evil")],
        )
        restored = Finding.from_dict(f.to_dict())
        self.assertEqual(restored.title, f.title)
        self.assertEqual(restored.severity, "medium")
        self.assertEqual(len(restored.evidence), 1)
        self.assertEqual(restored.evidence[0].kind, "http")


class EvidenceTests(unittest.TestCase):
    def test_round_trip(self):
        e = Evidence(kind="note", title="n", notes="body", request="r", response="s")
        r = Evidence.from_dict(e.to_dict())
        self.assertEqual(r.notes, "body")
        self.assertEqual(r.request, "r")


class AssetTests(unittest.TestCase):
    def test_round_trip(self):
        a = Asset(host="example.com", url="https://example.com/", status=200, tech=["nginx"])
        r = Asset.from_dict(a.to_dict())
        self.assertEqual(r.host, "example.com")
        self.assertEqual(r.tech, ["nginx"])


class PlanTaskTests(unittest.TestCase):
    def test_round_trip(self):
        t = PlanTask(id="t1", phase="1-recon", module="recon", agent="recon", description="d")
        r = PlanTask.from_dict(t.to_dict())
        self.assertEqual(r.id, "t1")
        self.assertEqual(r.agent, "recon")


if __name__ == "__main__":
    unittest.main()
