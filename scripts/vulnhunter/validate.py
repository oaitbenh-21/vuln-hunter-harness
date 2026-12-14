"""The 7-question validation gate.

The gate deliberately errs toward "needs_review": it never upgrades a finding to
"validated" without reproducible evidence and a defensible, concrete impact.
"""

from __future__ import annotations

from typing import Any

from .models import Finding
from .scope import Scope


BOUNDARY_CROSSING_CATEGORIES = {
    "idor", "bola", "broken-access-control", "auth-bypass", "authentication",
    "ssrf", "sqli", "sql-injection", "rce", "command-injection", "xxe", "ssti",
    "file-upload", "deserialization", "race-condition", "business-logic",
    "graphql", "api", "exposure", "pii", "data-exposure", "jwt", "oauth",
}

INFO_ONLY_CATEGORIES = {"misconfiguration", "cors", "tls", "information-disclosure"}

HIGH_RISK_CATEGORIES = BOUNDARY_CROSSING_CATEGORIES - {"exposure", "api", "graphql"}


QUESTION_TEXT = [
    "Is the target in scope and is the program authorized?",
    "Is there a reproducible request/response or evidence artifact?",
    "Is there a concrete security impact (not just suspicious behavior)?",
    "Is it exploitable by the stated attacker with stated preconditions?",
    "Is it independent of unrealistic victim-only assumptions (or a valid chain)?",
    "Is it not a duplicate, known issue, or explicit won't-fix?",
    "Does the evidence demonstrate a real boundary crossing or unauthorized effect?",
]


def gate(finding: Finding, scope: Scope | None = None) -> dict[str, Any]:
    target = finding.endpoint or finding.asset
    in_scope = True
    scope_reason = "no scope supplied; cannot verify"
    if scope is not None:
        decision = scope.check(target)
        in_scope = decision.allowed
        scope_reason = decision.reason

    has_evidence = bool(finding.evidence) or bool(finding.reproduction)
    has_impact = len((finding.impact or "").strip()) >= 20
    has_preconditions = len((finding.preconditions or "").strip()) >= 10
    category = (finding.category or "").lower()
    tags = {t.lower() for t in finding.tags}
    is_info_only = category in INFO_ONLY_CATEGORIES and category != "cors"
    boundary = category in BOUNDARY_CROSSING_CATEGORIES and not is_info_only
    has_boundary_evidence = boundary and has_evidence
    victim_only = "requires-victim" in tags or "victim-action" in tags
    chained = "chain" in tags or "chained" in tags
    not_duplicate = finding.status not in ("duplicate",)
    exploitable = (has_preconditions or category in HIGH_RISK_CATEGORIES or finding.confidence >= 0.6) and has_evidence

    checks = [
        (1, in_scope, scope_reason),
        (2, has_evidence, "evidence or reproduction steps present" if has_evidence else "no reproducible evidence"),
        (
            3,
            has_impact and (boundary or not is_info_only),
            "concrete impact stated" if has_impact else "impact is missing or too generic",
        ),
        (4, exploitable, "attack path and preconditions described" if exploitable else "exploitability not demonstrated"),
        (
            5,
            (not victim_only) or chained,
            "no unrealistic victim-only assumption" if (not victim_only or chained) else "relies on victim-only action without a chain",
        ),
        (6, not_duplicate, "no duplicate/known-issue marker" if not_duplicate else "marked duplicate"),
        (
            7,
            has_boundary_evidence,
            "evidence shows a boundary crossing" if has_boundary_evidence else "no demonstrated boundary crossing",
        ),
    ]

    results = [
        {"id": qid, "question": QUESTION_TEXT[qid - 1], "pass": passed, "reason": reason}
        for qid, passed, reason in checks
    ]
    failed = [r["id"] for r in results if not r["pass"]]

    if not in_scope:
        decision = "rejected"
    elif not failed:
        decision = "validated"
    elif is_info_only:
        decision = "informational"
    else:
        decision = "needs_review"

    confidence = finding.confidence
    if decision == "validated":
        confidence = max(confidence, 0.85)
    elif decision == "needs_review":
        confidence = min(max(confidence, 0.3), 0.8)
    elif decision == "rejected":
        confidence = min(confidence, 0.1)

    out = {
        "finding_id": finding.id,
        "title": finding.title,
        "decision": decision,
        "passed": not failed,
        "failed_questions": failed,
        "checks": results,
        "confidence": round(confidence, 2),
        "notes": _notes(decision, failed),
    }
    return out


def apply(finding: Finding, scope: Scope | None = None) -> Finding:
    result = gate(finding, scope)
    finding.validation = result
    mapping = {
        "validated": "validated",
        "needs_review": "needs_review",
        "informational": "informational",
        "rejected": "rejected",
    }
    finding.status = mapping.get(result["decision"], "needs_review")
    finding.confidence = result["confidence"]
    finding.touch()
    return finding


def _notes(decision: str, failed: list[int]) -> list[str]:
    if decision == "validated":
        return ["All seven questions passed. Independent review still recommended before submission."]
    notes = []
    for qid in failed:
        notes.append(f"Q{qid}: {QUESTION_TEXT[qid - 1]} -> did not pass")
    if decision == "rejected":
        notes.insert(0, "Out of scope or unauthorized; do not test or report.")
    return notes


def score_finding(finding: Finding, scope: Scope | None = None) -> dict[str, Any]:
    return gate(finding, scope)
