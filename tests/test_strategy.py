"""Strategy generator tests: eligibility, approval gating, metadata, prioritization, persistence."""

from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.policy import PERMISSION, PROHIBITION, ProgramPolicy, ProgramRule  # noqa: E402
from vulnhunter.scope import Scope  # noqa: E402
from vulnhunter.strategy import generate_strategy, write_test_plan, read_test_plan  # noqa: E402


REQUIRED_FIELDS = [
    "id", "category", "endpoint", "why_interesting", "hypothesis", "auth_role",
    "preconditions", "method", "secure_behavior", "vulnerable_behavior",
    "allowed_methods", "request_budget", "side_effects", "rule_refs",
    "requires_approval", "validation_criteria", "priority", "status",
]


def make_policy(authorized=True, eligible=None, prohibited=None):
    rules = []
    for c in eligible or []:
        rules.append(ProgramRule("eligible_vulnerabilities", PERMISSION, c, "rules.md:1", "high"))
    for c in prohibited or []:
        rules.append(ProgramRule("prohibited_vulnerabilities", PROHIBITION, c, "rules.md:2", "high"))
    return ProgramPolicy(
        program="Test",
        platform="private",
        authorized=authorized,
        authorization_reference="",
        scope={"in_scope": ["example.com"], "out_of_scope": [], "rate_limits": {}},
        rules=rules,
    )


def make_scope():
    return Scope(authorized=True, in_scope=["example.com"], out_of_scope=[])


class EligibilityTests(unittest.TestCase):
    def test_prohibited_class_is_skipped(self):
        policy = make_policy(prohibited=["SQL injection"])
        tests = generate_strategy(policy, make_scope())
        self.assertFalse(any(t.category == "SQL injection" for t in tests))

    def test_eligible_class_requires_no_approval(self):
        policy = make_policy(eligible=["SQL injection"])
        tests = generate_strategy(policy, make_scope())
        sqli = [t for t in tests if t.category == "SQL injection"]
        self.assertTrue(sqli)
        self.assertFalse(sqli[0].requires_approval)
        self.assertTrue(any("rules.md" in r for r in sqli[0].rule_refs))

    def test_unknown_class_requires_approval(self):
        # No eligible/prohibited rules → everything is unknown → approval required.
        policy = make_policy()
        tests = generate_strategy(policy, make_scope())
        self.assertTrue(tests)
        self.assertTrue(all(t.requires_approval for t in tests))

    def test_not_authorized_generates_nothing(self):
        policy = make_policy(authorized=False, eligible=["SQL injection"])
        tests = generate_strategy(policy, make_scope())
        self.assertEqual(tests, [])


class MetadataTests(unittest.TestCase):
    def test_every_test_has_required_fields(self):
        tests = generate_strategy(make_policy(eligible=["SQL injection", "Cross-site scripting (XSS)"]), make_scope())
        for t in tests:
            for field in REQUIRED_FIELDS:
                self.assertTrue(hasattr(t, field), f"{t.category} missing {field}")

    def test_hypothesis_is_endpoint_specific(self):
        tests = generate_strategy(make_policy(eligible=["SQL injection"]), make_scope())
        for t in tests:
            # The hypothesis is templated with the endpoint/host, not a bare payload list.
            self.assertNotIn("{endpoint}", t.hypothesis)
            self.assertNotIn("{host}", t.hypothesis)


class HighValueClassCoverageTests(unittest.TestCase):
    def test_catalog_covers_high_value_bounty_classes(self):
        from vulnhunter.strategy import CATALOG

        for name in (
            "Authentication bypass",
            "IDOR / broken object-level authorization",
            "Server-side request forgery (SSRF)",
            "Excessive data exposure",
            "Mass assignment",
            "Business logic abuse",
            "Race condition",
            "OAuth / OIDC misconfiguration",
            "GraphQL abuse",
            "Subdomain takeover",
            "Secrets exposure in client code",
            "CORS misconfiguration",
        ):
            self.assertIn(name, CATALOG)

    def test_new_classes_generate_valid_tests(self):
        policy = make_policy(
            eligible=[
                "Authentication bypass",
                "Mass assignment",
                "Business logic abuse",
                "GraphQL abuse",
                "CORS misconfiguration",
            ]
        )
        tests = generate_strategy(policy, make_scope())
        cats = {t.category for t in tests}
        self.assertIn("Authentication bypass", cats)
        for t in tests:
            self.assertNotIn("{", t.hypothesis)
            self.assertNotIn("{", t.method)


class PrioritizationTests(unittest.TestCase):
    def test_tests_are_sorted_by_priority(self):
        tests = generate_strategy(make_policy(eligible=["SQL injection", "Information disclosure"]), make_scope())
        priorities = [t.priority for t in tests]
        self.assertEqual(priorities, sorted(priorities, reverse=True))

    def test_higher_impact_ranks_first(self):
        tests = generate_strategy(make_policy(eligible=["SQL injection", "Information disclosure"]), make_scope())
        cats = [t.category for t in tests]
        self.assertLess(cats.index("SQL injection"), cats.index("Information disclosure"))


class PersistenceTests(unittest.TestCase):
    def test_roundtrip_via_graph(self):
        import tempfile as _tmp
        from vulnhunter.artex import ArtexGraph
        from vulnhunter.config import Workspace, load_config

        tmp = _tmp.mkdtemp()
        ws = Workspace(root=tmp, config=load_config(), target="target").ensure()
        graph = ArtexGraph(ws)
        tests = generate_strategy(make_policy(eligible=["SQL injection"]), make_scope())
        write_test_plan(graph, tests)
        stored = read_test_plan(graph)
        self.assertEqual(len(stored), len(tests))
        self.assertIn("category", stored[0])


if __name__ == "__main__":
    unittest.main()
