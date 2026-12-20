"""Immutable, content-addressed evidence store.

Evidence artifacts are written once under ``results/<target>/evidence/``:

* ``blobs/<sha256[:2]>/<sha256>`` — read-only content-addressed artifact;
* ``records/<evidence_id>.json`` — immutable metadata record with a self-check;
* ``evidence.jsonl`` — append-only manifest compatible with the legacy reader.

Records carry engagement/finding/task ownership, provenance, an explicit
observed/inferred/hypothesis classification, redaction status and retention.
Writes reject cross-engagement/cross-finding ownership violations and integrity
verification detects modified, missing or substituted artifacts.
"""

from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from .models import Evidence, Finding
from .utils import ensure_dir, redact_secrets, safe_filename, stable_id, utc_now


CLASSIFICATIONS = ("observed", "inferred", "hypothesis")
_MANIFEST_LOCK = threading.RLock()


class EvidenceError(RuntimeError):
    def __init__(self, message: str, *, code: str = "evidence_error") -> None:
        super().__init__(message)
        self.code = code


class EvidenceOwnershipError(EvidenceError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="evidence_ownership_error")


class EvidenceIntegrityError(EvidenceError):
    def __init__(self, message: str) -> None:
        super().__init__(message, code="evidence_integrity_error")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _record_checksum(record: dict[str, Any]) -> str:
    canonical = {k: v for k, v in record.items() if k != "record_sha256"}
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return _sha256(payload)


@dataclass
class EvidenceRecord:
    id: str
    engagement: str
    finding_id: str
    task_id: str
    kind: str
    title: str
    name: str
    sha256: str
    size: int
    blob_path: str
    record_path: str
    provenance: str
    classification: str
    redacted: bool
    retention: str
    agent: str = ""
    source: str = ""
    captured_at: str = field(default_factory=utc_now)
    metadata: dict[str, Any] = field(default_factory=dict)
    record_sha256: str = ""

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EvidenceRecord":
        allowed = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in data.items() if k in allowed})

    def to_evidence(self) -> Evidence:
        return Evidence(
            kind=self.kind,
            title=self.title,
            notes=f"Artifact stored at evidence/{self.blob_path} ({self.size} bytes, sha256 {self.sha256})",
            path=f"evidence/{self.blob_path}",
            captured_at=self.captured_at,
            id=self.id,
            sha256=self.sha256,
            engagement=self.engagement,
            finding_id=self.finding_id,
            task_id=self.task_id,
            agent=self.agent,
            source=self.source,
            provenance=self.provenance,
            classification=self.classification,
            redacted=self.redacted,
            retention=self.retention,
        )


