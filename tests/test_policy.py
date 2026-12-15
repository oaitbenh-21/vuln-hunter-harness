"""Program Rules Analyzer tests: classification, silence, contradiction, ambiguity, source."""

from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.policy import (  # noqa: E402
    CONDITIONAL,
    PERMISSION,
    PROHIBITION,
    UNKNOWN,
    analyze_program,
    compliance_report,
)


def write_program(files: dict[str, str]) -> str:
    tmp = tempfile.mkdtemp()
    for name, content in files.items():
        pathlib.Path(tmp, name).write_text(content, encoding="utf-8")
    return tmp


BASE_SCOPE = """\
---
authorized: true
program: "Test Program"
platform: "private"
---

## In scope

- example.com

## Out of scope

- internal.example.com
"""


class ScopeClassificationTests(unittest.TestCase):
    def test_scope_and_exclusions(self):
        policy = analyze_program(write_program({"scope.md": BASE_SCOPE}))
        self.assertTrue(any(r.category == "scope" and r.text == "example.com" and r.classification == PERMISSION for r in policy.rules))
        self.assertTrue(any(r.category == "exclusions" and r.text == "internal.example.com" and r.classification == PROHIBITION for r in policy.rules))

    def test_not_authorized_is_not_ready(self):
        scope = BASE_SCOPE.replace("authorized: true", "authorized: false")
        policy = analyze_program(write_program({"scope.md": scope}))
        self.assertFalse(policy.authorized)
        self.assertFalse(policy.ready)
        self.assertIn("do not test", compliance_report(policy))


class VulnerabilityClassTests(unittest.TestCase):
    def test_bare_class_under_eligible_is_permission(self):
        policy = analyze_program(write_program({
            "scope.md": BASE_SCOPE,
            "rules.md": "## Eligible vulnerabilities\n\n- SQL injection\n- Cross-site scripting\n",
        }))
        eligible = [r for r in policy.rules if r.category == "eligible_vulnerabilities"]
        self.assertTrue(any("SQL injection" in r.text and r.classification == PERMISSION for r in eligible))

    def test_bare_class_under_prohibited_is_prohibition(self):
        policy = analyze_program(write_program({
            "scope.md": BASE_SCOPE,
            "rules.md": "## Prohibited vulnerabilities\n\n- Denial of service\n",
        }))
        prohibited = [r for r in policy.rules if r.category == "prohibited_vulnerabilities"]
        self.assertTrue(any("Denial of service" in r.text and r.classification == PROHIBITION for r in prohibited))


class SilenceTests(unittest.TestCase):
    def test_missing_categories_are_unknown(self):
        policy = analyze_program(write_program({"scope.md": BASE_SCOPE}))
        self.assertIn("safe_harbor", policy.unknown_categories)
        self.assertIn("reporting", policy.unknown_categories)
        self.assertTrue(any(r.classification == UNKNOWN and "not specified" in r.text for r in policy.rules))

    def test_silence_is_not_permission(self):
        policy = analyze_program(write_program({"scope.md": BASE_SCOPE}))
        report = compliance_report(policy)
        self.assertIn("do not assume permitted", report)


class ContradictionTests(unittest.TestCase):
    def test_class_both_eligible_and_prohibited_is_conflict(self):
        policy = analyze_program(write_program({
            "scope.md": BASE_SCOPE,
            "rules.md": "## Eligible vulnerabilities\n\n- SQL injection\n\n## Prohibited vulnerabilities\n\n- SQL injection\n",
        }))
        self.assertTrue(policy.conflicts)
        self.assertFalse(policy.ready)

    def test_same_category_permission_and_prohibition(self):
        policy = analyze_program(write_program({
            "scope.md": BASE_SCOPE,
            "rules.md": "## Automation\n\n- Automated scanning is allowed\n- Automated scanning is not allowed\n",
        }))
        self.assertTrue(policy.conflicts)
        self.assertFalse(policy.ready)


class AmbiguityTests(unittest.TestCase):
    def test_contradictory_sentence_needs_review(self):
        policy = analyze_program(write_program({
            "scope.md": BASE_SCOPE,
            "rules.md": "## Data handling\n\n- You may access customer data, but do not download it\n",
        }))
        data = [r for r in policy.rules if r.category == "data_handling"]
        self.assertTrue(any(r.classification == UNKNOWN and r.needs_review for r in data))


class SourceAndConfidenceTests(unittest.TestCase):
    def test_rules_have_source_and_confidence(self):
        policy = analyze_program(write_program({
            "scope.md": BASE_SCOPE,
            "rules.md": "## Reporting\n\n- Report findings within 24 hours\n",
        }))
        reporting = [r for r in policy.rules if r.category == "reporting"]
        self.assertTrue(reporting)
        self.assertIn("rules.md", reporting[0].source)
        self.assertIn(":", reporting[0].source)
        self.assertIn(reporting[0].confidence, ("high", "medium", "low"))

    def test_conditional_rate_limit_rule(self):
        policy = analyze_program(write_program({"scope.md": BASE_SCOPE}))
        rate = [r for r in policy.rules if r.category == "rate_limits"]
        self.assertTrue(rate)
        self.assertEqual(rate[0].classification, CONDITIONAL)


if __name__ == "__main__":
    unittest.main()
