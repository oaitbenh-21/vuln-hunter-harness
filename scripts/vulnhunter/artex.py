"""ARTEX-compatible knowledge-graph tools for VulnHunter.

ARTEX coordinates its agents around a dual graph (assets + exploration nodes:
goals, intents, facts, findings, hypotheses, coverage, hints, constraints and
task credentials) exposed through a tool set. VulnHunter ships its own guarded
engine and JSON store, so this module ports the *core* ARTEX domain tools onto a
local per-target graph at ``results/<target>/artex/graph.json``.

The tool semantics mirror ARTEX's ``agent/tools*.go`` where it matters for
safety:

* Findings are always created as ``candidate``; only ``validator`` (via
  ``vh validate``) promotes a finding to ``validated``.
* ``prove_goal`` refuses a fact whose source is ``target_response`` and refuses
  findings that are not ``validated``.
* ``report_finding`` rejects endpoints outside the program scope.
* Secrets are redacted before anything is written to the graph or findings.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from .config import Workspace
from .evidence import EvidenceService
from .models import Evidence, Finding
from .scope import Scope
from .storage import Store
from .utils import ensure_dir, redact_secrets, utc_now, url_host, write_text
from .validation import DECISIONS, _status_for, validate_finding


SEVERITIES = ("critical", "high", "medium", "low", "informational")
FACT_SOURCES = (
    "target_response",
    "tool_output",
    "third_party_intel",
    "operator_input",
    "inference",
)
FACT_CONFIDENCE = ("observed", "inferred")
FACT_OUTCOMES = ("positive", "negative", "inconclusive")
INTENT_STATES = ("open", "running", "done", "blocked", "exhausted", "paused")
HYPOTHESIS_STATES = ("open", "proven", "refuted", "closed")
RETEST_VERDICTS = ("reproduced", "fixed", "inconclusive")
CONSTRAINT_TYPES = ("allow", "deny")

GRAPH_KEYS = (
    "goals",
    "intents",
    "facts",
    "findings",
    "hints",
    "assets",
    "hypotheses",
    "coverage",
    "credentials",
    "constraints",
    "retests",
    "test_plan",
    "validations",
)


class ArtexToolError(ValueError):
    """Raised when an ARTEX tool call violates validation or safety rules."""


def _norm_text(value: Any) -> str:
    return " ".join(str(value or "").split()).strip().lower()


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]


def _redact(value: Any) -> Any:
    """Recursively redact obvious secrets from strings destined for disk."""
    if isinstance(value, str):
        return redact_secrets(value)
    if isinstance(value, list):
        return [_redact(v) for v in value]
    if isinstance(value, dict):
        return {k: _redact(v) for k, v in value.items()}
    return value


def _clamp_confidence(value: Any, default: float = 0.6) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if number != number:  # NaN
        return default
    return max(0.0, min(1.0, number))


def _clamp_limit(value: Any, default: int = 20, maximum: int = 100) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    if number <= 0:
        return default
    return min(maximum, number)


class ArtexGraph:
    """JSON-file-backed knowledge graph for one target."""

    def __init__(self, ws: Workspace) -> None:
        self.ws = ws
        self.dir = ws.results_dir / "artex"
        self.path = self.dir / "graph.json"
        self._lock = threading.Lock()

    def _empty(self) -> dict[str, Any]:
        now = utc_now()
        return {
            "version": 1,
            "next_id": 1,
            "created_at": now,
            "updated_at": now,
            **{key: [] for key in GRAPH_KEYS},
        }

    def load(self) -> dict[str, Any]:
        default = self._empty()
        if not self.path.exists():
            return default
        try:
            data = json.loads(self.path.read_text(encoding="utf-8") or "{}")
        except (OSError, json.JSONDecodeError):
            return default
        if not isinstance(data, dict):
            return default
        for key, value in default.items():
            data.setdefault(key, value)
        for key in GRAPH_KEYS:
            if not isinstance(data.get(key), list):
                data[key] = []
        try:
            data["next_id"] = max(1, int(data.get("next_id", 1)))
        except (TypeError, ValueError):
            data["next_id"] = 1
        return data

    def save(self, graph: dict[str, Any]) -> None:
        graph["updated_at"] = utc_now()
        ensure_dir(self.dir)
        write_text(self.path, json.dumps(graph, indent=2, ensure_ascii=False))

    def new_id(self, graph: dict[str, Any]) -> int:
        node_id = int(graph.get("next_id", 1))
        graph["next_id"] = node_id + 1
        return node_id

    def mutate(self, fn):
        with self._lock:
            graph = self.load()
            result = fn(graph)
            self.save(graph)
            return result


def _find_node(graph: dict[str, Any], node_id: Any) -> tuple[str, dict[str, Any] | None]:
    try:
        wanted = int(node_id)
    except (TypeError, ValueError):
        wanted = None
    if wanted is None:
        return "", None
    kind_for_key = {
        "goals": "goal",
        "intents": "intent",
        "facts": "fact",
        "findings": "finding",
        "hints": "hint",
        "assets": "asset",
        "hypotheses": "hypothesis",
        "coverage": "coverage",
        "credentials": "credential",
        "constraints": "constraint",
        "retests": "retest",
    }
    for key, kind in kind_for_key.items():
        for item in graph.get(key, []):
            if isinstance(item, dict) and item.get("id") == wanted:
                return kind, item
    return "", None


def _node_kind(graph: dict[str, Any], node_id: Any) -> str:
    return _find_node(graph, node_id)[0]


def _compact_fact(fact: dict[str, Any], limit: int = 240) -> dict[str, Any]:
    summary = str(fact.get("summary", ""))
    if len(summary) > limit:
        summary = summary[:limit] + "..."
    out: dict[str, Any] = {
        "id": fact.get("id"),
        "summary": summary,
        "confidence": fact.get("confidence"),
        "source": fact.get("source"),
        "origin": fact.get("origin"),
        "outcome": fact.get("outcome"),
    }
    if fact.get("intent_id"):
        out["from_intent"] = fact.get("intent_id")
    return out


def _compact_intent(intent: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": intent.get("id"),
        "summary": intent.get("summary"),
        "state": intent.get("state"),
    }
    if intent.get("asset_ids"):
        out["asset_ids"] = intent.get("asset_ids")
    if intent.get("parent_ids"):
        out["parents"] = intent.get("parent_ids")
    if intent.get("priority") is not None:
        out["priority"] = intent.get("priority")
    return out


def _compact_finding(finding: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": finding.get("id"),
        "vulnclass": finding.get("category", ""),
        "severity": finding.get("severity", "informational"),
        "summary": finding.get("title", ""),
        "status": finding.get("status", "candidate"),
        "endpoint": finding.get("endpoint", ""),
        "parameter": finding.get("parameter", ""),
        "confidence": finding.get("confidence", 0.0),
    }


TOOL_SPECS: dict[str, dict[str, Any]] = {
    "list_tools": {"kind": "read", "summary": "List the ARTEX-compatible tools."},
    "graph_overview": {
        "kind": "read",
        "summary": "Full task situation: goals, intents, recent facts, assets, findings, coverage, hypotheses, hints, constraints.",
    },
    "task_brief": {"kind": "read", "summary": "Compact brief for workers: goals, intents, recent facts/findings, hypotheses, hints."},
    "record_fact": {
        "kind": "write",
        "summary": "Record an exploration conclusion/fact in the graph. Declare source and confidence; redact secrets.",
    },
    "list_facts": {"kind": "read", "summary": "Page through exploration facts newest first, optionally filtered by keyword."},
    "node_detail": {"kind": "read", "summary": "Return the full record for a graph node id (goal/intent/fact/finding/asset/...)."},
    "insert_assets": {"kind": "write", "summary": "Register new assets/endpoints/fingerprints/credentials in the asset graph."},
    "list_assets": {"kind": "read", "summary": "List or search registered assets; optionally only untested assets."},
    "list_untested_assets": {"kind": "read", "summary": "List registered assets with no recorded coverage."},
    "report_finding": {
        "kind": "write",
        "summary": "Record a confirmed candidate finding (PoC required). Always candidate status; never validated.",
    },
    "add_finding": {"kind": "write", "summary": "Alias of report_finding."},
    "list_findings": {"kind": "read", "summary": "List recorded findings (compact)."},
    "list_task_findings": {"kind": "read", "summary": "Alias of list_findings."},
    "set_goals": {"kind": "write", "summary": "Add/update the task's final verifiable goals."},
    "list_goals": {"kind": "read", "summary": "List goals and their states."},
    "prove_goal": {"kind": "write", "summary": "Mark a goal met with valid evidence (observed fact or validated finding)."},
    "goal_met": {"kind": "write", "summary": "Heavyweight: declare the whole task complete and mark all open goals met."},
    "add_intent": {"kind": "write", "summary": "Add exploration intents (deduped against open/running/paused intents)."},
    "list_intents": {"kind": "read", "summary": "List exploration intents, optionally filtered by state."},
    "get_intent_context": {"kind": "read", "summary": "Show one intent with its parent links, produced facts and findings."},
    "add_hint": {"kind": "write", "summary": "Add a strategic hint for the planner."},
    "add_task_hint": {"kind": "write", "summary": "Alias of add_hint."},
    "set_constraints": {"kind": "write", "summary": "Register allow/deny operational constraints."},
    "list_constraints": {"kind": "read", "summary": "List registered allow/deny constraints."},
    "record_coverage": {"kind": "write", "summary": "Record a discovery/coverage artifact for an asset."},
    "upsert_hypothesis": {"kind": "write", "summary": "Create or update a hypothesis with status and evidence."},
    "list_hypotheses": {"kind": "read", "summary": "List open and closed hypotheses."},
    "save_task_credential": {"kind": "write", "summary": "Save an authorized test credential (never echoed in list results)."},
    "list_task_credentials": {"kind": "read", "summary": "List saved test credentials metadata (secrets omitted)."},
    "get_finding_retest_context": {"kind": "read", "summary": "Read a finding plus prior retests for a retest session."},
    "record_finding_retest_result": {"kind": "write", "summary": "Record a retest verdict: reproduced, fixed, or inconclusive."},
    "get_finding_validation_context": {"kind": "read", "summary": "Read a finding plus scope/eligibility and prior validations for independent review."},
    "record_validation": {"kind": "write", "summary": "Record an independent validation decision (confirmed/needs_more_evidence/false_positive/duplicate/out_of_scope/ineligible) with reasoning and evidence refs."},
    "list_validations": {"kind": "read", "summary": "List recorded validation decisions."},
}


def _compact_goal(goal: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": goal.get("id"),
        "text": goal.get("text"),
        "vulnclass": goal.get("vulnclass", ""),
        "status": goal.get("status", "open"),
        "evidence_id": goal.get("evidence_id"),
        "reason": goal.get("reason", ""),
    }


def _compact_asset(asset: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": asset.get("id"),
        "type": asset.get("type"),
        "value": asset.get("value"),
        "host": asset.get("host", ""),
        "url": asset.get("url", ""),
        "props": asset.get("props", {}),
    }


def _compact_credential(cred: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in cred.items() if k not in ("secret", "password", "token")}
    out["has_secret"] = bool(cred.get("secret") or cred.get("password") or cred.get("token"))
    return out


class ArtexTools:
    """Implementation of the ARTEX-compatible tool handlers for one target."""

    def __init__(
        self,
        ws: Workspace,
        scope: Scope,
        store: Store | None = None,
        agent: str = "worker",
    ) -> None:
        self.ws = ws
        self.scope = scope
        self.store = store or Store(ws)
        self.agent = agent or "worker"
        self.graph = ArtexGraph(ws)

    # -- validation helpers ------------------------------------------------
    def _require_authorized(self) -> None:
        if not self.scope.authorized:
            raise ArtexToolError(
                "program is not marked authorized: set authorized: true in "
                "programs/<target>/scope.md only after confirming written permission"
            )

    def _require_scope(self, target: str) -> None:
        decision = self.scope.check(target)
        if not decision.allowed:
            raise ArtexToolError(f"out of scope ({target}): {decision.reason}")

    def _find_goal(self, graph: dict[str, Any], goal_id: Any) -> dict[str, Any] | None:
        for goal in graph.get("goals", []):
            if str(goal.get("id")) == str(goal_id):
                return goal
        return None

    # -- dispatch ----------------------------------------------------------
    def call(self, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(name, str) or not name:
            raise ArtexToolError("tool name is required")
        args = args if isinstance(args, dict) else {}
        alias = {
            "add_finding": "report_finding",
            "record_finding": "report_finding",
            "list_task_findings": "list_findings",
            "add_task_hint": "add_hint",
            "record_fact": "record_fact",
            "add_fact": "record_fact",
            "insert_assets": "insert_assets",
            "add_assets": "insert_assets",
        }.get(name, name)
        handler = getattr(self, f"op_{alias}", None)
        if handler is None:
            raise ArtexToolError(
                f"unknown tool '{name}'. Available tools: {', '.join(sorted(TOOL_SPECS))}"
            )
        return handler(args)

    # -- read tools --------------------------------------------------------
    def op_list_tools(self, args: dict[str, Any]) -> dict[str, Any]:
        return {
            "tools": [
                {"name": name, **spec} for name, spec in sorted(TOOL_SPECS.items())
            ]
        }

    def op_graph_overview(self, args: dict[str, Any]) -> dict[str, Any]:
        graph = self.graph.load()
        findings = sorted(self.store.load_findings(), key=lambda f: f.sort_key())
        assets = graph.get("assets", [])
        by_type: dict[str, int] = {}
        for asset in assets:
            key = str(asset.get("type", "asset"))
            by_type[key] = by_type.get(key, 0) + 1
        covered_ids = {c.get("asset_id") for c in graph.get("coverage", []) if c.get("asset_id")}
        covered_assets = sum(1 for a in assets if a.get("id") in covered_ids)
        coverage_pct = round((covered_assets / len(assets)) * 100.0, 1) if assets else None
        intents = graph.get("intents", [])
        open_running = [
            _compact_intent(i) for i in intents if i.get("state") in ("open", "running", "paused")
        ]
        recent_done = [
            _compact_intent(i) for i in intents if i.get("state") not in ("open", "running", "paused")
        ][-10:]
        facts = graph.get("facts", [])
        recent_facts = [_compact_fact(f) for f in facts[-10:]]
        goals = [_compact_goal(g) for g in graph.get("goals", [])]
        all_goals_met = bool(goals) and all(g.get("status") == "met" for g in goals)
        task_complete = all_goals_met and not any(
            i.get("state") in ("open", "running") for i in intents
        )
        hypotheses = graph.get("hypotheses", [])
        return {
            "task": {
                "target": self.ws.target,
                "program": self.scope.program or self.ws.target,
                "platform": self.scope.platform,
                "authorized": self.scope.authorized,
                "in_scope": self.scope.in_scope,
                "out_of_scope": self.scope.out_of_scope,
                "forbidden_actions": self.scope.forbidden_actions,
                "rate_limits": {
                    "rps": self.scope.rps,
                    "concurrency": self.scope.concurrency,
                    "max_requests_per_minute": self.scope.max_requests_per_minute,
                },
                "task_complete": task_complete,
            },
            "goals": goals,
            "intents_total": len(intents),
            "intents_open_or_running": open_running,
            "intents_recent_done": recent_done,
            "facts_total": len(facts),
            "recent_facts": recent_facts,
            "findings_total": len(findings),
            "recent_findings": [_compact_finding(f.to_dict()) for f in findings[:10]],
            "assets_total": len(assets),
            "asset_counts": by_type,
            "coverage": {
                "covered_assets": covered_assets,
                "total_assets": len(assets),
                "pct": coverage_pct,
                "entries": len(graph.get("coverage", [])),
            },
            "hypotheses_open": [
                {"id": h.get("id"), "statement": h.get("statement")}
                for h in hypotheses
                if h.get("status") == "open"
            ],
            "hypotheses_closed": [
                {"id": h.get("id"), "statement": h.get("statement"), "status": h.get("status")}
                for h in hypotheses
                if h.get("status") != "open"
            ],
            "hints": graph.get("hints", [])[-10:],
            "constraints": graph.get("constraints", []),
            "credentials_total": len(graph.get("credentials", [])),
            "store_assets_total": len(self.store.load_assets()),
        }

    def op_task_brief(self, args: dict[str, Any]) -> dict[str, Any]:
        graph = self.graph.load()
        findings = sorted(self.store.load_findings(), key=lambda f: f.sort_key())
        return {
            "task": {
                "target": self.ws.target,
                "program": self.scope.program or self.ws.target,
                "authorized": self.scope.authorized,
            },
            "goals": [_compact_goal(g) for g in graph.get("goals", [])],
            "open_intents": [
                _compact_intent(i)
                for i in graph.get("intents", [])
                if i.get("state") in ("open", "running", "paused")
            ],
            "recent_facts": [_compact_fact(f) for f in graph.get("facts", [])[-5:]],
            "recent_findings": [_compact_finding(f.to_dict()) for f in findings[:5]],
            "hypotheses_open": [
                {"id": h.get("id"), "statement": h.get("statement")}
                for h in graph.get("hypotheses", [])
                if h.get("status") == "open"
            ],
            "hints": graph.get("hints", [])[-5:],
            "constraints": graph.get("constraints", []),
        }

    def op_list_facts(self, args: dict[str, Any]) -> dict[str, Any]:
        graph = self.graph.load()
        facts = list(graph.get("facts", []))
        query = _norm_text(args.get("q"))
        if query:
            facts = [f for f in facts if query in _norm_text(f.get("summary"))]
        total = len(facts)
        before = args.get("before")
        try:
            before_id = int(before) if before not in (None, "", 0, "0") else None
        except (TypeError, ValueError):
            before_id = None
        if before_id is not None:
            facts = [f for f in facts if int(f.get("id", 0)) < before_id]
        facts = list(reversed(facts))
        limit = _clamp_limit(args.get("limit"), default=20, maximum=100)
        page = facts[:limit]
        has_more = len(facts) > limit
        next_before = page[-1].get("id") if has_more and page else None
        return {
            "facts": [_compact_fact(f) for f in page],
            "total": total,
            "has_more": has_more,
            "next_before": next_before,
        }

    def op_node_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        node_id = args.get("id", args.get("node_id"))
        if node_id in (None, ""):
            raise ArtexToolError("id is required")
        graph = self.graph.load()
        kind, node = _find_node(graph, node_id)
        if node is None:
            raise ArtexToolError(f"node not found: {node_id}")
        out: dict[str, Any] = {"kind": kind, "node": node}
        if kind == "finding":
            finding_id = node.get("finding_id")
            if finding_id:
                finding = self.store.get_finding(str(finding_id))
                if finding:
                    out["finding"] = finding.to_dict()
        return out

    def op_list_assets(self, args: dict[str, Any]) -> dict[str, Any]:
        graph = self.graph.load()
        assets = list(graph.get("assets", []))
        query = _norm_text(args.get("q"))
        if query:
            def match(a: dict[str, Any]) -> bool:
                blob = " ".join(
                    str(a.get(k, "")) for k in ("type", "value", "host", "url", "notes")
                )
                return query in _norm_text(blob)
            assets = [a for a in assets if match(a)]
        asset_type = str(args.get("type") or "").strip().lower()
        if asset_type:
            assets = [a for a in assets if str(a.get("type", "")).lower() == asset_type]
        untested = bool(args.get("untested"))
        covered = {c.get("asset_id") for c in graph.get("coverage", [])}
        if untested:
            assets = [a for a in assets if a.get("id") not in covered]
        limit = _clamp_limit(args.get("limit"), default=100, maximum=500)
        return {
            "assets": [_compact_asset(a) for a in assets[:limit]],
            "total": len(assets),
        }

    def op_list_untested_assets(self, args: dict[str, Any]) -> dict[str, Any]:
        return self.op_list_assets({**args, "untested": True})

    def op_list_findings(self, args: dict[str, Any]) -> dict[str, Any]:
        graph = self.graph.load()
        node_by_finding = {
            str(node.get("finding_id")): node.get("id")
            for node in graph.get("findings", [])
            if node.get("finding_id")
        }
        findings = self.store.load_findings()
        severity = str(args.get("severity") or "").lower().strip()
        if severity:
            findings = [f for f in findings if f.severity == severity]
        status = str(args.get("status") or "").lower().strip()
        if status:
            findings = [f for f in findings if f.status == status]
        findings = sorted(findings, key=lambda f: f.sort_key())
        out = []
        for f in findings:
            item = _compact_finding(f.to_dict())
            item["node_id"] = node_by_finding.get(f.id)
            out.append(item)
        limit = _clamp_limit(args.get("limit"), default=200, maximum=500)
        return {"findings": out[:limit], "total": len(out)}

    def op_list_goals(self, args: dict[str, Any]) -> dict[str, Any]:
        graph = self.graph.load()
        return {"goals": [_compact_goal(g) for g in graph.get("goals", [])]}

    def op_list_intents(self, args: dict[str, Any]) -> dict[str, Any]:
        graph = self.graph.load()
        state = str(args.get("state") or "").strip().lower()
        intents = list(graph.get("intents", []))
        if state:
            intents = [i for i in intents if str(i.get("state", "")) == state]
        limit = _clamp_limit(args.get("limit"), default=50, maximum=200)
        return {
            "intents": [_compact_intent(i) for i in intents[-limit:]],
            "total": len(intents),
        }

    def op_get_intent_context(self, args: dict[str, Any]) -> dict[str, Any]:
        intent_id = args.get("intent_id", args.get("id"))
        if intent_id in (None, ""):
            raise ArtexToolError("intent_id is required")
        graph = self.graph.load()
        intent = None
        for item in graph.get("intents", []):
            if str(item.get("id")) == str(intent_id):
                intent = item
                break
        if intent is None:
            raise ArtexToolError(f"intent not found: {intent_id}")
        facts = [f for f in graph.get("facts", []) if str(f.get("intent_id")) == str(intent_id)]
        findings_nodes = [
            n for n in graph.get("findings", []) if str(n.get("intent_id")) == str(intent_id)
        ]
        parents = []
        for parent_id in intent.get("parent_ids", []) or []:
            kind, node = _find_node(graph, parent_id)
            if node is not None:
                parents.append({"id": parent_id, "kind": kind, "summary": node.get("summary")})
        return {
            "intent": intent,
            "parents": parents,
            "facts": facts,
            "findings": findings_nodes,
        }

    def op_list_constraints(self, args: dict[str, Any]) -> dict[str, Any]:
        return {"constraints": self.graph.load().get("constraints", [])}

    def op_list_hypotheses(self, args: dict[str, Any]) -> dict[str, Any]:
        graph = self.graph.load()
        return {
            "hypotheses": graph.get("hypotheses", []),
            "open": [h for h in graph.get("hypotheses", []) if h.get("status") == "open"],
            "closed": [h for h in graph.get("hypotheses", []) if h.get("status") != "open"],
        }

    def op_list_task_credentials(self, args: dict[str, Any]) -> dict[str, Any]:
        graph = self.graph.load()
        return {
            "credentials": [
                _compact_credential(c) for c in graph.get("credentials", [])
            ],
            "total": len(graph.get("credentials", [])),
        }

    def op_get_finding_retest_context(self, args: dict[str, Any]) -> dict[str, Any]:
        finding_id = str(args.get("finding_id") or "").strip()
        if not finding_id:
            raise ArtexToolError("finding_id is required")
        finding = self.store.get_finding(finding_id)
        if not finding:
            raise ArtexToolError(f"finding not found: {finding_id}")
        graph = self.graph.load()
        retests = [
            r
            for r in graph.get("retests", [])
            if str(r.get("finding_id")) == finding.id
        ]
        constraints = graph.get("constraints", [])
        return {
            "finding": finding.to_dict(),
            "constraints": constraints,
            "retests": retests,
            "task": {
                "target": self.ws.target,
                "scope": self.scope.to_dict(),
            },
        }

    # -- write tools -------------------------------------------------------
    def op_record_fact(self, args: dict[str, Any]) -> dict[str, Any]:
        self._require_authorized()
        summary = str(args.get("summary") or "").strip()
        if not summary:
            raise ArtexToolError("summary is required")
        source = str(args.get("source") or "inference").strip().lower()
        if source not in FACT_SOURCES:
            raise ArtexToolError(
                f"source must be one of {', '.join(FACT_SOURCES)}"
            )
        confidence = str(args.get("confidence") or "inferred").strip().lower()
        if confidence not in FACT_CONFIDENCE:
            raise ArtexToolError("confidence must be 'observed' or 'inferred'")
        outcome = str(args.get("outcome") or "positive").strip().lower()
        if outcome not in FACT_OUTCOMES:
            raise ArtexToolError(f"outcome must be one of {', '.join(FACT_OUTCOMES)}")
        detail = str(args.get("detail") or "")
        evidence = str(args.get("evidence") or "")
        intent_id = args.get("intent_id")
        observation_scope = args.get("observation_scope")
        if observation_scope is not None and not isinstance(observation_scope, dict):
            raise ArtexToolError("observation_scope must be an object")

        def apply(graph: dict[str, Any]) -> dict[str, Any]:
            if intent_id not in (None, "", 0, "0"):
                kind, node = _find_node(graph, intent_id)
                if node is None or kind != "intent":
                    raise ArtexToolError(f"intent not found: {intent_id}")
            for existing in graph["facts"]:
                if (
                    _norm_text(existing.get("summary")) == _norm_text(summary)
                    and str(existing.get("intent_id") or "") == str(intent_id or "")
                ):
                    return {"id": existing["id"], "fact": existing, "deduped": True}
            node_id = self.graph.new_id(graph)
            fact = {
                "id": node_id,
                "summary": _redact(summary),
                "detail": _redact(detail),
                "evidence": _redact(evidence),
                "confidence": confidence,
                "source": source,
                "origin": self.agent,
                "intent_id": int(intent_id) if str(intent_id or "").isdigit() else intent_id,
                "outcome": outcome,
                "observation_scope": _redact(observation_scope) if observation_scope else {},
                "created_at": utc_now(),
                "updated_at": utc_now(),
            }
            graph["facts"].append(fact)
            return {"id": node_id, "fact": fact, "deduped": False}

        return self.graph.mutate(apply)

    def op_insert_assets(self, args: dict[str, Any]) -> dict[str, Any]:
        self._require_authorized()
        raw = args.get("assets")
        if raw is None:
            raw = args.get("asset")
        if raw is None:
            raw = [{k: v for k, v in args.items() if k in ("type", "value", "host", "url", "props", "notes", "source")}]
        items = _as_list(raw)
        if not items:
            raise ArtexToolError("assets is required (a list of asset objects)")
        normalized: list[dict[str, Any]] = []
        for item in items:
            if isinstance(item, str):
                item = {"value": item}
            if not isinstance(item, dict):
                raise ArtexToolError("each asset must be an object")
            url = str(item.get("url") or "").strip()
            host = str(item.get("host") or "").strip()
            value = str(item.get("value") or url or host).strip()
            if not value:
                raise ArtexToolError("each asset needs a value, host, or url")
            asset_type = str(item.get("type") or "").strip() or (
                "endpoint" if url else "asset"
            )
            props = item.get("props") if isinstance(item.get("props"), dict) else {}
            normalized.append(
                {
                    "type": asset_type,
                    "value": _redact(value),
                    "host": _redact(host or url_host(url)),
                    "url": _redact(url),
                    "props": _redact(props),
                    "notes": _redact(str(item.get("notes") or "")),
                    "source": str(item.get("source") or self.agent),
                }
            )

        def apply(graph: dict[str, Any]) -> dict[str, Any]:
            existing = {
                (str(a.get("type", "")), str(a.get("value", ""))): a
                for a in graph["assets"]
            }
            ids: list[int] = []
            inserted = 0
            skipped = 0
            for item in normalized:
                key = (str(item["type"]), str(item["value"]))
                if key in existing:
                    ids.append(int(existing[key]["id"]))
                    skipped += 1
                    continue
                node_id = self.graph.new_id(graph)
                asset = {
                    "id": node_id,
                    **item,
                    "created_at": utc_now(),
                    "updated_at": utc_now(),
                }
                graph["assets"].append(asset)
                existing[key] = asset
                ids.append(node_id)
                inserted += 1
            return {
                "ids": ids,
                "inserted": inserted,
                "existing": skipped,
                "assets": [_compact_asset(existing[(i["type"], i["value"])]) for i in normalized],
            }

        return self.graph.mutate(apply)

    def op_report_finding(self, args: dict[str, Any]) -> dict[str, Any]:
        self._require_authorized()
        summary = str(args.get("summary") or args.get("title") or "").strip()
        if not summary:
            raise ArtexToolError("summary (or title) is required")
        category = str(args.get("vulnclass") or args.get("category") or "web").strip().lower()
        severity = str(args.get("severity") or "").strip().lower()
        if severity not in SEVERITIES:
            raise ArtexToolError(f"severity must be one of {', '.join(SEVERITIES)}")
        raw_evidence = args.get("evidence")
        if raw_evidence in (None, "", [], {}):
            raise ArtexToolError(
                "evidence is required: a reproducible request/response, command output, or stored artifact"
            )
        endpoint = str(args.get("endpoint") or "").strip()
        asset = str(args.get("asset") or "").strip()
        if not endpoint and not asset:
            raise ArtexToolError("endpoint or asset is required")
        self._require_scope(endpoint or asset)
        if not asset:
            asset = url_host(endpoint)

        evidence_items = self._build_evidence(raw_evidence)
        reproduction = _as_list(args.get("reproduction"))
        reproduction = [str(r) for r in reproduction if str(r).strip()]
        references = [str(r) for r in _as_list(args.get("references")) if str(r).strip()]
        tags = [str(t) for t in _as_list(args.get("tags")) if str(t).strip()]
        confidence = _clamp_confidence(args.get("confidence"), default=0.6)

        extra = {
            "measured_impact": _redact(args.get("measured_impact") or ""),
            "proof_basis": _redact(args.get("proof_basis") or ""),
            "counterevidence": _redact(args.get("counterevidence") or ""),
            "confidence_rationale": _redact(args.get("confidence_rationale") or ""),
            "intent_id": args.get("intent_id"),
            "asset_ids": _as_list(args.get("asset_ids")),
        }

        extend_id = str(args.get("finding_id") or args.get("id") or "").strip()
        if extend_id:
            existing = self.store.get_finding(extend_id)
            if not existing:
                raise ArtexToolError(f"finding not found: {extend_id}")
            for ev in evidence_items:
                existing.add_evidence(ev)
            if args.get("description"):
                existing.description = str(args.get("description"))
            if args.get("impact"):
                existing.impact = str(args.get("impact"))
            if args.get("remediation"):
                existing.remediation = str(args.get("remediation"))
            for field_name in ("measured_impact", "proof_basis", "counterevidence", "confidence_rationale"):
                if args.get(field_name):
                    setattr(existing, field_name, _redact(str(args.get(field_name))))
            existing.confidence = max(existing.confidence, confidence)
            EvidenceService(self.ws).attach_to_finding(
                existing,
                agent=self.agent,
                task_id=str(args.get("task_id") or ""),
                require_finding=True,
            )
            existing.touch()
            self.store.replace_finding(existing)
            self._ensure_graph_finding_node(existing, extra, update=True)
            return {
                "finding_id": existing.id,
                "status": existing.status,
                "severity": existing.severity,
                "updated": True,
            }

        finding = Finding(
            title=summary,
            category=category,
            severity=severity,
            confidence=confidence,
            status="candidate",
            asset=asset,
            endpoint=endpoint,
            method=str(args.get("method") or ""),
            parameter=str(args.get("parameter") or ""),
            description=_redact(str(args.get("description") or args.get("summary") or "")),
            impact=_redact(str(args.get("impact") or "")),
            measured_impact=_redact(str(args.get("measured_impact") or "")),
            proof_basis=_redact(str(args.get("proof_basis") or "")),
            counterevidence=_redact(str(args.get("counterevidence") or "")),
            confidence_rationale=_redact(str(args.get("confidence_rationale") or "")),
            preconditions=_redact(str(args.get("preconditions") or "")),
            remediation=_redact(str(args.get("remediation") or "")),
            references=references,
            reproduction=[_redact(r) for r in reproduction],
            evidence=evidence_items,
            cvss_vector=str(args.get("cvss_vector") or ""),
            agent=self.agent,
            tags=tags,
        )
        finding.description = redact_secrets(finding.description)
        existing_findings = self.store.load_findings()
        warnings = []
        for other in existing_findings:
            if (
                other.id != finding.id
                and other.endpoint == finding.endpoint
                and other.parameter == finding.parameter
                and other.category == finding.category
            ):
                warnings.append(
                    f"similar finding {other.id} already exists for the same endpoint/parameter/category"
                )
        self.store.upsert_finding(finding)
        EvidenceService(self.ws).attach_to_finding(
            finding,
            agent=self.agent,
            task_id=str(args.get("task_id") or ""),
            require_finding=True,
        )
        self.store.replace_finding(finding)
        node_id = self._ensure_graph_finding_node(finding, extra, update=False)
        result = {
            "finding_id": finding.id,
            "node_id": node_id,
            "status": "candidate",
            "severity": finding.severity,
            "confidence": finding.confidence,
        }
        if warnings:
            result["duplicate_warnings"] = warnings
        return result

    def _build_evidence(self, raw: Any) -> list[Evidence]:
        items = _as_list(raw)
        out: list[Evidence] = []
        for item in items:
            if isinstance(item, str):
                out.append(
                    Evidence(
                        kind="note",
                        title="evidence",
                        notes=redact_secrets(item),
                    )
                )
            elif isinstance(item, dict):
                data = {
                    k: _redact(v)
                    for k, v in item.items()
                    if k
                    in {
                        "kind",
                        "title",
                        "request",
                        "response",
                        "notes",
                        "path",
                        "captured_at",
                        "task_id",
                        "source",
                        "provenance",
                        "classification",
                        "retention",
                    }
                }
                if not data.get("kind"):
                    data["kind"] = "http" if (data.get("request") or data.get("response")) else "note"
                ev = Evidence.from_dict(data)
                if not ev.title and not ev.request and not ev.response and not ev.notes and not ev.path:
                    ev.notes = redact_secrets(json.dumps(item, ensure_ascii=False))
                out.append(ev)
            else:
                out.append(Evidence(kind="note", title="evidence", notes=redact_secrets(str(item))))
        if not out:
            raise ArtexToolError("evidence could not be interpreted")
        return out

    def _ensure_graph_finding_node(
        self, finding: Finding, extra: dict[str, Any], update: bool
    ) -> int:
        def apply(graph: dict[str, Any]) -> int:
            for node in graph["findings"]:
                if str(node.get("finding_id")) == finding.id:
                    node["status"] = finding.status
                    node["summary"] = finding.title
                    node["severity"] = finding.severity
                    node["vulnclass"] = finding.category
                    node["endpoint"] = finding.endpoint
                    node["parameter"] = finding.parameter
                    node["confidence"] = finding.confidence
                    node["updated_at"] = utc_now()
                    if extra.get("intent_id") is not None:
                        node["intent_id"] = extra.get("intent_id")
                    for key in ("measured_impact", "proof_basis", "counterevidence", "confidence_rationale"):
                        if extra.get(key):
                            node[key] = extra[key]
                    return int(node["id"])
            node_id = self.graph.new_id(graph)
            node = {
                "id": node_id,
                "kind": "finding",
                "finding_id": finding.id,
                "summary": finding.title,
                "vulnclass": finding.category,
                "severity": finding.severity,
                "status": finding.status,
                "endpoint": finding.endpoint,
                "parameter": finding.parameter,
                "confidence": finding.confidence,
                "created_at": utc_now(),
                "updated_at": utc_now(),
                **{k: v for k, v in extra.items() if v not in ("", None, [])},
            }
            graph["findings"].append(node)
            return node_id

        return self.graph.mutate(apply)

    def op_set_goals(self, args: dict[str, Any]) -> dict[str, Any]:
        self._require_authorized()
        raw = _as_list(args.get("goals"))
        if not raw:
            raise ArtexToolError("goals is required (non-empty list)")
        specs: list[dict[str, str]] = []
        for item in raw:
            if isinstance(item, str):
                text, vulnclass = item.strip(), ""
            elif isinstance(item, dict):
                text = str(item.get("text") or item.get("summary") or "").strip()
                vulnclass = str(item.get("vulnclass") or "").strip()
            else:
                continue
            if not text:
                continue
            specs.append({"text": text, "vulnclass": vulnclass})
        if not specs:
            raise ArtexToolError("at least one non-empty goal is required")

        def apply(graph: dict[str, Any]) -> dict[str, Any]:
            existing = {_norm_text(g.get("text")): g for g in graph["goals"]}
            added = 0
            for spec in specs:
                key = _norm_text(spec["text"])
                if key in existing:
                    goal = existing[key]
                    if spec["vulnclass"]:
                        goal["vulnclass"] = spec["vulnclass"]
                    goal["updated_at"] = utc_now()
                    continue
                goal = {
                    "id": self.graph.new_id(graph),
                    "text": _redact(spec["text"]),
                    "vulnclass": spec["vulnclass"],
                    "status": "open",
                    "evidence_id": None,
                    "reason": "",
                    "origin": self.agent,
                    "created_at": utc_now(),
                    "updated_at": utc_now(),
                }
                graph["goals"].append(goal)
                existing[key] = goal
                added += 1
            return {
                "goals": [_compact_goal(g) for g in graph["goals"]],
                "added": added,
                "total": len(graph["goals"]),
            }

        return self.graph.mutate(apply)

    def op_prove_goal(self, args: dict[str, Any]) -> dict[str, Any]:
        self._require_authorized()
        goal_id = args.get("goal_id", args.get("id"))
        evidence_id = args.get("evidence_id")
        reason = str(args.get("reason") or "")
        if goal_id in (None, ""):
            raise ArtexToolError("goal_id is required")
        if evidence_id in (None, ""):
            raise ArtexToolError("evidence_id is required (a fact or finding node id)")

        def apply(graph: dict[str, Any]) -> dict[str, Any]:
            goal = self._find_goal(graph, goal_id)
            if goal is None:
                raise ArtexToolError(f"goal not found: {goal_id}")
            kind, node = _find_node(graph, evidence_id)
            if node is None:
                raise ArtexToolError(f"evidence node not found: {evidence_id}")
            if kind == "fact":
                if node.get("source") == "target_response":
                    raise ArtexToolError(
                        "a fact whose source is target_response cannot prove a goal"
                    )
                if node.get("confidence") != "observed":
                    raise ArtexToolError("goal evidence must be an observed fact")
                if node.get("source") not in ("tool_output", "operator_input"):
                    raise ArtexToolError(
                        "goal evidence fact must have source tool_output or operator_input"
                    )
            elif kind == "finding":
                finding_id = node.get("finding_id")
                finding = self.store.get_finding(str(finding_id)) if finding_id else None
                if not finding:
                    raise ArtexToolError("linked finding record is missing")
                if finding.status != "validated":
                    raise ArtexToolError(
                        "only a validated finding can prove a goal; run validator/vh validate first"
                    )
            else:
                raise ArtexToolError(
                    f"evidence node kind '{kind}' cannot prove a goal (need fact or finding)"
                )
            goal["status"] = "met"
            goal["evidence_id"] = int(evidence_id) if str(evidence_id).isdigit() else evidence_id
            goal["reason"] = _redact(reason)
            goal["updated_at"] = utc_now()
            all_met = bool(graph["goals"]) and all(
                g.get("status") == "met" for g in graph["goals"]
            )
            return {
                "goal": _compact_goal(goal),
                "all_goals_met": all_met,
                "task_complete": all_met
                and not any(
                    i.get("state") in ("open", "running") for i in graph.get("intents", [])
                ),
            }

        return self.graph.mutate(apply)

    def op_goal_met(self, args: dict[str, Any]) -> dict[str, Any]:
        self._require_authorized()
        reason = str(args.get("reason") or "declared complete")

        def apply(graph: dict[str, Any]) -> dict[str, Any]:
            marked = 0
            for goal in graph["goals"]:
                if goal.get("status") != "met":
                    goal["status"] = "met"
                    goal["reason"] = _redact(reason)
                    goal["updated_at"] = utc_now()
                    marked += 1
            return {
                "marked": marked,
                "goals": [_compact_goal(g) for g in graph["goals"]],
                "task_complete": bool(graph["goals"]) or not graph.get("intents"),
            }

        return self.graph.mutate(apply)

    def op_add_intent(self, args: dict[str, Any]) -> dict[str, Any]:
        self._require_authorized()
        raw = args.get("intents")
        if raw is None:
            raw = [args]
        items = _as_list(raw)
        specs: list[dict[str, Any]] = []
        for item in items:
            if isinstance(item, str):
                item = {"summary": item}
            if not isinstance(item, dict):
                continue
            summary = str(item.get("summary") or "").strip()
            if not summary:
                continue
            specs.append(
                {
                    "summary": summary,
                    "asset_ids": _as_list(item.get("asset_ids")),
                    "parent_ids": _as_list(item.get("parent_ids")),
                    "priority": item.get("priority"),
                }
            )
        if not specs:
            raise ArtexToolError("add_intent requires at least one intent with a summary")
        if len(specs) > 4:
            specs = specs[:4]

        def apply(graph: dict[str, Any]) -> dict[str, Any]:
            active = {
                _norm_text(i.get("summary")): i
                for i in graph["intents"]
                if i.get("state") in ("open", "running", "paused")
            }
            ids: list[int] = []
            skipped: list[str] = []
            out: list[dict[str, Any]] = []
            for spec in specs:
                key = _norm_text(spec["summary"])
                if key in active:
                    skipped.append(spec["summary"])
                    ids.append(int(active[key]["id"]))
                    continue
                node_id = self.graph.new_id(graph)
                intent = {
                    "id": node_id,
                    "summary": _redact(spec["summary"]),
                    "state": "open",
                    "asset_ids": spec["asset_ids"],
                    "parent_ids": spec["parent_ids"],
                    "priority": spec["priority"],
                    "origin": self.agent,
                    "created_at": utc_now(),
                    "updated_at": utc_now(),
                }
                graph["intents"].append(intent)
                active[key] = intent
                ids.append(node_id)
                out.append(_compact_intent(intent))
            return {
                "ids": ids,
                "intents": out,
                "skipped_duplicates": skipped,
                "added": len(out),
            }

        return self.graph.mutate(apply)

    def op_add_hint(self, args: dict[str, Any]) -> dict[str, Any]:
        self._require_authorized()
        text = str(args.get("text") or args.get("hint") or args.get("summary") or "").strip()
        if not text:
            raise ArtexToolError("text is required")

        def apply(graph: dict[str, Any]) -> dict[str, Any]:
            node_id = self.graph.new_id(graph)
            hint = {
                "id": node_id,
                "text": _redact(text),
                "origin": self.agent,
                "created_at": utc_now(),
            }
            graph["hints"].append(hint)
            return {"id": node_id, "hint": hint}

        return self.graph.mutate(apply)

    def op_set_constraints(self, args: dict[str, Any]) -> dict[str, Any]:
        self._require_authorized()
        raw = _as_list(args.get("constraints"))
        if not raw:
            raise ArtexToolError("constraints is required (non-empty list)")
        specs: list[dict[str, str]] = []
        for item in raw:
            if isinstance(item, str):
                ctype, text = "deny", item.strip()
            elif isinstance(item, dict):
                ctype = str(item.get("type") or "deny").strip().lower()
                text = str(item.get("text") or item.get("constraint") or "").strip()
            else:
                continue
            if ctype not in CONSTRAINT_TYPES:
                ctype = "deny"
            if text:
                specs.append({"type": ctype, "text": text})
        if not specs:
            raise ArtexToolError("at least one non-empty constraint is required")

        def apply(graph: dict[str, Any]) -> dict[str, Any]:
            existing = {
                (c.get("type"), _norm_text(c.get("text"))) for c in graph["constraints"]
            }
            added = 0
            for spec in specs:
                key = (spec["type"], _norm_text(spec["text"]))
                if key in existing:
                    continue
                graph["constraints"].append(
                    {
                        "id": self.graph.new_id(graph),
                        "type": spec["type"],
                        "text": _redact(spec["text"]),
                        "origin": self.agent,
                        "created_at": utc_now(),
                    }
                )
                existing.add(key)
                added += 1
            return {
                "constraints": graph["constraints"],
                "added": added,
                "total": len(graph["constraints"]),
            }

        return self.graph.mutate(apply)

    def op_record_coverage(self, args: dict[str, Any]) -> dict[str, Any]:
        self._require_authorized()
        asset_id = args.get("asset_id")
        artifact = args.get("discovery_artifact", args.get("artifact"))
        if not isinstance(artifact, dict) or not artifact:
            raise ArtexToolError(
                "discovery_artifact is required (object with wordlist_run, nested_paths, parameters_tested, method_matrix, static_docs_js_reviewed)"
            )
        notes = str(args.get("notes") or "")

        def apply(graph: dict[str, Any]) -> dict[str, Any]:
            if asset_id not in (None, "", 0, "0"):
                kind, node = _find_node(graph, asset_id)
                if node is None or kind != "asset":
                    raise ArtexToolError(f"asset not found: {asset_id}")
            node_id = self.graph.new_id(graph)
            entry = {
                "id": node_id,
                "asset_id": int(asset_id) if str(asset_id or "").isdigit() else asset_id,
                "artifact": _redact(artifact),
                "notes": _redact(notes),
                "origin": self.agent,
                "created_at": utc_now(),
            }
            graph["coverage"].append(entry)
            return {"id": node_id, "coverage": entry}

        return self.graph.mutate(apply)

    def op_upsert_hypothesis(self, args: dict[str, Any]) -> dict[str, Any]:
        self._require_authorized()
        statement = str(args.get("statement") or args.get("summary") or "").strip()
        status = str(args.get("status") or "open").strip().lower()
        if status not in HYPOTHESIS_STATES:
            raise ArtexToolError(f"status must be one of {', '.join(HYPOTHESIS_STATES)}")
        hypothesis_id = args.get("hypothesis_id", args.get("id"))
        evidence = _redact(str(args.get("evidence") or ""))
        if not statement and hypothesis_id in (None, ""):
            raise ArtexToolError("statement is required")

        def apply(graph: dict[str, Any]) -> dict[str, Any]:
            target = None
            if hypothesis_id not in (None, ""):
                for h in graph["hypotheses"]:
                    if str(h.get("id")) == str(hypothesis_id):
                        target = h
                        break
                if target is None:
                    raise ArtexToolError(f"hypothesis not found: {hypothesis_id}")
            elif statement:
                for h in graph["hypotheses"]:
                    if _norm_text(h.get("statement")) == _norm_text(statement):
                        target = h
                        break
            if target is None:
                target = {
                    "id": self.graph.new_id(graph),
                    "statement": _redact(statement),
                    "status": status,
                    "evidence": evidence,
                    "origin": self.agent,
                    "created_at": utc_now(),
                    "updated_at": utc_now(),
                }
                graph["hypotheses"].append(target)
                return {"id": target["id"], "hypothesis": target, "created": True}
            if statement:
                target["statement"] = _redact(statement)
            target["status"] = status
            if evidence:
                target["evidence"] = evidence
            target["updated_at"] = utc_now()
            return {"id": target["id"], "hypothesis": target, "created": False}

        return self.graph.mutate(apply)

    def op_save_task_credential(self, args: dict[str, Any]) -> dict[str, Any]:
        self._require_authorized()
        name = str(args.get("name") or args.get("label") or "").strip()
        username = str(args.get("username") or args.get("user") or "").strip()
        secret = str(args.get("secret") or args.get("password") or args.get("token") or "")
        if not name and not username:
            raise ArtexToolError("name or username is required")
        if not secret:
            raise ArtexToolError("secret/password/token is required")

        def apply(graph: dict[str, Any]) -> dict[str, Any]:
            node_id = self.graph.new_id(graph)
            cred = {
                "id": node_id,
                "name": name,
                "kind": str(args.get("kind") or "password"),
                "username": _redact(username),
                "secret": secret,  # stored locally for authorized test use; never returned by list
                "target": _redact(str(args.get("target") or "")),
                "notes": _redact(str(args.get("notes") or "")),
                "origin": self.agent,
                "created_at": utc_now(),
            }
            graph["credentials"].append(cred)
            return {"id": node_id, "credential": _compact_credential(cred)}

        return self.graph.mutate(apply)

    def op_record_finding_retest_result(self, args: dict[str, Any]) -> dict[str, Any]:
        self._require_authorized()
        finding_id = str(args.get("finding_id") or "").strip()
        verdict = str(args.get("verdict") or "").strip().lower()
        summary = str(args.get("summary") or "").strip()
        evidence = args.get("evidence")
        negative_control = args.get("negative_control")
        if not finding_id:
            raise ArtexToolError("finding_id is required")
        if verdict not in RETEST_VERDICTS:
            raise ArtexToolError(f"verdict must be one of {', '.join(RETEST_VERDICTS)}")
        if not summary:
            raise ArtexToolError("summary is required")
        if not evidence:
            raise ArtexToolError("evidence is required")
        if verdict in ("reproduced", "fixed") and not negative_control:
            raise ArtexToolError(
                "negative_control is required for reproduced/fixed verdicts"
            )
        finding = self.store.get_finding(finding_id)
        if not finding:
            raise ArtexToolError(f"finding not found: {finding_id}")

        def apply(graph: dict[str, Any]) -> dict[str, Any]:
            node_id = self.graph.new_id(graph)
            entry = {
                "id": node_id,
                "finding_id": finding.id,
                "verdict": verdict,
                "summary": _redact(summary),
                "evidence": _redact(evidence),
                "negative_control": _redact(negative_control),
                "origin": self.agent,
                "created_at": utc_now(),
            }
            graph["retests"].append(entry)
            return {"id": node_id, "retest": entry, "finding_id": finding.id}

        return self.graph.mutate(apply)

    # -- independent validation -------------------------------------------
    def op_get_finding_validation_context(self, args: dict[str, Any]) -> dict[str, Any]:
        finding_id = str(args.get("finding_id") or "").strip()
        finding = self.store.get_finding(finding_id) if finding_id else None
        if not finding:
            raise ArtexToolError(f"finding not found: {finding_id or '(missing)'}")
        graph = self.graph.load()
        validations = [v for v in graph.get("validations", []) if str(v.get("finding_id")) == finding.id]
        all_findings = self.store.load_findings()
        dupes = [
            f.id
            for f in all_findings
            if f.id != finding.id
            and f.endpoint == finding.endpoint
            and (f.category or "").lower() == (finding.category or "").lower()
        ]
        scope_check = self.scope.check(finding.endpoint or finding.asset)
        return {
            "finding": finding.to_dict(),
            "scope": {"allowed": scope_check.allowed, "reason": scope_check.reason},
            "prior_validations": validations,
            "duplicate_candidates": dupes,
        }

    def op_record_validation(self, args: dict[str, Any]) -> dict[str, Any]:
        """Record the canonical validation decision for a finding.

        Only the ``validator`` role may call this. The decision is recomputed by
        the deterministic fail-closed engine from scope, program policy and the
        immutable evidence store; caller-supplied decisions/checks cannot promote
        a finding on assertion alone.
        """
        if self.agent != "validator":
            raise ArtexToolError("only the validator agent may record validation decisions")
        finding_id = str(args.get("finding_id") or "").strip()
        requested_decision = str(args.get("decision") or "").strip().lower()
        if not finding_id:
            raise ArtexToolError("finding_id is required")
        if requested_decision not in DECISIONS:
            raise ArtexToolError(f"decision must be one of {', '.join(DECISIONS)}")
        finding = self.store.get_finding(finding_id)
        if not finding:
            raise ArtexToolError(f"finding not found: {finding_id}")

        previous_decision = str((finding.validation or {}).get("decision") or "").lower()
        if previous_decision in ("out_of_scope", "ineligible") and requested_decision != previous_decision:
            raise ArtexToolError(
                f"prior '{previous_decision}' decision is final and cannot be upgraded to '{requested_decision}'"
            )

        program_dir = self.ws.program_dir
        policy = None
        if program_dir.exists():
            from .policy import analyze_program

            policy = analyze_program(program_dir)
        existing = self.store.load_findings()
        canonical = validate_finding(
            finding,
            self.scope,
            policy,
            existing,
            agent=self.agent,
            ws=self.ws,
        )
        if canonical.decision != requested_decision:
            raise ArtexToolError(
                "validation decision rejected: deterministic gate returned "
                f"'{canonical.decision}', not '{requested_decision}'. {canonical.reasoning}"
            )

        decision_data = canonical.to_dict()

        def apply(graph: dict[str, Any]) -> dict[str, Any]:
            node_id = self.graph.new_id(graph)
            entry = {
                "id": node_id,
                "finding_id": finding.id,
                "decision": canonical.decision,
                "reasoning": _redact(canonical.reasoning),
                "evidence_refs": [_redact(r) for r in canonical.evidence_refs],
                "checks": _redact(decision_data["checks"]),
                "confidence": canonical.confidence,
                "agent": self.agent,
                "created_at": canonical.created_at,
            }
            graph["validations"].append(entry)
            return {"id": node_id, "validation": entry, "finding_id": finding.id}

        result = self.graph.mutate(apply)
        decision_data["validation_id"] = result["id"]
        decision_data["reasoning"] = _redact(canonical.reasoning)
        decision_data["evidence_refs"] = [_redact(r) for r in canonical.evidence_refs]
        decision_data["checks"] = _redact(decision_data["checks"])
        finding.validation = decision_data
        finding.validation_history.append(dict(decision_data))
        finding.status = _status_for(canonical.decision)
        finding.confidence = canonical.confidence
        finding.touch()
        self.store.replace_finding(finding)
        return result

    def op_list_validations(self, args: dict[str, Any]) -> dict[str, Any]:
        graph = self.graph.load()
        vals = graph.get("validations", [])
        limit = _clamp_limit(args.get("limit"), 50, 200)
        return {"validations": vals[-limit:]}


def call_tool(
    name: str,
    args: dict[str, Any] | None = None,
    *,
    ws: Workspace,
    scope: Scope,
    store: Store | None = None,
    agent: str = "worker",
) -> dict[str, Any]:
    """Run one ARTEX-compatible tool call and return its JSON result."""
    return ArtexTools(ws, scope, store=store, agent=agent).call(name, args)


def render_human(name: str, result: dict[str, Any]) -> str:
    """Small human-readable rendering for the CLI."""
    if name in ("list_tools",):
        lines = [f"ARTEX tools ({len(result.get('tools', []))}):"]
        for spec in result.get("tools", []):
            lines.append(f"  [{spec.get('kind')}] {spec.get('name')}: {spec.get('summary')}")
        return "\n".join(lines)
    if name == "graph_overview":
        task = result.get("task", {})
        lines = [
            f"ARTEX overview — {task.get('program')} ({task.get('target')})",
            f"Authorized: {task.get('authorized')} | complete: {task.get('task_complete')}",
            f"Goals: {len(result.get('goals', []))} | Intents: {result.get('intents_total', 0)} | "
            f"Facts: {result.get('facts_total', 0)} | Findings: {result.get('findings_total', 0)} | "
            f"Assets: {result.get('assets_total', 0)}",
        ]
        for goal in result.get("goals", []):
            lines.append(f"  goal #{goal.get('id')} [{goal.get('status')}] {goal.get('text')}")
        for intent in result.get("intents_open_or_running", []):
            lines.append(f"  intent #{intent.get('id')} [{intent.get('state')}] {intent.get('summary')}")
        for fact in result.get("recent_facts", [])[:5]:
            lines.append(f"  fact #{fact.get('id')} ({fact.get('source')}/{fact.get('confidence')}) {fact.get('summary')}")
        return "\n".join(lines)
    if name == "list_findings" or name == "list_task_findings":
        findings = result.get("findings", [])
        lines = [f"{len(findings)} finding(s)."]
        for f in findings:
            lines.append(
                f"  [{f.get('severity')}] {f.get('id')} {f.get('summary')} ({f.get('status')}, "
                f"{float(f.get('confidence') or 0):.0%})"
            )
        return "\n".join(lines)
    if name == "report_finding" or name == "add_finding":
        extra = ""
        if result.get("duplicate_warnings"):
            extra = " Warnings: " + "; ".join(result["duplicate_warnings"])
        return (
            f"Recorded candidate finding {result.get('finding_id')} "
            f"(node #{result.get('node_id')}, {result.get('severity')}).{extra}"
        )
    if "id" in result:
        return f"{name}: id={result.get('id')}"
    return json.dumps(result, indent=2, ensure_ascii=False)
