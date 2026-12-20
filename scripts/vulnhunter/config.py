"""Configuration loading and workspace path resolution."""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .utils import PROJECT_ROOT, ensure_dir, read_text


DEFAULTS: dict[str, Any] = {
    "engine": {
        "target": "target",
        "programs_dir": "programs",
        "results_dir": "results",
        "data_dir": "data",
        "logs_dir": "logs",
        "wordlists_dir": "wordlists",
    },
    "http": {
        "user_agent": "VulnHunter/1.0 (authorized security assessment)",
        "timeout_seconds": 15,
        "max_retries": 2,
        "max_redirects": 5,
        "max_body_bytes": 2097152,
        "verify_tls": True,
        "follow_redirects": False,
    },
    "safety": {
        "require_authorization": True,
        "block_private_targets_unless_scoped": True,
        "allow_state_changing_methods": False,
        "execution_profile": "",
        "max_requests_per_minute": 120,
        "max_requests_per_run": 2000,
        "global_concurrency": 3,
    },
    "recon": {"providers": ["subfinder", "assetfinder", "amass"], "passive_only": True, "probe_http": True},
    "dirfinder": {
        "wordlist": "wordlists/directories.txt",
        "extensions": [""],
        "status_allow": [200, 204, 301, 302, 307, 401, 403, 405],
        "exclude_lengths": [],
        "concurrency": 3,
        "max_urls": 2000,
        "soft_404_samples": 2,
    },
    "api": {
        "spec_paths": [
            "/openapi.json",
            "/swagger.json",
            "/swagger/v1/swagger.json",
            "/api-docs",
            "/v3/api-docs",
            "/v2/api-docs",
            "/api/swagger.json",
            "/.well-known/openapi.json",
        ]
    },
    "graphql": {
        "endpoints": ["/graphql", "/api/graphql", "/v1/graphql", "/query", "/gql"],
        "max_depth": 5,
    },
}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(path: str | Path | None = None, root: Path | None = None) -> dict[str, Any]:
    root = root or PROJECT_ROOT
    cfg = copy.deepcopy(DEFAULTS)
    candidate = Path(path) if path else root / "config" / "vulnhunter.json"
    if candidate.exists():
        try:
            cfg = _deep_merge(cfg, json.loads(read_text(candidate) or "{}"))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"Invalid config JSON at {candidate}: {exc}") from exc
    return cfg


@dataclass
class Workspace:
    """Resolved filesystem layout for one target/program run."""

    root: Path
    config: dict[str, Any] = field(default_factory=dict)
    target: str = "target"

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        self.target = self.target or "target"

    def path(self, *parts: str) -> Path:
        return self.root.joinpath(*parts)

    @property
    def programs_dir(self) -> Path:
        return self.path(self.config["engine"]["programs_dir"])

    @property
    def program_dir(self) -> Path:
        return self.programs_dir / self.target

    @property
    def results_dir(self) -> Path:
        return self.path(self.config["engine"]["results_dir"]) / self.target

    @property
    def data_dir(self) -> Path:
        return self.path(self.config["engine"]["data_dir"])

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"

    @property
    def fingerprints_dir(self) -> Path:
        return self.data_dir / "fingerprints"

    @property
    def logs_dir(self) -> Path:
        return self.path(self.config["engine"]["logs_dir"])

    @property
    def wordlists_dir(self) -> Path:
        return self.path(self.config["engine"]["wordlists_dir"])

    @property
    def recon_dir(self) -> Path:
        return self.results_dir / "reconnaissance"

    @property
    def endpoints_dir(self) -> Path:
        return self.results_dir / "endpoints"

    @property
    def findings_dir(self) -> Path:
        return self.results_dir / "vulnerabilities"

    @property
    def evidence_dir(self) -> Path:
        return self.results_dir / "evidence"

    @property
    def reports_dir(self) -> Path:
        return self.results_dir / "reports"

    def ensure(self) -> "Workspace":
        for d in (
            self.program_dir,
            self.recon_dir,
            self.endpoints_dir,
            self.findings_dir,
            self.evidence_dir,
            self.reports_dir,
            self.raw_dir,
            self.processed_dir,
            self.fingerprints_dir,
            self.logs_dir,
            self.wordlists_dir,
        ):
            ensure_dir(d)
        return self

    def state_path(self) -> Path:
        return self.results_dir / "state.json"

    def audit_path(self) -> Path:
        return self.logs_dir / f"audit-{self.target}.jsonl"
