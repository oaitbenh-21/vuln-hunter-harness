"""Independent vulnerability validation.

Challenges findings produced by discovery agents. Produces one of six decisions and
records the step-by-step reasoning plus evidence references. It never performs a
network request — it only inspects already-captured evidence against scope and
program policy, so it is fully independent of the discovery agent's conclusions.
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

# Categories that are observations, not vulnerabilities, absent a real boundary
# crossing. Used to flag a benign (false-positive) explanation.
INFO_ONLY = {"misconfiguration", "information-disclosure", "info-disclosure", "tls", "cors"}

# Categories whose nature is a security boundary crossing.
BOUNDARY = {
    "sqli", "sql-injection", "nosql-injection", "idor", "bola", "broken-access-control",
    "ssrf", "xxe", "ssti", "command-injection", "rce", "file-upload", "deserialization",
    "path-traversal", "lfi", "xss", "jwt", "auth-bypass", "prototype-pollution",
    "open-redirect", "csrf", "business-logic", "race-condition",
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


def _find_duplicate(finding: Finding, existing: list[Finding]) -> str | None:
    key = (finding.endpoint or finding.asset, (finding.category or "").lower())
    for other in existing:
        if other.id == finding.id:
            continue
        other_key = (other.endpoint or other.asset, (other.category or "").lower())
        if key == other_key:
            return other.id
        # same category + same parameter on a related endpoint is also a dup
        if (finding.category or "").lower() == (other.category or "").lower() and (
            finding.endpoint and other.endpoint and finding.endpoint in other.endpoint
        ):
            return other.id
    return None


def validate_finding(
    finding: Finding,
    scope: Scope | None = None,
    policy: ProgramPolicy | None = None,
    existing: list[Finding] | None = None,
    agent: str = "validator",
) -> ValidationDecision:
    """Run the 10-step independent validation and return a decision."""
    existing = existing or []
    target = finding.endpoint or finding.asset
    checks: list[ValidationCheck] = []
    evidence_refs = [e.path or e.title for e in finding.evidence if (e.path or e.title)]

    # 1. Affected asset in scope
    in_scope = True
    scope_reason = "no scope supplied — cannot verify"
    if scope is not None:
        d = scope.check(target)
        in_scope = d.allowed
        scope_reason = d.reason
    checks.append(ValidationCheck("affected asset is in scope", in_scope, scope_reason))

    # 2. Vulnerability eligible
    eligible = True
    elig_reason = "no policy supplied — assume eligible"
    if policy is not None:
        eligible, _needs_approval, refs = class_eligibility(policy, finding.category)
        elig_reason = "eligible" if eligible else ("ineligible — " + (", ".join(refs) or "prohibited"))
    checks.append(ValidationCheck("vulnerability class is eligible", eligible, elig_reason))

    # 3. Original evidence present
    has_evidence = bool(finding.evidence) or bool(finding.reproduction)
    checks.append(
        ValidationCheck(
            "original evidence present",
            has_evidence,
            "evidence artifacts: " + (", ".join(evidence_refs) if evidence_refs else "none"),
        )
    )

    # 4. No legitimate (benign) explanation
    cat = (finding.category or "").lower()
    is_info_only = cat in INFO_ONLY
    has_boundary = cat in BOUNDARY or any(t.lower() in BOUNDARY for t in finding.tags)
    benign_explanation = is_info_only and not has_boundary
    checks.append(
        ValidationCheck(
            "no legitimate (benign) explanation",
            not benign_explanation,
            "benign observation (info-only category, no boundary crossing)" if benign_explanation else "category implies a security boundary",
        )
    )

    # 5. Expected vs actual behavior described
    has_expected = len((finding.description or "").strip()) >= 10
    has_actual = len((finding.impact or "").strip()) >= 10
    expected_actual = has_expected and has_actual
    checks.append(
        ValidationCheck(
            "expected vs actual behavior described",
            expected_actual,
            "description and impact both present" if expected_actual else "missing description or impact",
        )
    )

    # 6. Concrete security impact
    has_impact = len((finding.impact or "").strip()) >= 20
    checks.append(
        ValidationCheck(
            "concrete security impact",
            has_impact,
            "impact stated" if has_impact else "impact missing or too generic",
        )
    )

    # 7. Reproducible
    reproducible = has_evidence and (bool(finding.reproduction) or any(e.request for e in finding.evidence))
    checks.append(
        ValidationCheck(
            "reproducible",
            reproducible,
            "request/response captured" if reproducible else "no reproducible request",
        )
    )

    # 8. Not a false positive
    false_positive = benign_explanation and not has_impact
    checks.append(
        ValidationCheck(
            "not a false positive",
            not false_positive,
            "benign signal with no demonstrated impact" if false_positive else "no false-positive signal",
        )
    )

    # 9. Not a duplicate
    dup_id = _find_duplicate(finding, existing)
    checks.append(
        ValidationCheck(
            "not a duplicate",
            dup_id is None,
            f"duplicate of {dup_id}" if dup_id else "no duplicate found",
        )
    )

    # 10. Decision
    if not in_scope:
        decision = "out_of_scope"
    elif not eligible:
        decision = "ineligible"
    elif dup_id is not None:
        decision = "duplicate"
    elif false_positive or benign_explanation:
        decision = "false_positive"
    elif not reproducible or not has_impact or not has_evidence:
        decision = "needs_more_evidence"
    else:
        decision = "confirmed"

    confidence = _confidence(decision, finding.confidence)
    reasoning = "; ".join(f"{c.step}: {'PASS' if c.passed else 'FAIL'} ({c.reason})" for c in checks)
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
    if decision == "confirmed":
        return round(max(base, 0.85), 2)
    if decision == "needs_more_evidence":
        return round(min(max(base, 0.3), 0.8), 2)
    return round(min(base, 0.1), 2)


def apply(finding: Finding, scope: Scope | None = None, policy: ProgramPolicy | None = None, existing: list[Finding] | None = None) -> Finding:
    """Validate a finding in place, persisting the decision into its validation field."""
    result = validate_finding(finding, scope, policy, existing)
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
