"""Persistence for assets, findings, plans and evidence under results/<target>/."""

from __future__ import annotations

import json
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .config import Workspace
from .models import Asset, Finding, PlanTask
from .utils import ensure_dir, read_text, safe_filename, utc_now, write_text


class Store:
    def __init__(self, workspace: Workspace) -> None:
        self.ws = workspace.ensure()
        self._lock = threading.RLock()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Serialize a load→mutate→save cycle so concurrent writers cannot lose an
        update. Reads of multiple files inside this block form one consistent
        snapshot (the basis for consistent dashboard projections)."""
        with self._lock:
            yield

    # -- generic -----------------------------------------------------------
    def _read_json(self, path: Path, default: Any) -> Any:
        try:
            return json.loads(read_text(path) or "null") or default
        except json.JSONDecodeError:
            return default

    def _write_json(self, path: Path, data: Any) -> None:
        with self._lock:
            ensure_dir(path.parent)
            write_text(path, json.dumps(data, indent=2, ensure_ascii=False, sort_keys=False))

    def write_json(self, name: str, data: Any) -> Path:
        path = self.ws.results_dir / name
        self._write_json(path, data)
        return path

    def read_json(self, name: str, default: Any = None) -> Any:
        return self._read_json(self.ws.results_dir / name, default)

    # -- assets ------------------------------------------------------------
    @property
    def assets_path(self) -> Path:
        return self.ws.recon_dir / "assets.json"

    def load_assets(self) -> list[Asset]:
        raw = self._read_json(self.assets_path, [])
        return [Asset.from_dict(a) for a in raw if isinstance(a, dict)]

    def save_assets(self, assets: list[Asset]) -> Path:
        seen: dict[str, Asset] = {}
        for a in assets:
            key = a.url or a.host
            if key in seen:
                existing = seen[key]
                existing.tech = sorted(set(existing.tech) | set(a.tech))
                # Later passes (e.g. fingerprint) carry richer data than the
                # initial probe; keep the best values without losing first_seen.
                if a.title:
                    existing.title = a.title
                if a.server:
                    existing.server = a.server
                if a.status:
                    existing.status = a.status
                if a.headers:
                    existing.headers = {**existing.headers, **a.headers}
                existing.first_seen = existing.first_seen or a.first_seen
                existing.last_seen = a.last_seen or utc_now()
            else:
                seen[key] = a
        self._write_json(self.assets_path, [a.to_dict() for a in seen.values()])
        return self.assets_path

    def upsert_assets(self, new_assets: list[Asset]) -> list[Asset]:
        with self.transaction():
            merged = self.load_assets() + new_assets
            self.save_assets(merged)
            return self.load_assets()

    # -- findings ----------------------------------------------------------
    @property
    def findings_path(self) -> Path:
        return self.ws.findings_dir / "findings.json"

    def load_findings(self) -> list[Finding]:
        raw = self._read_json(self.findings_path, [])
        return [Finding.from_dict(f) for f in raw if isinstance(f, dict)]

    def save_findings(self, findings: list[Finding]) -> Path:
        by_id: dict[str, Finding] = {}
        for f in findings:
            if f.id in by_id:
                old = by_id[f.id]
                old.updated_at = utc_now()
                old.confidence = max(old.confidence, f.confidence)
                # Merge helper must never promote/transition validation state.
                # Status/validation changes only flow through the dedicated
                # validator transition (replace_finding via record_validation).
                old.evidence.extend(f.evidence)
                by_id[f.id] = old
            else:
                by_id[f.id] = f
        ordered = sorted(by_id.values(), key=lambda f: f.sort_key())
        self._write_json(self.findings_path, [f.to_dict() for f in ordered])
        return self.findings_path

    def add_findings(self, findings: list[Finding]) -> list[Finding]:
        with self.transaction():
            merged = self.load_findings() + findings
            self.save_findings(merged)
            return self.load_findings()

    def upsert_finding(self, finding: Finding) -> Finding:
        with self.transaction():
            findings = {f.id: f for f in self.load_findings()}
            existing = findings.get(finding.id)
            if existing:
                finding.created_at = existing.created_at
                finding.status = existing.status
                finding.validation = existing.validation
                finding.validation_history = list(existing.validation_history)
                finding.evidence = existing.evidence + finding.evidence
            findings[finding.id] = finding
            self.save_findings(list(findings.values()))
            return finding

    def replace_finding(self, finding: Finding) -> Finding:
        """Persist *finding* exactly (no evidence merge) under the store lock."""
        with self.transaction():
            findings = self.load_findings()
            out: list[Finding] = []
            replaced = False
            for existing in findings:
                if existing.id == finding.id:
                    out.append(finding)
                    replaced = True
                else:
                    out.append(existing)
            if not replaced:
                out.append(finding)
            self.save_findings(out)
            return finding

    def get_finding(self, finding_id: str) -> Finding | None:
        for f in self.load_findings():
            if f.id == finding_id:
                return f
        # allow prefix match
        matches = [f for f in self.load_findings() if f.id.startswith(finding_id)]
        return matches[0] if len(matches) == 1 else None

    def save_evidence_file(self, finding_id: str, name: str, content: str) -> Path:
        """Persist an immutable evidence artifact and append its manifest entry.

        Legacy helper retained for compatibility; new code should use
        :class:`vulnhunter.evidence.EvidenceService` directly.
        """
        from .evidence import EvidenceService

        record = EvidenceService(self.ws).store(
            content,
            finding_id=finding_id,
            kind="artifact",
            title=name,
            name=name,
            provenance="legacy-save-evidence-file",
            source="storage",
            redact=True,
            require_finding=False,
        )
        return self.ws.evidence_dir / record.blob_path

    def _append_evidence(self, finding_id: str, name: str, size: int) -> None:
        """Append-only, ordered evidence manifest — durable and never overwritten."""
        with self.transaction():
            manifest = self.ws.evidence_dir / "evidence.jsonl"
            ensure_dir(manifest.parent)
            with open(manifest, "a", encoding="utf-8") as fh:
                fh.write(
                    json.dumps(
                        {"finding_id": finding_id, "name": name, "size": size, "captured_at": utc_now()}
                    )
                    + "\n"
                )

    # -- plan / state ------------------------------------------------------
    @property
    def plan_path(self) -> Path:
        return self.ws.results_dir / "plan.json"

    def load_plan(self) -> list[PlanTask]:
        raw = self._read_json(self.plan_path, [])
        if isinstance(raw, dict):
            raw = raw.get("tasks", [])
        return [PlanTask.from_dict(t) for t in raw if isinstance(t, dict)]

    def save_plan(self, tasks: list[PlanTask]) -> Path:
        self._write_json(self.plan_path, [t.to_dict() for t in tasks])
        return self.plan_path

    @property
    def state_path(self) -> Path:
        return self.ws.state_path()

    def load_state(self) -> dict[str, Any]:
        return self._read_json(
            self.state_path,
            {"target": self.ws.target, "created_at": utc_now(), "modules": {}, "findings": 0},
        )

    def save_state(self, state: dict[str, Any]) -> Path:
        state["updated_at"] = utc_now()
        self._write_json(self.state_path, state)
        return self.state_path

    def mark_module(self, module: str, status: str, **extra: Any) -> dict[str, Any]:
        with self.transaction():
            state = self.load_state()
            state.setdefault("modules", {})[module] = {"status": status, "updated_at": utc_now(), **extra}
            state["findings"] = len(self.load_findings())
            self.save_state(state)
            return state

    def snapshot(self) -> dict[str, Any]:
        """One consistent projection of the canonical per-target state, read under a
        single lock so the counts cannot disagree with each other. The dashboard
        should project from this (or from `vh status`, which returns it) rather than
        reading plan.json / findings.json / assets.json independently."""
        with self.transaction():
            tasks = self.load_plan()
            findings = self.load_findings()
            assets = self.load_assets()
            state = self.load_state()

        by_status: dict[str, int] = {}
        for t in tasks:
            by_status[t.status] = by_status.get(t.status, 0) + 1
        by_severity: dict[str, int] = {}
        for f in findings:
            by_severity[f.severity] = by_severity.get(f.severity, 0) + 1

        return {
            "target": self.ws.target,
            "tasks": len(tasks),
            "tasks_by_status": by_status,
            "findings": len(findings),
            "findings_by_severity": by_severity,
            "assets": len(assets),
            "live_assets": len([a for a in assets if a.status and a.status < 500]),
            "modules": state.get("modules", {}),
            "next_task": next(
                (t.to_dict() for t in tasks if t.status in ("pending", "in_progress")), None
            ),
            "updated_at": utc_now(),
        }
