"""Core data models: assets, evidence, findings, plan tasks."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from .cvss import Cvss31, severity_from_score, severity_rank
from .utils import finding_id, utc_now


STATUSES = ("candidate", "needs_review", "validated", "rejected", "duplicate", "informational")


@dataclass
class Evidence:
    kind: str = "http"  # http | tls | dns | note | schema | screenshot
    title: str = ""
    request: str = ""
    response: str = ""
    notes: str = ""
    path: str = ""
    captured_at: str = field(default_factory=utc_now)
    # Immutable evidence-store metadata (backwards compatible defaults for
    # legacy inline evidence; new captures are persisted and integrity-checked).
    id: str = ""
    sha256: str = ""
    engagement: str = ""
    finding_id: str = ""
    task_id: str = ""
    agent: str = ""
    source: str = ""
    provenance: str = ""
    classification: str = "observed"  # observed | inferred | hypothesis
    redacted: bool = False
    retention: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Evidence":
        allowed = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in allowed})


@dataclass
class Finding:
    id: str = ""
    title: str = ""
    category: str = ""
    severity: str = "informational"
    confidence: float = 0.0
    status: str = "candidate"
    asset: str = ""
    endpoint: str = ""
    method: str = ""
    parameter: str = ""
    description: str = ""
    impact: str = ""
    observed_impact: str = ""
    measured_impact: str = ""
    proof_basis: str = ""
    counterevidence: str = ""
    confidence_rationale: str = ""
    preconditions: str = ""
    remediation: str = ""
    references: list[str] = field(default_factory=list)
    reproduction: list[str] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    cvss_vector: str = ""
    cvss_score: float = 0.0
    agent: str = ""
    tags: list[str] = field(default_factory=list)
    validation: dict[str, Any] = field(default_factory=dict)
    validation_history: list[dict[str, Any]] = field(default_factory=list)
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        if not self.id:
            self.id = finding_id(self.title or "untitled", self.asset, self.category)
        if self.cvss_vector and not self.cvss_score:
            try:
                self.cvss_score = Cvss31.parse(self.cvss_vector).base_score()
            except Exception:
                self.cvss_score = 0.0
        if self.cvss_score and (not self.severity or self.severity == "informational"):
            self.severity = severity_from_score(self.cvss_score)
        self.severity = (self.severity or "informational").lower()

    def compute_cvss(self) -> float:
        if self.cvss_vector:
            self.cvss_score = Cvss31.parse(self.cvss_vector).base_score()
            if self.severity in ("", "informational") or self.severity is None:
                self.severity = severity_from_score(self.cvss_score)
        return self.cvss_score

    def add_evidence(self, evidence: Evidence) -> None:
        self.evidence.append(evidence)
        self.touch()

    def touch(self) -> None:
        self.updated_at = utc_now()

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["evidence"] = [e.to_dict() if isinstance(e, Evidence) else e for e in self.evidence]
        return d

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Finding":
        d = dict(d or {})
        ev = d.get("evidence") or []
        d["evidence"] = [Evidence.from_dict(e) if isinstance(e, dict) else e for e in ev]
        allowed = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in d.items() if k in allowed})

    def sort_key(self) -> tuple[int, float, str]:
        return (-severity_rank(self.severity), -self.confidence, self.title)


@dataclass
class Asset:
    host: str = ""
    url: str = ""
    status: int = 0
    title: str = ""
    server: str = ""
    tech: list[str] = field(default_factory=list)
    headers: dict[str, str] = field(default_factory=dict)
    source: str = ""
    in_scope: bool = True
    first_seen: str = field(default_factory=utc_now)
    last_seen: str = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Asset":
        allowed = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in (d or {}).items() if k in allowed})


@dataclass
class PlanTask:
    id: str
    phase: str
    module: str
    agent: str
    description: str
    priority: int = 3
    status: str = "pending"  # pending | in_progress | done | skipped | blocked
    command: str = ""
    target: str = ""
    notes: str = ""
    updated_at: str = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "PlanTask":
        allowed = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in (d or {}).items() if k in allowed})
