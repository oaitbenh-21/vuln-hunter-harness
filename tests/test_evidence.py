"""Immutable evidence store: integrity, ownership, redaction and concurrency."""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.config import Workspace, load_config  # noqa: E402
from vulnhunter.evidence import (  # noqa: E402
    EvidenceError,
    EvidenceIntegrityError,
    EvidenceOwnershipError,
    EvidenceService,
)
from vulnhunter.models import Evidence, Finding, PlanTask  # noqa: E402
from vulnhunter.storage import Store  # noqa: E402


def make_env():
    tmp = tempfile.mkdtemp()
    ws = Workspace(root=tmp, config=load_config(), target="target").ensure()
    store = Store(ws)
    store.put_finding = None  # guard against accidental reliance
    finding = Finding(id="vh-finding-1", title="SQLi", asset="example.com", endpoint="https://example.com/q")
    store.add_findings([finding])
    return ws, store, finding, tmp


class EvidenceStoreTests(unittest.TestCase):
    def test_store_hashes_redacts_and_indexes(self):
        ws, store, finding, tmp = make_env()
        svc = EvidenceService(ws)
        rec = svc.store(
            "Authorization: Bearer secretvalue12345\nHTTP 200",
            finding_id=finding.id,
            kind="http",
            title="Search response",
            provenance="http-capture",
            classification="observed",
            source="live-request",
        )
        expected = hashlib.sha256(
            b"Authorization: Bearer <redacted>\nHTTP 200"
        ).hexdigest()
        self.assertEqual(rec.sha256, expected)
        self.assertTrue(rec.redacted)
        self.assertEqual(rec.finding_id, finding.id)
        self.assertEqual(rec.engagement, "target")
        self.assertEqual(rec.classification, "observed")
        self.assertEqual(rec.provenance, "http-capture")
        blob = ws.evidence_dir / rec.blob_path
        self.assertTrue(blob.exists())
        self.assertEqual(blob.read_bytes(), b"Authorization: Bearer <redacted>\nHTTP 200")
        self.assertEqual(os.stat(blob).st_mode & 0o777, 0o444)
        manifest = (ws.evidence_dir / "evidence.jsonl").read_text().strip().splitlines()
        self.assertEqual(len(manifest), 1)
        entry = json.loads(manifest[0])
        self.assertEqual(entry["evidence_id"], rec.id)
        self.assertEqual(entry["sha256"], rec.sha256)
        loaded, data = svc.get(rec.id)
        self.assertEqual(loaded.sha256, rec.sha256)
        self.assertEqual(data, blob.read_bytes())
        self.assertTrue(svc.verify()["ok"])

    def test_duplicate_store_is_idempotent(self):
        ws, _, finding, _ = make_env()
        svc = EvidenceService(ws)
        kwargs = dict(finding_id=finding.id, kind="note", title="proof", provenance="manual")
        first = svc.store("same body", **kwargs)
        second = svc.store("same body", **kwargs)
        self.assertEqual(first.id, second.id)
        lines = (ws.evidence_dir / "evidence.jsonl").read_text().strip().splitlines()
        self.assertEqual(len(lines), 1)

    def test_ownership_requires_existing_finding_and_matching_engagement(self):
        ws, store, _, _ = make_env()
        svc = EvidenceService(ws)
        with self.assertRaises(EvidenceOwnershipError):
            svc.store("x", finding_id="vh-missing")
        with self.assertRaises(EvidenceOwnershipError):
            svc.store("x", finding_id="vh-missing", engagement="other-target")
        with self.assertRaises(EvidenceOwnershipError):
            svc.store("x", finding_id="", require_finding=True)

    def test_ownership_validates_task_when_supplied(self):
        ws, store, finding, _ = make_env()
        svc = EvidenceService(ws)
        with self.assertRaises(EvidenceOwnershipError):
            svc.store("x", finding_id=finding.id, task_id="missing-task")
        store.save_plan(
            [
                PlanTask(
                    id="t-1",
                    phase="recon",
                    module="http",
                    agent="worker",
                    description="test",
                )
            ]
        )
        rec = svc.store("x", finding_id=finding.id, task_id="t-1")
        self.assertEqual(rec.task_id, "t-1")

    def test_legacy_unlinked_store_remains_supported(self):
        ws, _, _, _ = make_env()
        rec = EvidenceService(ws).store("legacy", finding_id="not-yet-created", require_finding=False)
        self.assertEqual(rec.finding_id, "not-yet-created")

    def test_invalid_classification_rejected(self):
        ws, _, finding, _ = make_env()
        with self.assertRaises(EvidenceError):
            EvidenceService(ws).store("x", finding_id=finding.id, classification="rumour")

    def test_tampered_blob_detected(self):
        ws, _, finding, _ = make_env()
        svc = EvidenceService(ws)
        rec = svc.store("original", finding_id=finding.id)
        blob = ws.evidence_dir / rec.blob_path
        os.chmod(blob, 0o644)
        blob.write_bytes(b"tampered")
        with self.assertRaises(EvidenceIntegrityError):
            svc.load_record(rec.id)
        report = svc.verify()
        self.assertFalse(report["ok"])
        self.assertTrue(any(p["code"] == "evidence_integrity_error" for p in report["problems"]))

    def test_tampered_record_detected(self):
        ws, _, finding, _ = make_env()
        svc = EvidenceService(ws)
        rec = svc.store("original", finding_id=finding.id)
        record_path = ws.evidence_dir / rec.record_path
        raw = json.loads(record_path.read_text())
        raw["classification"] = "hypothesis"
        os.chmod(record_path, 0o644)
        record_path.write_text(json.dumps(raw))
        with self.assertRaises(EvidenceIntegrityError):
            svc.load_record(rec.id)
        self.assertFalse(svc.verify()["ok"])

    def test_concurrent_stores_append_without_loss(self):
        ws, _, finding, _ = make_env()
        svc = EvidenceService(ws)
        errors = []

        def worker(i):
            try:
                svc.store(f"payload-{i}", finding_id=finding.id, title=f"t-{i}")
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        lines = (ws.evidence_dir / "evidence.jsonl").read_text().strip().splitlines()
        self.assertEqual(len(lines), 20)
        self.assertEqual(len(svc.list_records(finding_id=finding.id)), 20)
        self.assertTrue(svc.verify()["ok"])


