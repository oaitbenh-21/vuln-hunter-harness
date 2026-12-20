"""ARTEX-compatible tool layer tests: facts, assets, findings, goals, retests."""

from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.artex import ArtexToolError, call_tool  # noqa: E402
from vulnhunter.config import Workspace, load_config  # noqa: E402
from vulnhunter.scope import Scope  # noqa: E402
from vulnhunter.storage import Store  # noqa: E402


def make_env(authorized: bool = True, in_scope=None):
    tmp = tempfile.mkdtemp()
    ws = Workspace(root=tmp, config=load_config(), target="target").ensure()
    scope = Scope(
        program="Test Program",
        platform="private",
        authorized=authorized,
        in_scope=in_scope if in_scope is not None else ["http://target.test/*"],
        rps=1.0,
        concurrency=1,
        max_requests_per_minute=60,
    )
    store = Store(ws)
    return ws, scope, store


def call(name, args, env, agent="worker"):
    ws, scope, store = env
    return call_tool(name, args, ws=ws, scope=scope, store=store, agent=agent)


class FactTools(unittest.TestCase):
    def test_record_fact_redacts_and_lists(self):
        env = make_env()
        res = call(
            "record_fact",
            {
                "summary": "Search returns SQL errors for quote input",
                "detail": "seen Authorization: Bearer supersecrettoken123",
                "evidence": "HTTP 500 SQLITE_ERROR",
                "confidence": "observed",
                "source": "tool_output",
            },
            env,
        )
        self.assertFalse(res["deduped"])
        self.assertNotIn("supersecrettoken123", res["fact"]["detail"])
        self.assertIn("<redacted>", res["fact"]["detail"])
        listed = call("list_facts", {}, env)
        self.assertEqual(listed["total"], 1)
        self.assertEqual(listed["facts"][0]["id"], res["id"])
        detail = call("node_detail", {"id": res["id"]}, env)
        self.assertEqual(detail["kind"], "fact")

    def test_record_fact_dedupes_same_summary_and_intent(self):
        env = make_env()
        first = call("record_fact", {"summary": "same fact"}, env)
        second = call("record_fact", {"summary": "  same   fact "}, env)
        self.assertTrue(second["deduped"])
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(call("list_facts", {}, env)["total"], 1)

    def test_list_facts_paginates_and_filters(self):
        env = make_env()
        for i in range(3):
            call("record_fact", {"summary": f"finding number {i}"}, env)
        page = call("list_facts", {"limit": 2}, env)
        self.assertEqual(len(page["facts"]), 2)
        self.assertTrue(page["has_more"])
        older = call("list_facts", {"limit": 2, "before": page["next_before"]}, env)
        self.assertEqual(len(older["facts"]), 1)
        filtered = call("list_facts", {"q": "number 1"}, env)
        self.assertEqual(filtered["total"], 1)

    def test_record_fact_rejects_bad_enums(self):
        env = make_env()
        with self.assertRaises(ArtexToolError):
            call("record_fact", {"summary": "x", "source": "made_up"}, env)
        with self.assertRaises(ArtexToolError):
            call("record_fact", {"summary": "x", "confidence": "certain"}, env)


class AssetTools(unittest.TestCase):
    def test_insert_list_and_untested(self):
        env = make_env()
        res = call(
            "insert_assets",
            {
                "assets": [
                    {"type": "endpoint", "url": "http://target.test/rest/products"},
                    {"type": "domain", "value": "target.test", "host": "target.test"},
                ]
            },
            env,
        )
        self.assertEqual(res["inserted"], 2)
        assets = call("list_assets", {}, env)
        self.assertEqual(assets["total"], 2)
        self.assertEqual(call("list_assets", {"q": "products"}, env)["total"], 1)
        first_id = res["ids"][0]
        call(
            "record_coverage",
            {
                "asset_id": first_id,
                "discovery_artifact": {
                    "wordlist_run": "wordlists/api.txt",
                    "nested_paths": True,
                    "parameters_tested": ["q"],
                    "method_matrix": ["GET"],
                    "static_docs_js_reviewed": True,
                },
            },
            env,
        )
        untested = call("list_untested_assets", {}, env)
        self.assertEqual(untested["total"], 1)
        self.assertEqual(untested["assets"][0]["id"], res["ids"][1])
        # Re-inserting the same assets is idempotent.
        again = call("insert_assets", {"assets": [{"type": "domain", "value": "target.test"}]}, env)
        self.assertEqual(again["inserted"], 0)
        self.assertEqual(again["existing"], 1)


