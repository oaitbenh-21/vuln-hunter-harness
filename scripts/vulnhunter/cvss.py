"""Minimal CVSS v3.1 base score calculator (for consistent severity scoring)."""

from __future__ import annotations

from dataclasses import dataclass

AV = {"N": 0.85, "A": 0.62, "L": 0.55, "P": 0.2}
AC = {"L": 0.77, "H": 0.44}
PR_UNCHANGED = {"N": 0.85, "L": 0.62, "H": 0.27}
PR_CHANGED = {"N": 0.85, "L": 0.68, "H": 0.5}
UI = {"N": 0.85, "R": 0.62}
CIA = {"H": 0.56, "L": 0.22, "N": 0.0}


@dataclass(frozen=True)
class Cvss31:
    AV: str = "N"
    AC: str = "L"
    PR: str = "N"
    UI: str = "N"
    S: str = "U"
    C: str = "N"
    I: str = "N"
    A: str = "N"

    def vector(self) -> str:
        return f"CVSS:3.1/AV:{self.AV}/AC:{self.AC}/PR:{self.PR}/UI:{self.UI}/S:{self.S}/C:{self.C}/I:{self.I}/A:{self.A}"

    def base_score(self) -> float:
        changed = self.S == "C"
        iss = 1 - ((1 - CIA[self.C]) * (1 - CIA[self.I]) * (1 - CIA[self.A]))
        if changed:
            impact = 7.52 * (iss - 0.029) - 3.25 * ((iss - 0.02) ** 15)
        else:
            impact = 6.42 * iss
        pr = (PR_CHANGED if changed else PR_UNCHANGED)[self.PR]
        exploitability = 8.22 * AV[self.AV] * AC[self.AC] * pr * UI[self.UI]
        if impact <= 0:
            return 0.0
        if changed:
            score = min(1.08 * (impact + exploitability), 10)
        else:
            score = min(impact + exploitability, 10)
        return round(score + 1e-9, 1)

    @classmethod
    def parse(cls, vector: str) -> "Cvss31":
        parts: dict[str, str] = {}
        for token in vector.replace("CVSS:3.1/", "").split("/"):
            if ":" in token:
                k, v = token.split(":", 1)
                parts[k] = v
        return cls(**{k: v for k, v in parts.items() if k in {"AV", "AC", "PR", "UI", "S", "C", "I", "A"}})


def severity_from_score(score: float) -> str:
    if score >= 9.0:
        return "critical"
    if score >= 7.0:
        return "high"
    if score >= 4.0:
        return "medium"
    if score > 0:
        return "low"
    return "informational"


SEVERITY_ORDER = {
    "critical": 5,
    "high": 4,
    "medium": 3,
    "low": 2,
    "informational": 1,
    "info": 1,
}


def severity_rank(severity: str) -> int:
    return SEVERITY_ORDER.get((severity or "").lower(), 0)