class EvidenceFindingIntegrationTests(unittest.TestCase):
    def test_attach_persists_and_verifies_evidence(self):
        ws, store, finding, _ = make_env()
        svc = EvidenceService(ws)
        ev = Evidence(
            kind="http",
            title="Capture",
            request="GET /q?token=secretvalue123 HTTP/1.1",
            response="HTTP/1.1 200 OK",
            provenance="http-capture",
        )
        finding.evidence.append(ev)
        store.replace_finding(finding)
        svc.attach_to_finding(finding, agent="worker")
        store.replace_finding(finding)
        loaded = store.get_finding(finding.id)
        self.assertEqual(len(loaded.evidence), 1)
        persisted = loaded.evidence[0]
        self.assertTrue(persisted.id.startswith("ev-"))
        self.assertEqual(len(persisted.sha256), 64)
        self.assertTrue(persisted.path.startswith("evidence/blobs/"))
        self.assertEqual(persisted.finding_id, finding.id)
        self.assertEqual(persisted.provenance, "http-capture")
        self.assertEqual(svc.verify_finding(loaded), [])
        self.assertTrue(svc.verify()["ok"])

    def test_attach_idempotent(self):
        ws, store, finding, _ = make_env()
        svc = EvidenceService(ws)
        finding.evidence.append(Evidence(kind="note", notes="one"))
        store.replace_finding(finding)
        svc.attach_to_finding(finding)
        store.replace_finding(finding)
        svc.attach_to_finding(finding)
        store.replace_finding(finding)
        loaded = store.get_finding(finding.id)
        self.assertEqual(len(loaded.evidence), 1)
        self.assertEqual(len(svc.list_records(finding.id)), 1)

    def test_cross_finding_evidence_reuse_rejected(self):
        ws, store, finding, _ = make_env()
        other = Finding(id="vh-finding-2", title="Other", asset="example.com", endpoint="https://example.com/x")
        store.add_findings([other])
        svc = EvidenceService(ws)
        ev = Evidence(kind="note", notes="belongs to one")
        finding.evidence.append(ev)
        store.replace_finding(finding)
        svc.attach_to_finding(finding)
        store.replace_finding(finding)
        persisted = store.get_finding(finding.id).evidence[0]
        with self.assertRaises(EvidenceOwnershipError):
            svc.persist_evidence(other.id, persisted)

    def test_verify_finding_detects_unarchived_evidence(self):
        ws, _, finding, _ = make_env()
        finding.evidence.append(Evidence(kind="note", notes="inline only"))
        problems = EvidenceService(ws).verify_finding(finding)
        self.assertEqual(problems[0]["code"], "evidence_unarchived")


if __name__ == "__main__":
    unittest.main()