class FindingTools(unittest.TestCase):
    def test_report_finding_requires_evidence_and_scope(self):
        env = make_env()
        with self.assertRaises(ArtexToolError):
            call(
                "report_finding",
                {
                    "summary": "No evidence",
                    "severity": "high",
                    "endpoint": "http://target.test/x",
                    "evidence": [],
                },
                env,
            )
        with self.assertRaises(ArtexToolError):
            call(
                "report_finding",
                {
                    "summary": "Out of scope",
                    "severity": "high",
                    "endpoint": "http://evil.test/x",
                    "evidence": "HTTP 200",
                },
                env,
            )

    def test_report_finding_creates_candidate_and_redacts(self):
        env = make_env()
        res = call(
            "report_finding",
            {
                "summary": "SQL injection in search",
                "vulnclass": "sqli",
                "severity": "high",
                "confidence": 0.95,
                "endpoint": "http://target.test/rest/products/search",
                "parameter": "q",
                "evidence": "Cookie: session=supersecretcookie; response 500",
                "description": "quote breaks SQL",
                "impact": "full database read",
                "measured_impact": "2 of 5 payloads returned extra rows",
                "proof_basis": "executed-live",
                "counterevidence": "benign q returns normal set",
                "confidence_rationale": "error-based and union proof",
            },
            env,
        )
        self.assertEqual(res["status"], "candidate")
        ws, _, store = env
        finding = store.get_finding(res["finding_id"])
        self.assertIsNotNone(finding)
        self.assertEqual(finding.status, "candidate")
        self.assertEqual(finding.measured_impact, "2 of 5 payloads returned extra rows")
        self.assertEqual(finding.proof_basis, "executed-live")
        self.assertEqual(finding.counterevidence, "benign q returns normal set")
        self.assertEqual(finding.confidence_rationale, "error-based and union proof")
        self.assertNotIn("supersecretcookie", finding.evidence[0].notes)
        detail = call("node_detail", {"id": res["node_id"]}, env)
        self.assertEqual(detail["kind"], "finding")
        self.assertEqual(detail["node"]["measured_impact"], "2 of 5 payloads returned extra rows")
        listed = call("list_findings", {}, env)
        self.assertEqual(listed["total"], 1)
        self.assertEqual(listed["findings"][0]["node_id"], res["node_id"])

    def test_report_finding_duplicate_warning_and_extend(self):
        env = make_env()
        call(
            "report_finding",
            {
                "summary": "SQL injection in search",
                "vulnclass": "sqli",
                "severity": "high",
                "endpoint": "http://target.test/search",
                "parameter": "q",
                "evidence": "first proof",
            },
            env,
        )
        second = call(
            "report_finding",
            {
                "summary": "Different summary same defect",
                "vulnclass": "sqli",
                "severity": "high",
                "endpoint": "http://target.test/search",
                "parameter": "q",
                "evidence": "second proof",
            },
            env,
        )
        self.assertTrue(second.get("duplicate_warnings"))
        # Extending an existing finding adds evidence without dropping other findings.
        call(
            "report_finding",
            {
                "summary": "SQL injection in search",
                "vulnclass": "sqli",
                "severity": "high",
                "endpoint": "http://target.test/search",
                "parameter": "q",
                "evidence": "extension proof",
                "finding_id": second["finding_id"],
            },
            env,
        )
        _, _, store = env
        findings = store.load_findings()
        self.assertEqual(len(findings), 2)
        extended = store.get_finding(second["finding_id"])
        self.assertEqual(len(extended.evidence), 2)

    def test_unauthorized_program_rejects_writes(self):
        env = make_env(authorized=False)
        with self.assertRaises(ArtexToolError):
            call("record_fact", {"summary": "nope"}, env)
        overview = call("graph_overview", {}, env)
        self.assertFalse(overview["task"]["authorized"])


