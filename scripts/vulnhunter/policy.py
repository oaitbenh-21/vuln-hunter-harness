"""Program Rules Analyzer.

Turns bug bounty program documentation (scope.md, scope.json, program.md,
rules.md, out_of_scope.md, challenges.md) into a structured, confidence-scored
``program-policy.json`` that the rest of the harness can gate on.

Deterministic and stdlib-only. It never infers permission from silence: a category
with no explicit instruction is reported as ``unknown`` and flagged for human
review. Ambiguous or contradictory instructions are flagged rather than resolved
in the LLM's favour.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

from .scope import Scope
from .utils import read_text, utc_now


# -- classifications ---------------------------------------------------------
PERMISSION = "explicit_permission"
PROHIBITION = "explicit_prohibition"
CONDITIONAL = "conditional_permission"
UNKNOWN = "unknown"

CLASSIFICATIONS = (PERMISSION, PROHIBITION, CONDITIONAL, UNKNOWN)

# -- categories --------------------------------------------------------------
# The categories the analyzer must address. scope/exclusions/rate_limits are
# populated from the structured Scope; the rest are extracted from markdown.
CATEGORIES = (
    "scope",
    "exclusions",
    "eligible_vulnerabilities",
    "prohibited_vulnerabilities",
    "rate_limits",
    "required_headers",
    "authentication",
    "third_party",
    "automation",
    "data_handling",
    "safe_harbor",
    "reporting",
)

# Heading keywords → category. Order matters: longer/more specific first.
CATEGORY_HEADINGS: dict[str, tuple[str, ...]] = {
    "eligible_vulnerabilities": ("eligible vulnerabilit", "in scope vulnerabilit", "allowed vulnerabilit", "in scope class"),
    "prohibited_vulnerabilities": ("ineligible", "prohibited vulnerabilit", "excluded vulnerabilit", "out of scope vulnerabilit", "not eligible", "out of scope class"),
    "required_headers": ("required header", "custom header", "http header", "header"),
    "rate_limits": ("rate limit", "throttle", "requests per", "requests/second"),
    "authentication": ("authentication", "authorization requirement", "account requirement", "account", "credential", "login"),
    "third_party": ("third party", "3rd party", "external service", "dependencies", "hosted service"),
    "automation": ("automation", "automated", "scanning", "scanner", "fuzzing"),
    "data_handling": ("data handling", "data access", "data deletion", "personal data", "pii", "sensitive data", "exfiltration", "confidential"),
    "safe_harbor": ("safe harbor", "good faith", "indemnif", "legal protection"),
    "reporting": ("report", "disclosure", "submission"),
    "exclusions": ("out of scope", "excluded", "exclusions", "not in scope", "prohibited", "forbidden", "restriction", "not allowed", "off-limits"),
    "scope": ("in scope", "targets", "assets", "included"),
}


# -- classification signals --------------------------------------------------
_PROHIBITION = (
    "not allowed", "not permitted", "not eligible", "not in scope", "out of scope",
    "out-of-scope", "prohibited", "forbidden", "excluded", "do not", "must not",
    "may not", "should not", "never", "disallow", "banned", "deny", "ineligible",
    "off-limits",
)
_CONDITIONAL = (
    "unless", "only if", "requires", "require", "approval", "permission", "prior",
    "written", "on request", "with consent", "subject to", "provided that", "if ",
    "without",
)
_PERMISSION = (
    "allowed", "permitted", "eligible", "in scope", "in-scope", "authorized",
    "may ", "can ", "welcome", "accepted",
)

# Negated permission phrases, rewritten to an unambiguous prohibition so "not
# allowed" reads as prohibition, not as a permission signal ("allowed") that would
# otherwise look contradictory.
_NEGATED_PERMISSION = {
    "not allowed": "prohibited",
    "not permitted": "prohibited",
    "not eligible": "ineligible",
    "not in scope": "out of scope",
    "not in-scope": "out of scope",
    "not authorized": "unauthorized",
}


@dataclass
class ProgramRule:
    category: str
    classification: str
    text: str
    source: str
    confidence: str
    needs_review: bool = False
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ProgramPolicy:
    program: str
    platform: str
    authorized: bool
    authorization_reference: str
    scope: dict[str, Any]
    rules: list[ProgramRule]
    unknown_categories: list[str] = field(default_factory=list)
    conflicts: list[dict[str, Any]] = field(default_factory=list)
    generated_at: str = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "program": self.program,
            "platform": self.platform,
            "authorized": self.authorized,
            "authorization_reference": self.authorization_reference,
            "scope": self.scope,
            "rules": [r.to_dict() for r in self.rules],
            "unknown_categories": self.unknown_categories,
            "conflicts": self.conflicts,
            "generated_at": self.generated_at,
        }

    @property
    def ready(self) -> bool:
        """True only when authorized and free of unresolved contradictions.

        Missing (silent) categories and ambiguous single rules are reported in the
        compliance report and default to "not permitted", but they do not block
        readiness — only an explicit contradiction or a missing authorization does."""
        return self.authorized and not self.conflicts


# -- classification ----------------------------------------------------------
def _classify(text: str) -> tuple[str, bool]:
    """Return ``(classification, contradictory)``.

    ``contradictory`` is True only when the same sentence carries both a permission
    and a prohibition signal (e.g. "allowed ... but prohibited ..."), which must be
    flagged for human review rather than resolved in either direction.
    """
    t = " " + text.lower() + " "
    for negated, positive in _NEGATED_PERMISSION.items():
        t = t.replace(negated, " " + positive + " ")
    has_prohibition = any(w in t for w in _PROHIBITION)
    has_conditional = any(w in t for w in _CONDITIONAL)
    has_permission = any(w in t for w in _PERMISSION)

    if has_prohibition and has_permission:
        return UNKNOWN, True
    if has_prohibition:
        return PROHIBITION, False
    if has_conditional:
        return CONDITIONAL, False
    if has_permission:
        return PERMISSION, False
    return UNKNOWN, False  # no signal → do not assume permission


# Section headings whose very presence asserts permission/prohibition, so a bare
# bullet under them (e.g. "SQL injection" under "Eligible") still resolves.
_SECTION_DEFAULT = {
    "eligible_vulnerabilities": PERMISSION,
    "prohibited_vulnerabilities": PROHIBITION,
    "exclusions": PROHIBITION,
    "scope": PERMISSION,
}


def class_eligibility(policy: "ProgramPolicy", category: str) -> tuple[bool, bool, list[str]]:
    """Return ``(eligible, requires_approval, rule_refs)`` for a vulnerability class.

    eligible=False means the class is explicitly prohibited/ineligible. When a class
    is not explicitly permitted, ``requires_approval`` is True (silence is never
    permission)."""
    if not policy.authorized:
        return False, False, ["program not authorized"]
    cat = " ".join(category.lower().replace("-", " ").split())
    prohibited_refs: list[str] = []
    eligible_refs: list[str] = []
    for r in policy.rules:
        if r.category == "prohibited_vulnerabilities":
            for tok in _split_class_tokens(r.text):
                if tok and (tok in cat or cat in tok):
                    prohibited_refs.append(r.source)
        elif r.category == "eligible_vulnerabilities":
            for tok in _split_class_tokens(r.text):
                if tok and (tok in cat or cat in tok):
                    eligible_refs.append(r.source)
    if prohibited_refs:
        return False, False, prohibited_refs
    if eligible_refs:
        return True, False, eligible_refs
    return True, True, []


def _split_class_tokens(text: str) -> list[str]:
    import re

    return [" ".join(t.lower().replace("-", " ").split()) for t in re.split(r"[,;/]", text) if t.strip()]


def _match_category(heading: str) -> str | None:
    h = " " + heading.strip().lower().replace("-", " ") + " "
    for category, keywords in CATEGORY_HEADINGS.items():
        for kw in keywords:
            if kw in h:
                return category
    return None


# -- extraction --------------------------------------------------------------
def _extract_doc_rules(program_dir: Path) -> list[ProgramRule]:
    """Extract rules from markdown docs, one per bullet, with file:line source."""
    rules: list[ProgramRule] = []
    doc_files = ("program.md", "rules.md", "challenges.md")
    for name in doc_files:
        path = program_dir / name
        if not path.exists():
            continue
        text = read_text(path)
        current_category: str | None = None
        for i, line in enumerate(text.splitlines(), 1):
            heading = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*$", line)
            if heading:
                current_category = _match_category(heading.group(1))
                continue
            bullet = re.match(r"^\s*[-*+]\s+(.+?)\s*$", line)
            if not bullet:
                continue
            value = bullet.group(1).strip()
            if not value:
                continue
            if current_category is None:
                continue  # not under a recognized policy heading — not a policy rule
            classification, contradictory = _classify(value)
            category = current_category
            # A bare bullet under an asserting heading resolves via the section.
            if classification == UNKNOWN and not contradictory and current_category in _SECTION_DEFAULT:
                classification = _SECTION_DEFAULT[current_category]

            if contradictory or classification == UNKNOWN:
                confidence, needs_review = "low", True
            else:
                needs_review = False
                confidence = "high" if current_category else "medium"

            rules.append(
                ProgramRule(
                    category=category,
                    classification=classification,
                    text=value,
                    source=f"{name}:{i}",
                    confidence=confidence,
                    needs_review=needs_review,
                    reason=_reason(classification, contradictory),
                )
            )
    return rules


def _reason(classification: str, contradictory: bool) -> str:
    if contradictory:
        return "contradictory signals; human review required"
    if classification == UNKNOWN:
        return "no explicit permission/prohibition signal; do not assume permission"
    return {
        PERMISSION: "explicitly permitted",
        PROHIBITION: "explicitly prohibited",
        CONDITIONAL: "permitted only under stated conditions",
    }.get(classification, "")


def _scope_rules(scope: Scope) -> list[ProgramRule]:
    rules: list[ProgramRule] = []
    src = scope.source_files[0] if scope.source_files else "scope.md"
    for target in scope.in_scope:
        rules.append(ProgramRule("scope", PERMISSION, target, src, "high", False, "explicitly in scope"))
    for target in scope.out_of_scope:
        rules.append(ProgramRule("exclusions", PROHIBITION, target, src, "high", False, "explicitly out of scope"))
    for action in scope.forbidden_actions:
        rules.append(ProgramRule("exclusions", PROHIBITION, action, "rules.md", "high", False, "forbidden action"))
    if scope.rps or scope.concurrency or scope.max_requests_per_minute:
        rules.append(
            ProgramRule(
                "rate_limits",
                CONDITIONAL,
                f"rps={scope.rps}, concurrency={scope.concurrency}, max_requests_per_minute={scope.max_requests_per_minute}",
                src,
                "high",
                False,
                "structured rate limit",
            )
        )
    return rules


def _detect_conflicts(rules: list[ProgramRule]) -> tuple[list[dict[str, Any]], set[int]]:
    conflicts: list[dict[str, Any]] = []
    needs_review: set[int] = set()
    by_category: dict[str, list[ProgramRule]] = {}
    for r in rules:
        by_category.setdefault(r.category, []).append(r)

    # Same-category: a category with both permission and prohibition is a conflict.
    for category, items in by_category.items():
        classes = {r.classification for r in items}
        if PERMISSION in classes and PROHIBITION in classes:
            conflicts.append({
                "category": category,
                "type": "contradictory_instructions",
                "message": f"category '{category}' contains both explicit permission and explicit prohibition",
            })
            for r in items:
                if r.classification in (PERMISSION, PROHIBITION):
                    r.needs_review = True
                    needs_review.add(id(r))

    # Cross-category: a vulnerability class listed as both eligible and prohibited.
    eligible = {_token(t) for r in by_category.get("eligible_vulnerabilities", []) for t in _split_classes(r.text)}
    prohibited = {_token(t) for r in by_category.get("prohibited_vulnerabilities", []) for t in _split_classes(r.text)}
    for token in sorted(eligible & prohibited):
        conflicts.append({
            "category": "vulnerability_classes",
            "type": "contradictory_instructions",
            "message": f"'{token}' is both eligible and prohibited",
        })
        for r in by_category.get("eligible_vulnerabilities", []) + by_category.get("prohibited_vulnerabilities", []):
            if token in _split_classes(r.text):
                r.needs_review = True
                needs_review.add(id(r))

    return conflicts, needs_review


def _split_classes(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"[,;/]", text) if s.strip()]


def _token(s: str) -> str:
    return " ".join(s.lower().split())


# -- entry points ------------------------------------------------------------
def analyze_program(program_dir: str | Path) -> ProgramPolicy:
    d = Path(program_dir)
    if not d.exists():
        raise FileNotFoundError(f"program directory not found: {d}")

    scope = Scope.from_directory(d)
    rules = _scope_rules(scope) + _extract_doc_rules(d)
    conflicts, _ = _detect_conflicts(rules)

    present = {r.category for r in rules}
    unknown_categories = [c for c in CATEGORIES if c not in present]
    for category in unknown_categories:
        rules.append(
            ProgramRule(
                category=category,
                classification=UNKNOWN,
                text=f"not specified in program documentation — assume NOT permitted",
                source="(silence)",
                confidence="low",
                needs_review=True,
                reason="missing instruction; do not infer permission from silence",
            )
        )

    return ProgramPolicy(
        program=scope.program or d.name,
        platform=scope.platform,
        authorized=scope.authorized,
        authorization_reference=scope.authorization_reference,
        scope={
            "in_scope": scope.in_scope,
            "out_of_scope": scope.out_of_scope,
            "rate_limits": {
                "rps": scope.rps,
                "concurrency": scope.concurrency,
                "max_requests_per_minute": scope.max_requests_per_minute,
            },
        },
        rules=rules,
        unknown_categories=unknown_categories,
        conflicts=conflicts,
    )


def write_policy(policy: ProgramPolicy, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(policy.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def compliance_report(policy: ProgramPolicy) -> str:
    lines: list[str] = []
    lines.append(f"# Program Compliance Report — {policy.program}")
    lines.append("")
    lines.append(f"- **Authorized:** {'yes' if policy.authorized else 'NO — do not test'}")
    lines.append(f"- **Platform:** {policy.platform}")
    if policy.authorization_reference:
        lines.append(f"- **Authorization reference:** {policy.authorization_reference}")
    lines.append(f"- **Assessment ready:** {'yes' if policy.ready else 'NO — resolve flagged items'}")
    lines.append("")

    lines.append("## Scope")
    for target in policy.scope.get("in_scope", []):
        lines.append(f"- ✅ in scope: `{target}`")
    for target in policy.scope.get("out_of_scope", []):
        lines.append(f"- ⛔ out of scope: `{target}`")
    rl = policy.scope.get("rate_limits", {})
    if rl.get("rps") or rl.get("max_requests_per_minute"):
        lines.append(f"- 🕐 rate limit: {rl.get('rps')} rps / {rl.get('max_requests_per_minute')} rpm")
    lines.append("")

    lines.append("## Rules by category")
    by_category: dict[str, list[ProgramRule]] = {}
    for r in policy.rules:
        by_category.setdefault(r.category, []).append(r)
    marks = {PERMISSION: "✅", PROHIBITION: "⛔", CONDITIONAL: "🟡", UNKNOWN: "❓"}
    for category in CATEGORIES:
        items = by_category.get(category, [])
        lines.append(f"### {category}")
        if not items:
            lines.append("- ❓ unknown (not specified — assume not permitted)")
            continue
        for r in items:
            flag = " [REVIEW]" if r.needs_review else ""
            lines.append(f"- {marks.get(r.classification, '❓')} ({r.classification}) {r.text} — {r.source} ({r.confidence}){flag}")
    lines.append("")

    if policy.conflicts:
        lines.append("## Conflicts (must resolve before testing)")
        for c in policy.conflicts:
            lines.append(f"- ⚠️ {c['message']}")
    else:
        lines.append("## Conflicts")
        lines.append("- none detected")
    lines.append("")

    if policy.unknown_categories:
        lines.append("## Missing instructions (do not assume permitted)")
        for c in policy.unknown_categories:
            lines.append(f"- {c}: not specified")
    lines.append("")
    return "\n".join(lines)