class EvidenceService:
    def __init__(self, workspace: Any) -> None:
        self.ws = workspace
        self.root: Path = ensure_dir(workspace.evidence_dir)
        self.blobs_dir = ensure_dir(self.root / "blobs")
        self.records_dir = ensure_dir(self.root / "records")
        self.manifest_path = self.root / "evidence.jsonl"
        self.lock_path = self.root / ".evidence.lock"

    # -- locking -----------------------------------------------------------
    @contextlib.contextmanager
    def _file_lock(self) -> Iterator[None]:
        with _MANIFEST_LOCK:
            ensure_dir(self.lock_path.parent)
            with open(self.lock_path, "a+", encoding="utf-8") as fh:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)

    # -- low-level immutable writes ---------------------------------------
    def _write_once(self, path: Path, data: bytes, *, readonly: bool = True) -> bool:
        """Write *data* once. Returns True if created, False if already identical."""
        ensure_dir(path.parent)
        if path.exists():
            if path.read_bytes() != data:
                raise EvidenceIntegrityError(f"immutable file conflict at {path}")
            return False
        fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
        tmp = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            if readonly:
                os.chmod(tmp, 0o444)
            try:
                os.link(tmp, path)
            except FileExistsError:
                if path.read_bytes() != data:
                    raise EvidenceIntegrityError(f"immutable file conflict at {path}")
                return False
            except OSError:
                # Filesystems without hard links: fall back to exclusive create.
                try:
                    out_fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o444 if readonly else 0o644)
                except FileExistsError:
                    if path.read_bytes() != data:
                        raise EvidenceIntegrityError(f"immutable file conflict at {path}")
                    return False
                with os.fdopen(out_fd, "wb") as out_fh:
                    out_fh.write(data)
                    out_fh.flush()
                    os.fsync(out_fh.fileno())
            return True
        finally:
            with contextlib.suppress(OSError):
                tmp.unlink()

    def _append_manifest_unlocked(self, entry: dict[str, Any]) -> None:
        line = json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n"
        with open(self.manifest_path, "a", encoding="utf-8") as fh:
            fh.write(line)
            fh.flush()
            os.fsync(fh.fileno())

    def _append_manifest(self, entry: dict[str, Any]) -> None:
        with self._file_lock():
            self._append_manifest_unlocked(entry)

    # -- ownership validation ---------------------------------------------
    def _validate_ownership(
        self,
        *,
        finding_id: str,
        task_id: str,
        engagement: str,
        require_finding: bool,
    ) -> str:
        expected_engagement = str(getattr(self.ws, "target", "") or "")
        actual = engagement or expected_engagement
        if expected_engagement and actual != expected_engagement:
            raise EvidenceOwnershipError(
                f"evidence engagement '{actual}' does not match workspace '{expected_engagement}'"
            )
        if require_finding:
            if not finding_id:
                raise EvidenceOwnershipError("finding_id is required for evidence ownership")
            from .storage import Store

            store = Store(self.ws)
            if store.get_finding(finding_id) is None:
                raise EvidenceOwnershipError(f"finding '{finding_id}' does not exist in this engagement")
            if task_id:
                tasks = store.load_plan()
                if not any(t.id == task_id for t in tasks):
                    raise EvidenceOwnershipError(f"task '{task_id}' does not exist in this engagement")
        return actual

    # -- public ingest -----------------------------------------------------
    def store(
        self,
        content: bytes | str,
        *,
        finding_id: str,
        kind: str = "http",
        title: str = "",
        name: str = "",
        provenance: str = "manual",
        classification: str = "observed",
        task_id: str = "",
        agent: str = "",
        engagement: str = "",
        source: str = "",
        redact: bool = True,
        retention: str = "standard",
        metadata: dict[str, Any] | None = None,
        captured_at: str = "",
        require_finding: bool = True,
    ) -> EvidenceRecord:
        if classification not in CLASSIFICATIONS:
            raise EvidenceError(
                f"classification must be one of {', '.join(CLASSIFICATIONS)}", code="invalid_classification"
            )
        if not provenance.strip():
            provenance = "manual"
        actual_engagement = self._validate_ownership(
            finding_id=finding_id,
            task_id=task_id,
            engagement=engagement,
            require_finding=require_finding,
        )
        was_redacted = False
        if isinstance(content, str):
            text = content
            if redact:
                clean = redact_secrets(text)
                was_redacted = clean != text
                text = clean
            data = text.encode("utf-8")
        elif isinstance(content, (bytes, bytearray)):
            data = bytes(content)
            if redact:
                # Only text-like payloads are redacted; binary artifacts are stored exactly.
                try:
                    decoded = data.decode("utf-8")
                except UnicodeDecodeError:
                    decoded = None
                if decoded is not None:
                    clean = redact_secrets(decoded)
                    if clean != decoded:
                        was_redacted = True
                        data = clean.encode("utf-8")
        else:
            raise EvidenceError("evidence content must be str or bytes", code="invalid_content")
        digest = _sha256(data)
        blob_rel = f"blobs/{digest[:2]}/{digest}"
        record_id = "ev-" + stable_id(
            actual_engagement, finding_id or "unlinked", task_id, kind, title, digest, length=16
        )
        record_rel = f"records/{safe_filename(record_id)}.json"
        safe_title = redact_secrets(title) if title else ""
        safe_name = safe_filename(name or f"{kind}-{record_id}.txt")
        clean_metadata = _redact_metadata(metadata or {})
        now = captured_at or utc_now()

        with self._file_lock():
            existing_path = self.root / record_rel
            if existing_path.exists():
                existing = self._load_record_file(existing_path)
                if existing.sha256 != digest or existing.finding_id != (finding_id or "") or existing.size != len(data):
                    raise EvidenceIntegrityError(f"evidence id conflict for {record_id}")
                return existing
            blob_path = self.root / blob_rel
            created_blob = self._write_once(blob_path, data, readonly=True)
            record = EvidenceRecord(
                id=record_id,
                engagement=actual_engagement,
                finding_id=finding_id or "",
                task_id=task_id,
                kind=kind,
                title=safe_title,
                name=safe_name,
                sha256=digest,
                size=len(data),
                blob_path=blob_rel,
                record_path=record_rel,
                provenance=provenance,
                classification=classification,
                redacted=was_redacted,
                retention=retention or "standard",
                agent=agent,
                source=source,
                captured_at=now,
                metadata=clean_metadata,
            )
            record.record_sha256 = _record_checksum(record.to_dict())
            record_bytes = json.dumps(record.to_dict(), indent=2, sort_keys=True, ensure_ascii=False).encode("utf-8")
            created_record = self._write_once(existing_path, record_bytes, readonly=True)
            if not created_record:
                existing = self._load_record_file(existing_path)
                if existing.sha256 != digest:
                    raise EvidenceIntegrityError(f"evidence id conflict for {record_id}")
                return existing
            # The blob already existed for duplicate content: it is still consistent.
            _ = created_blob
            self._append_manifest_unlocked(
                {
                    "finding_id": finding_id or "",
                    "name": safe_name,
                    "size": len(data),
                    "captured_at": now,
                    "evidence_id": record.id,
                    "engagement": actual_engagement,
                    "task_id": task_id,
                    "kind": kind,
                    "title": safe_title,
                    "sha256": digest,
                    "blob_path": blob_rel,
                    "record_path": record_rel,
                    "provenance": provenance,
                    "classification": classification,
                    "redacted": was_redacted,
                    "retention": record.retention,
                    "record_sha256": record.record_sha256,
                }
            )
            return record

    def store_text(self, text: str, **kwargs: Any) -> EvidenceRecord:
        return self.store(text, **kwargs)

    def store_bytes(self, data: bytes, **kwargs: Any) -> EvidenceRecord:
        return self.store(data, **kwargs)

    # -- read / verify -----------------------------------------------------
    def _load_record_file(self, path: Path) -> EvidenceRecord:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise EvidenceIntegrityError(f"cannot read evidence record {path.name}: {exc}") from exc
        if not isinstance(raw, dict):
            raise EvidenceIntegrityError(f"evidence record {path.name} is not an object")
        expected_checksum = raw.get("record_sha256", "")
        if not expected_checksum or _record_checksum(raw) != expected_checksum:
            raise EvidenceIntegrityError(f"evidence record {path.name} failed integrity checksum")
        record = EvidenceRecord.from_dict(raw)
        if not record.id or not record.sha256:
            raise EvidenceIntegrityError(f"evidence record {path.name} is missing identity fields")
        return record

    def load_record(self, evidence_id: str, *, verify_blob: bool = True) -> EvidenceRecord:
        safe_id = safe_filename(evidence_id)
        path = self.records_dir / f"{safe_id}.json"
        if not path.exists():
            raise EvidenceError(f"evidence record not found: {evidence_id}", code="evidence_not_found")
        record = self._load_record_file(path)
        if record.id != evidence_id:
            raise EvidenceIntegrityError(f"evidence record id mismatch for {evidence_id}")
        if verify_blob:
            blob = self.root / record.blob_path
            if not blob.exists():
                raise EvidenceIntegrityError(f"evidence blob missing for {evidence_id}")
            data = blob.read_bytes()
            if len(data) != record.size or _sha256(data) != record.sha256:
                raise EvidenceIntegrityError(f"evidence blob integrity failure for {evidence_id}")
        return record

    def get(self, evidence_id: str) -> tuple[EvidenceRecord, bytes]:
        record = self.load_record(evidence_id)
        return record, (self.root / record.blob_path).read_bytes()

    def list_records(self, finding_id: str = "") -> list[EvidenceRecord]:
        out: list[EvidenceRecord] = []
        if not self.records_dir.exists():
            return out
        for path in sorted(self.records_dir.glob("*.json")):
            try:
                record = self._load_record_file(path)
            except EvidenceIntegrityError:
                continue
            if finding_id and record.finding_id != finding_id:
                continue
            out.append(record)
        return out

    def verify(self, evidence_id: str = "") -> dict[str, Any]:
        problems: list[dict[str, str]] = []
        checked = 0
        if evidence_id:
            records = []
            try:
                records = [self.load_record(evidence_id)]
            except EvidenceError as exc:
                problems.append({"evidence_id": evidence_id, "problem": str(exc), "code": exc.code})
        else:
            records = self.list_records()
            # Also detect corrupt record files skipped by list_records.
            for path in sorted(self.records_dir.glob("*.json")):
                try:
                    self._load_record_file(path)
                except EvidenceIntegrityError as exc:
                    problems.append({"evidence_id": path.stem, "problem": str(exc), "code": exc.code})
        for record in records:
            checked += 1
            try:
                self.load_record(record.id, verify_blob=True)
            except EvidenceError as exc:
                problems.append({"evidence_id": record.id, "problem": str(exc), "code": exc.code})
        # Verify manifest entries that reference structured records.
        if not evidence_id and self.manifest_path.exists():
            for line_no, line in enumerate(self.manifest_path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if not line.strip():
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    problems.append({"evidence_id": f"manifest:{line_no}", "problem": "invalid manifest JSON", "code": "manifest_corrupt"})
                    continue
                eid = entry.get("evidence_id")
                if not eid:
                    continue  # legacy append-only manifest entry
                try:
                    record = self.load_record(str(eid))
                    if entry.get("sha256") and entry.get("sha256") != record.sha256:
                        problems.append({"evidence_id": str(eid), "problem": "manifest sha256 mismatch", "code": "manifest_mismatch"})
                    if entry.get("record_sha256") and entry.get("record_sha256") != record.record_sha256:
                        problems.append({"evidence_id": str(eid), "problem": "manifest record checksum mismatch", "code": "manifest_mismatch"})
                except EvidenceError as exc:
                    problems.append({"evidence_id": str(eid), "problem": str(exc), "code": exc.code})
        return {"ok": not problems, "checked": checked, "problems": problems}

    # -- finding integration ----------------------------------------------
    def _serialize_evidence(self, ev: Evidence) -> bytes:
        payload = {
            "kind": ev.kind,
            "title": ev.title,
            "request": ev.request,
            "response": ev.response,
            "notes": ev.notes,
            "captured_at": ev.captured_at,
        }
        return json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True).encode("utf-8")

    def persist_evidence(
        self,
        finding_id: str,
        ev: Evidence,
        *,
        agent: str = "",
        task_id: str = "",
        require_finding: bool = True,
    ) -> Evidence:
        if ev.id or ev.sha256:
            if not (ev.id and ev.sha256):
                raise EvidenceIntegrityError("evidence id and sha256 must be supplied together")
            record = self.load_record(ev.id)
            if record.finding_id != finding_id:
                raise EvidenceOwnershipError(
                    f"evidence '{ev.id}' belongs to finding '{record.finding_id}', not '{finding_id}'"
                )
            if record.sha256 != ev.sha256:
                raise EvidenceIntegrityError(f"evidence '{ev.id}' sha256 does not match immutable record")
            return _apply_record(ev, record)
        content = self._serialize_evidence(ev)
        record = self.store(
            content,
            finding_id=finding_id,
            kind=ev.kind or "note",
            title=ev.title or ev.kind or "evidence",
            provenance=ev.provenance or "finding-evidence",
            classification=ev.classification or "observed",
            task_id=task_id or ev.task_id,
            agent=agent or ev.agent,
            source=ev.source,
            redact=True,
            retention=ev.retention or "standard",
            captured_at=ev.captured_at,
            require_finding=require_finding,
        )
        return _apply_record(ev, record)

    def attach_to_finding(
        self,
        finding: Finding,
        *,
        agent: str = "",
        task_id: str = "",
        require_finding: bool = True,
    ) -> Finding:
        if finding.evidence:
            for ev in finding.evidence:
                self.persist_evidence(
                    finding.id,
                    ev,
                    agent=agent,
                    task_id=task_id,
                    require_finding=require_finding,
                )
        finding.touch()
        return finding

    def verify_finding(self, finding: Finding) -> list[dict[str, str]]:
        problems: list[dict[str, str]] = []
        for index, ev in enumerate(finding.evidence):
            if not ev.id or not ev.sha256:
                problems.append(
                    {"index": str(index), "problem": "evidence is not persisted with id/sha256", "code": "evidence_unarchived"}
                )
                continue
            try:
                record = self.load_record(ev.id)
            except EvidenceError as exc:
                problems.append({"index": str(index), "evidence_id": ev.id, "problem": str(exc), "code": exc.code})
                continue
            if record.sha256 != ev.sha256:
                problems.append(
                    {"index": str(index), "evidence_id": ev.id, "problem": "finding sha256 disagrees with immutable record", "code": "evidence_mismatch"}
                )
            if record.finding_id != finding.id:
                problems.append(
                    {"index": str(index), "evidence_id": ev.id, "problem": "evidence belongs to a different finding", "code": "evidence_ownership_error"}
                )
        return problems


def _apply_record(ev: Evidence, record: EvidenceRecord) -> Evidence:
    ev.id = record.id
    ev.sha256 = record.sha256
    ev.engagement = record.engagement
    ev.finding_id = record.finding_id
    ev.task_id = record.task_id
    ev.agent = record.agent or ev.agent
    ev.source = record.source or ev.source
    ev.provenance = record.provenance
    ev.classification = record.classification
    ev.redacted = record.redacted
    ev.retention = record.retention
    ev.path = f"evidence/{record.blob_path}"
    ev.captured_at = record.captured_at
    return ev


def _redact_metadata(value: Any) -> Any:
    if isinstance(value, str):
        return redact_secrets(value)
    if isinstance(value, list):
        return [_redact_metadata(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _redact_metadata(v) for k, v in value.items()}
    return value