class GoalIntentTools(unittest.TestCase):
    def test_goals_constraints_intents_hypotheses_brief(self):
        env = make_env()
        goals = call(
            "set_goals",
            {"goals": [{"text": "Prove SQL injection", "vulnclass": "sqli"}]},
            env,
        )
        self.assertEqual(goals["total"], 1)
        call("set_constraints", {"constraints": [{"type": "deny", "text": "no brute force on target.test"}]}, env)
        call("add_hint", {"text": "focus on /rest/products/search"}, env)
        intents = call(
            "add_intent",
            {"intents": [{"summary": "Test q parameter on search endpoint"}]},
            env,
        )
        self.assertEqual(intents["added"], 1)
        again = call(
            "add_intent",
            {"intents": [{"summary": "  test q parameter on search endpoint "}]},
            env,
        )
        self.assertEqual(again["added"], 0)
        self.assertEqual(len(again["skipped_duplicates"]), 1)
        call("record_fact", {"summary": "baseline search returns products", "intent_id": intents["ids"][0], "confidence": "observed", "source": "tool_output"}, env)
        ctx = call("get_intent_context", {"intent_id": intents["ids"][0]}, env)
        self.assertEqual(len(ctx["facts"]), 1)
        hyp = call("upsert_hypothesis", {"statement": "q is injectable", "status": "open"}, env)
        call("upsert_hypothesis", {"hypothesis_id": hyp["id"], "status": "proven", "evidence": "union proof"}, env)
        brief = call("task_brief", {}, env)
        self.assertEqual(len(brief["goals"]), 1)
        self.assertEqual(len(brief["constraints"]), 1)
        self.assertEqual(len(brief["hints"]), 1)
        self.assertEqual(len(brief["hypotheses_open"]), 0)
        overview = call("graph_overview", {}, env)
        self.assertEqual(len(overview["hypotheses_closed"]), 1)
        self.assertEqual(overview["facts_total"], 1)

    def test_prove_goal_evidence_rules(self):
        env = make_env()
        goal = call("set_goals", {"goals": ["Goal A"]}, env)["goals"][0]
        inferred = call("record_fact", {"summary": "guess", "confidence": "inferred"}, env)
        observed_response = call(
            "record_fact",
            {"summary": "page said success", "confidence": "observed", "source": "target_response"},
            env,
        )
        observed_tool = call(
            "record_fact",
            {"summary": "sqlmap confirmed union", "confidence": "observed", "source": "tool_output"},
            env,
        )
        with self.assertRaises(ArtexToolError):
            call("prove_goal", {"goal_id": goal["id"], "evidence_id": inferred["id"]}, env)
        with self.assertRaises(ArtexToolError):
            call(
                "prove_goal",
                {"goal_id": goal["id"], "evidence_id": observed_response["id"]},
                env,
            )
        res = call("prove_goal", {"goal_id": goal["id"], "evidence_id": observed_tool["id"], "reason": "proof"}, env)
        self.assertEqual(res["goal"]["status"], "met")
        self.assertTrue(res["all_goals_met"])

    def test_prove_goal_requires_validated_finding(self):
        env = make_env()
        goal = call("set_goals", {"goals": ["Goal A"]}, env)["goals"][0]
        finding = call(
            "report_finding",
            {
                "summary": "SQLi",
                "severity": "high",
                "endpoint": "http://target.test/search",
                "evidence": "proof",
            },
            env,
        )
        node_id = finding["node_id"]
        with self.assertRaises(ArtexToolError):
            call("prove_goal", {"goal_id": goal["id"], "evidence_id": node_id}, env)
        _, _, store = env
        f = store.get_finding(finding["finding_id"])
        f.status = "validated"
        store.save_findings([f])
        res = call("prove_goal", {"goal_id": goal["id"], "evidence_id": node_id}, env)
        self.assertEqual(res["goal"]["status"], "met")

    def test_goal_met_marks_all_open_goals(self):
        env = make_env()
        call("set_goals", {"goals": ["A", "B"]}, env)
        res = call("goal_met", {"reason": "operator wrap-up"}, env)
        self.assertEqual(res["marked"], 2)
        self.assertTrue(res["task_complete"])


class CredentialRetestTools(unittest.TestCase):
    def test_credentials_secret_not_listed(self):
        env = make_env()
        res = call(
            "save_task_credential",
            {"name": "tester", "username": "user@target.test", "secret": "hunter2secret"},
            env,
        )
        self.assertNotIn("hunter2secret", str(res))
        listed = call("list_task_credentials", {}, env)
        self.assertNotIn("hunter2secret", str(listed))
        self.assertTrue(listed["credentials"][0]["has_secret"])

    def test_retest_context_and_verdict_requirements(self):
        env = make_env()
        finding = call(
            "report_finding",
            {
                "summary": "SQLi",
                "severity": "high",
                "endpoint": "http://target.test/search",
                "evidence": "original proof",
            },
            env,
        )
        ctx = call("get_finding_retest_context", {"finding_id": finding["finding_id"]}, env)
        self.assertEqual(ctx["finding"]["id"], finding["finding_id"])
        with self.assertRaises(ArtexToolError):
            call(
                "record_finding_retest_result",
                {
                    "finding_id": finding["finding_id"],
                    "verdict": "reproduced",
                    "summary": "still works",
                    "evidence": "request/response",
                },
                env,
            )
        saved = call(
            "record_finding_retest_result",
            {
                "finding_id": finding["finding_id"],
                "verdict": "reproduced",
                "summary": "still works",
                "evidence": "request/response",
                "negative_control": "benign q returns normal rows",
            },
            env,
        )
        self.assertEqual(saved["retest"]["verdict"], "reproduced")


if __name__ == "__main__":
    unittest.main()
