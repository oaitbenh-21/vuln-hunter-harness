"""Canonical, fail-closed, independent vulnerability validation.

This is the single validation engine used by ``vh validate`` and the
``artex_record_validation`` transition. It never performs a network request: it
only inspects the finding, already-captured evidence, scope and program policy.

The gate fails closed: missing scope, policy, authorisation, evidence, evidence
integrity, measured impact, reproducibility or executable proof basis cannot
produce ``confirmed``. A ``static-analysis-unexecuted`` finding is never
confirmed.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from .models import Finding
from .policy import ProgramPolicy, class_eligibility
from .scope import Scope
from .utils import utc_now


DECISIONS = (
    "confirmed",
    "needs_more_evidence",
    "false_positive",
    "duplicate",
    "out_of_scope",
    "ineligible",
)

EXECUTED_PROOF_BASES = ("executed-live", "executed-lab")
ALL_PROOF_BASES = EXECUTED_PROOF_BASES + ("static-analysis-unexecuted",)

# Categories that are observations, not vulnerabilities, absent a real boundary
# crossing. Used to flag a benign (false-positive) explanation.
INFO_ONLY = {"misconfiguration", "information-disclosure", "info-disclosure", "tls", "cors"}

# Categories whose nature is a security boundary crossing.
BOUNDARY = {
    "sqli", "sql-injection", "nosql-injection", "idor", "bola", "broken-access-control",
    "ssrf", "xxe", "ssti", "command-injection", "rce", "file-upload", "deserialization",
    "path-traversal", "lfi", "xss", "jwt", "auth-bypass", "prototype-pollution",
    "open-redirect", "csrf", "business-logic", "race-condition", "data-exposure", "pii",
}


@dataclass
class ValidationCheck:
    step: str
    passed: bool
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ValidationDecision:
    finding_id: str
    decision: str
    checks: list[ValidationCheck]
    evidence_refs: list[str]
    reasoning: str
    confidence: float
    agent: str = "validator"
    created_at: str = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "finding_id": self.finding_id,
            "decision": self.decision,
            "checks": [c.to_dict() for c in self.checks],
            "evidence_refs": self.evidence_refs,
            "reasoning": self.reasoning,
            "confidence": self.confidence,
            "agent": self.agent,
            "created_at": self.created_at,
        }


def _norm(value: str | None) -> str:
    return " ".join((value or "").strip().lower().replace("-", " ").split())


def _find_duplicate(finding: Finding, existing: list[Finding]) -> str | None:
    """Duplicate = same root cause (category), endpoint and parameter."""
    endpoint = _norm(finding.endpoint or finding.asset)
    category = _norm(finding.category)
    parameter = _norm(finding.parameter)
    for other in existing:
        if other.id == finding.id:
            continue
        if other.status == "rejected":
            continue
        if (
            _norm(other.endpoint or other.asset) == endpoint
            and _norm(other.category) == category
            and _norm(other.parameter) == parameter
        ):
            return other.id
    return None


def _evidence_problems(finding: Finding, service: Any) -> list[dict[str, str]]:
    if service is None:
        return [{"problem": "evidence store unavailable — cannot verify captured evidence integrity", "code": "evidence_store_missing"}]
    try:
        problems = service.verify_finding(finding)
    except Exception as exc:  # noqa: BLE001 - verification must fail closed
        return [{"problem": f"evidence verification failed: {exc}", "code": "evidence_verification_error"}]
    return list(problems or [])


def validate_finding(
    finding: Finding,
    scope: Scope | None = None,
    policy: ProgramPolicy | None = None,
    existing: list[Finding] | None = None,
    agent: str = "validator",
    *,
    ws: Any = None,
    evidence_service: Any = None,
) -> ValidationDecision:
    """Run the independent validation checklist and return one decision."""
    existing = existing or []
    if evidence_service is None and ws is not None:
        from .evidence import EvidenceService

        evidence_service = EvidenceService(ws)

    target = finding.endpoint or finding.asset
    evidence_refs = [e.path or e.title for e in finding.evidence if (e.path or e.title)]
    checks: list[ValidationCheck] = []

    # 1. Authorisation and scope.
    if scope is None:
        in_scope, scope_reason = False, "no scope supplied — cannot verify authorization or scope"
    elif not scope.authorized:
        in_scope, scope_reason = False, "program is not authorized"
    elif not target:
        in_scope, scope_reason = False, "finding has no endpoint or asset"
    else:
        try:
            decision = scope.check(target)
            in_scope, scope_reason = decision.allowed, decision.reason
        except Exception as exc:  # noqa: BLE001 - malformed scope target fails closed
            in_scope, scope_reason = False, f"scope check failed: {exc}"
    checks.append(ValidationCheck("affected asset is authorized and in scope", in_scope, scope_reason))

    # 2. Policy eligibility (default deny; approval-gated classes are not approved by default).
    if policy is None:
        eligible, eligibility_reason = False, "no program policy supplied — default deny"
    else:
        is_eligible, needs_approval, refs = class_eligibility(policy, finding.category)
        if not is_eligible:
            eligible = False
            eligibility_reason = "ineligible — " + (", ".join(refs) or "prohibited or unauthorized")
        elif needs_approval:
            eligible = False
            eligibility_reason = "requires explicit operator approval; silence is not permission"
        else:
            eligible = True
            eligibility_reason = "explicitly eligible — " + (", ".join(refs) or "policy")
    checks.append(ValidationCheck("vulnerability class is eligible", eligible, eligibility_reason))

    # 3. Original evidence present.
    has_evidence = bool(finding.evidence)
    checks.append(
        ValidationCheck(
            "original evidence present",
            has_evidence,
            "evidence artifacts: " + (", ".join(evidence_refs) if evidence_refs else "none"),
        )
    )

    # 4. Evidence integrity / ownership in the immutable evidence store.
    ev_problems = _evidence_problems(finding, evidence_service) if has_evidence else []
    integrity_ok = has_evidence and not ev_problems
    integrity_reason = (
        "all evidence records and blobs verified"
        if integrity_ok
        else ("; ".join(
            f"{p.get('code', 'error')}: {p.get('problem', 'verification failed')}" for p in ev_problems
        ) if ev_problems else "no evidence to verify")
    )
    checks.append(ValidationCheck("evidence integrity verified", integrity_ok, integrity_reason))

    # 5. Expected vs actual behavior described.
    description = (finding.description or "").strip()
    impact = (finding.impact or "").strip()
    measured = (finding.measured_impact or "").strip()
    observed = (finding.observed_impact or "").strip()
    expected_actual = len(description) >= 10 and bool(observed or measured or impact)
    checks.append(
        ValidationCheck(
            "expected vs actual behavior described",
            expected_actual,
            "description and observed/impact behavior present" if expected_actual else "missing description or behavior",
        )
    )

    # 6. Concrete security impact.
    has_impact = len(impact) >= 20
    checks.append(
        ValidationCheck(
            "concrete security impact",
            has_impact,
            "impact stated" if has_impact else "impact missing or too generic",
        )
    )

    # 7. Quantified/measured impact (required for validated findings).
    has_measured = len(measured) >= 8
    checks.append(
        ValidationCheck(
            "measured impact recorded with denominator",
            has_measured,
            measured if has_measured else "measured_impact missing or too generic",
        )
    )

    # 8. Reproducibility.
    request_response = any(
        bool((e.request or "").strip()) and bool((e.response or "").strip() or (e.path or "").strip())
        for e in finding.evidence
    )
    reproduction_steps = [str(r).strip() for r in finding.reproduction if str(r).strip()]
    reproducible = has_evidence and integrity_ok and (request_response or bool(reproduction_steps))
    checks.append(
        ValidationCheck(
            "reproducible from captured evidence",
            reproducible,
            "request/response captured with reproduction path"
            if reproducible
            else "captured request/response or reproduction steps required",
        )
    )

    # 9. Proof basis: static analysis is never executable proof.
    proof_basis = (finding.proof_basis or "").strip().lower()
    proof_ok = proof_basis in EXECUTED_PROOF_BASES
    if proof_ok:
        proof_reason = f"executed proof: {proof_basis}"
    elif proof_basis == "static-analysis-unexecuted":
        proof_reason = "static analysis is unexecuted and cannot confirm a finding"
    elif not proof_basis:
        proof_reason = "proof_basis is missing; requirement: executed-live or executed-lab"
    else:
        proof_reason = f"unsupported proof_basis: {proof_basis}"
    checks.append(ValidationCheck("proof basis is executed evidence", proof_ok, proof_reason))

    # 10. No legitimate (benign) explanation.
    category = _norm(finding.category)
    tags = {_norm(t) for t in finding.tags}
    boundary = category in {_norm(x) for x in BOUNDARY} or bool(tags & {_norm(x) for x in BOUNDARY})
    info_only = category in {_norm(x) for x in INFO_ONLY} or bool(tags & {_norm(x) for x in INFO_ONLY})
    benign_explanation = info_only and not boundary and not has_impact and not has_measured
    checks.append(
        ValidationCheck(
            "no legitimate (benign) explanation",
            not benign_explanation,
            "benign observation (info-only category, no boundary crossing)"
            if benign_explanation
            else "category/evidence implies a security boundary",
        )
    )

    # 11. Not a duplicate.
    dup_id = _find_duplicate(finding, existing)
    checks.append(
        ValidationCheck(
            "not a duplicate",
            dup_id is None,
            f"duplicate of {dup_id}" if dup_id else "no duplicate found",
        )
    )

    confirmed_ready = all(
        (
            in_scope,
            eligible,
            has_evidence,
            integrity_ok,
            expected_actual,
            has_impact,
            has_measured,
            reproducible,
            proof_ok,
            not benign_explanation,
            dup_id is None,
        )
    )
    if not in_scope:
        decision = "out_of_scope"
    elif not eligible:
        decision = "ineligible"
    elif dup_id is not None:
        decision = "duplicate"
    elif benign_explanation:
        decision = "false_positive"
    elif not confirmed_ready:
        decision = "needs_more_evidence"
    else:
        decision = "confirmed"

    confidence = _confidence(decision, finding.confidence)
    reasoning = "; ".join(
        f"{c.step}: {'PASS' if c.passed else 'FAIL'} ({c.reason})" for c in checks
    )
    return ValidationDecision(
        finding_id=finding.id,
        decision=decision,
        checks=checks,
        evidence_refs=evidence_refs,
        reasoning=reasoning,
        confidence=confidence,
        agent=agent,
    )


def _confidence(decision: str, base: float) -> float:
    try:
        base = float(base)
    except (TypeError, ValueError):
        base = 0.0
    if decision == "confirmed":
        return round(max(base, 0.85), 2)
    if decision == "needs_more_evidence":
        return round(min(max(base, 0.3), 0.8), 2)
    return round(min(max(base, 0.0), 0.1), 2)


def apply(
    finding: Finding,
    scope: Scope | None = None,
    policy: ProgramPolicy | None = None,
    existing: list[Finding] | None = None,
    *,
    ws: Any = None,
    evidence_service: Any = None,
) -> Finding:
    """Validate a finding in place, persisting the decision in ``validation``."""
    result = validate_finding(
        finding,
        scope,
        policy,
        existing,
        ws=ws,
        evidence_service=evidence_service,
    )
    finding.validation = result.to_dict()
    finding.status = _status_for(result.decision)
    finding.confidence = result.confidence
    finding.touch()
    return finding


def _status_for(decision: str) -> str:
    return {
        "confirmed": "validated",
        "needs_more_evidence": "needs_review",
        "false_positive": "rejected",
        "duplicate": "duplicate",
        "out_of_scope": "rejected",
        "ineligible": "rejected",
    }.get(decision, "needs_review")
