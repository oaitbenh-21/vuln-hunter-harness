"""Storage tests: atomic writes, transactional transitions, evidence manifest, snapshot."""

from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.config import Workspace, load_config  # noqa: E402
from vulnhunter.models import Finding  # noqa: E402
from vulnhunter.storage import Store  # noqa: E402


def make_store():
    tmp = tempfile.mkdtemp()
    ws = Workspace(root=tmp, config=load_config(), target="target").ensure()
    return Store(ws), tmp


class AtomicWriteTests(unittest.TestCase):
    def test_atomic_write_leaves_no_temp_files(self):
        store, tmp = make_store()
        store.write_json("foo.json", {"a": 1})
        self.assertEqual(list(pathlib.Path(tmp).rglob("*.tmp")), [])

    def test_atomic_write_content_correct(self):
        store, tmp = make_store()
        store.write_json("foo.json", {"a": 1})
        self.assertEqual(store.read_json("foo.json"), {"a": 1})


class TransactionTests(unittest.TestCase):
    def test_concurrent_mark_module_no_lost_update(self):
        store, _ = make_store()
        threads = [threading.Thread(target=store.mark_module, args=(f"m{i}", "done")) for i in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        modules = store.load_state().get("modules", {})
        self.assertEqual(len(modules), 20)
        self.assertTrue(all(f"m{i}" in modules for i in range(20)))

    def test_concurrent_add_findings_no_loss(self):
        store, _ = make_store()
        findings = [Finding(id=f"vh-test-{i}", title=f"Finding {i}") for i in range(50)]
        threads = [threading.Thread(target=store.add_findings, args=([f],)) for f in findings]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(store.load_findings()), 50)


class EvidenceManifestTests(unittest.TestCase):
    def test_evidence_is_append_only(self):
        store, tmp = make_store()
        store.save_evidence_file("vh-1", "req.txt", "GET / HTTP/1.1")
        store.save_evidence_file("vh-1", "resp.txt", "HTTP/1.1 200 OK")
        manifest = pathlib.Path(tmp) / "results" / "target" / "evidence" / "evidence.jsonl"
        lines = manifest.read_text().strip().splitlines()
        self.assertEqual(len(lines), 2)
        entries = [json.loads(line) for line in lines]
        self.assertEqual([e["name"] for e in entries], ["req.txt", "resp.txt"])


class SnapshotTests(unittest.TestCase):
    def test_snapshot_is_consistent(self):
        store, _ = make_store()
        store.add_findings([Finding(id="vh-1", title="A", severity="high")])
        snap = store.snapshot()
        self.assertEqual(snap["target"], "target")
        self.assertEqual(snap["findings"], 1)
        self.assertEqual(snap["findings_by_severity"].get("high"), 1)
        self.assertIn("tasks", snap)
        self.assertIn("updated_at", snap)


if __name__ == "__main__":
    unittest.main()
