"""Compatibility facade for the canonical validation engine.

Historically VulnHunter had a second 7-question gate in this module. That logic
has been consolidated into :mod:`vulnhunter.validation`; this module keeps the
public ``gate`` / ``apply`` / ``score_finding`` helpers as thin adapters so
callers do not diverge from the single fail-closed implementation.
"""

from __future__ import annotations

from typing import Any

from .models import Finding
from .policy import ProgramPolicy
from .scope import Scope
from .validation import (
    DECISIONS,
    INFO_ONLY,
    ValidationDecision,
    _status_for,
    validate_finding,
)


QUESTION_TEXT = [
    "Is the target in scope and is the program authorized?",
    "Is the program policy eligibility satisfied?",
    "Is there a reproducible request/response or evidence artifact?",
    "Is the evidence integrity verified by the evidence store?",
    "Is there a concrete security impact (not just suspicious behavior)?",
    "Is the measured impact documented with denominator/control?",
    "Is the proof basis executed evidence and not an unexecuted theory?",
]


def _to_gate_shape(finding: Finding, canonical: ValidationDecision) -> dict[str, Any]:
    category = " ".join((finding.category or "").lower().replace("-", " ").split())
    info_only = any(category == " ".join(c.lower().replace("-", " ").split()) for c in INFO_ONLY)
    decision = {
        "confirmed": "validated",
        "needs_more_evidence": "informational" if info_only else "needs_review",
        "false_positive": "rejected",
        "duplicate": "duplicate",
        "out_of_scope": "rejected",
        "ineligible": "rejected",
    }.get(canonical.decision, "needs_review")

    checks = []
    failed: list[int] = []
    for i, check in enumerate(canonical.checks, 1):
        question = QUESTION_TEXT[i - 1] if i <= len(QUESTION_TEXT) else check.step
        checks.append(
            {
                "id": i,
                "question": question,
                "step": check.step,
                "pass": check.passed,
                "reason": check.reason,
            }
        )
        if not check.passed:
            failed.append(i)

    notes = []
    if decision == "validated":
        notes.append("All canonical checks passed; independent review still recommended before submission.")
    else:
        for item in failed:
            step = checks[item - 1]["step"]
            notes.append(f"{step} -> did not pass")
        if decision == "rejected":
            notes.insert(0, "Rejected or out of scope; do not report.")
    return {
        "finding_id": finding.id,
        "title": finding.title,
        "decision": decision,
        "canonical_decision": canonical.decision,
        "passed": canonical.decision == "confirmed",
        "failed_questions": failed,
        "checks": checks,
        "confidence": canonical.confidence,
        "reasoning": canonical.reasoning,
        "evidence_refs": canonical.evidence_refs,
        "notes": notes,
    }


def gate(
    finding: Finding,
    scope: Scope | None = None,
    policy: ProgramPolicy | None = None,
    existing: list[Finding] | None = None,
    *,
    ws: Any = None,
    evidence_service: Any = None,
) -> dict[str, Any]:
    canonical = validate_finding(
        finding,
        scope,
        policy,
        existing,
        ws=ws,
        evidence_service=evidence_service,
    )
    return _to_gate_shape(finding, canonical)


def apply(
    finding: Finding,
    scope: Scope | None = None,
    policy: ProgramPolicy | None = None,
    existing: list[Finding] | None = None,
    *,
    ws: Any = None,
    evidence_service: Any = None,
) -> Finding:
    canonical = validate_finding(
        finding,
        scope,
        policy,
        existing,
        ws=ws,
        evidence_service=evidence_service,
    )
    finding.validation = canonical.to_dict()
    category = " ".join((finding.category or "").lower().replace("-", " ").split())
    info_only = any(category == " ".join(c.lower().replace("-", " ").split()) for c in INFO_ONLY)
    if canonical.decision == "needs_more_evidence" and info_only:
        finding.status = "informational"
    else:
        finding.status = _status_for(canonical.decision)
    finding.confidence = canonical.confidence
    finding.touch()
    return finding


def score_finding(
    finding: Finding,
    scope: Scope | None = None,
    policy: ProgramPolicy | None = None,
    existing: list[Finding] | None = None,
    *,
    ws: Any = None,
    evidence_service: Any = None,
) -> dict[str, Any]:
    return gate(finding, scope, policy, existing, ws=ws, evidence_service=evidence_service)
