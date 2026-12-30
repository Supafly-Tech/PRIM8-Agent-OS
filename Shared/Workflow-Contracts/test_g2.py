"""Synthetic G2 contract tests. No account or runtime identity is authenticated."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import integration_test as pipeline

cm, meg, vh = pipeline.cm, pipeline.meg, pipeline.vh


class TestG2(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.master = self.root / "test.wav"
        pipeline.make_wav(self.master)
        self.lyrics = self.root / "Lyrics.md"
        self.lyrics.write_text("song_id: CAT-001\nsource_version: v01\n[00:00.00] Fixture\n")
        self.ledger = dict(next_cat_num=1, songs={}, filed_assets=[], seen_task_ids=[])
        intake = cm.intake_song(self.ledger, "INTAKE", "Signal", self.master, self.root / "catalog")
        self.folder = Path(intake["folder"])
        self.exported = self.root / "export/test_OFFICIAL_v01.wav"
        self.filed = self.folder / "Audio/Masters" / self.exported.name
        self.filed_lyrics = self.folder / "Song Assets/Lyrics.md"
        self.decision = dict(required=True, gate="G2", status="APPROVED", approved_by="Jacob",
                             approved_song_id="CAT-001", approved_version="v01",
                             approved_scope="official master export & internal filing",
                             approved_operations={"Dre": "export_master", "Simone": "file_master"},
                             approved_asset_path=str(self.master), approved_sha256=cm.sha256_file(self.master),
                             approved_lyrics_path=str(self.lyrics), approved_lyrics_sha256=cm.sha256_file(self.lyrics),
                             approved_export_destination=str(self.exported),
                             approved_master_destination=str(self.filed),
                             approved_lyrics_destination=str(self.filed_lyrics))
        self.approval = deepcopy(self.decision)

    def synthetic(self):
        return patch.object(vh.owner_gate, "authenticated_decision", return_value=self.decision)

    def export(self):
        return meg.export_official_master(self.master, self.exported.parent, "v01", self.approval,
                                          song_id="CAT-001", lyrics_md=self.lyrics)

    def file(self):
        return cm.file_approved_outputs(self.ledger, "CAT-001", self.exported, self.lyrics, self.approval)

    def receipt(self):
        def ref(path):
            return dict(path=str(path), sha256=cm.sha256_file(path), version="v01")
        receipt = json.loads(Path(vh.__file__).with_name("handoff_receipt_template.json").read_text())
        receipt.update(task_id="TASK-FILE", sender="Simone", receiver="Dre", song_id="CAT-001",
                       action="file_master", status="COMPLETE", approval=self.approval,
                       destination=str(self.filed), acknowledgment=dict(state="ACCEPTED", by="Dre"),
                       source_refs=[ref(self.exported), ref(self.lyrics)],
                       output_refs=[ref(self.filed), ref(self.filed_lyrics)])
        return receipt

    def test_no_runtime(self):
        self.assertFalse(self.export()["exported"])
        self.assertFalse(self.exported.parent.exists())
        with self.synthetic():
            self.assertTrue(self.export()["exported"])
        self.assertEqual(self.file()["status"], "BLOCKED")
        self.assertFalse(self.filed.exists())

    def test_changed_lyrics_before_export(self):
        with self.synthetic():
            self.lyrics.write_text("changed")
            self.assertFalse(self.export()["exported"])
            self.assertFalse(self.exported.exists())

    def test_changed_sources_and_destinations(self):
        with self.synthetic():
            self.assertTrue(self.export()["exported"])
            for path in (self.exported, self.lyrics):
                original = path.read_bytes()
                path.write_bytes(original + b"changed")
                self.assertEqual(self.file()["status"], "BLOCKED")
                path.write_bytes(original)
            self.ledger["songs"]["CAT-001"]["folder"] = str(self.root / "other")
            self.assertEqual(self.file()["status"], "BLOCKED")
            self.assertFalse(self.filed.exists())

    def test_changed_decision(self):
        with self.synthetic():
            for field in ("approved_scope", "approved_song_id", "approved_version", "approved_sha256",
                          "approved_lyrics_sha256", "approved_lyrics_destination", "approved_master_destination",
                          "approved_export_destination", "approved_operations", "status"):
                with self.subTest(field=field):
                    self.approval = dict(self.decision, **{field: "PENDING" if field == "status" else "changed"})
                    self.assertFalse(self.export()["exported"])
            self.assertFalse(self.exported.exists())

    def test_replay_and_receipt(self):
        with self.synthetic():
            self.assertTrue(self.export()["exported"])
            self.assertEqual(self.file()["status"], "ACCEPTED")
            self.assertEqual(self.file()["status"], "IDEMPOTENT_SKIP")
            self.assertEqual(len(self.ledger["filed_assets"]), 1)
            receipt = self.receipt()
            self.assertTrue(vh.validate_handoff(receipt)[0])
            self.assertFalse(vh.validate_handoff(receipt, {"TASK-FILE"})[0])
            for change in (dict(receiver="COS", acknowledgment=dict(state="ACCEPTED", by="COS")),
                           dict(acknowledgment=dict(state="ACCEPTED", by="Simone")),
                           dict(approval=dict(self.approval, status="PENDING")),
                           dict(output_refs=receipt["output_refs"][:1]), dict(action="export_master"),
                           dict(destination="elsewhere")):
                self.assertFalse(vh.validate_handoff(dict(receipt, **change))[0])
            for path in (self.filed, self.filed_lyrics):
                original = path.read_bytes()
                path.write_bytes(b"changed")
                self.assertFalse(vh.validate_handoff(receipt)[0])
                path.write_bytes(original)
        self.assertFalse(vh.validate_handoff(receipt)[0])


    def test_redirected_export_destination(self):
        with self.synthetic():
            other = self.root / "other"
            other.mkdir()
            self.exported.parent.symlink_to(other, target_is_directory=True)
            self.assertFalse(self.export()["exported"])
            self.assertEqual(list(other.iterdir()), [])

    def test_replay_cannot_restore_missing_filing(self):
        with self.synthetic():
            self.assertTrue(self.export()["exported"])
            self.assertEqual(self.file()["status"], "ACCEPTED")
            self.filed.rename(self.root / "moved.wav")
            self.assertEqual(self.file()["status"], "BLOCKED")
            self.assertFalse(self.filed.exists())

    def test_export_replay_preserves_existing_file(self):
        with self.synthetic():
            self.assertTrue(self.export()["exported"])
            before = self.exported.stat()
            self.assertTrue(self.export()["exported"])
            self.assertEqual(self.exported.stat().st_ino, before.st_ino)
            self.assertEqual(self.exported.stat().st_mtime_ns, before.st_mtime_ns)

    def test_matching_but_disallowed_scope_or_role(self):
        for key, value in (("approved_operations", {"Dre": "file_master", "Simone": "export_master"}),
                           ("approved_scope", "publish"), ("status", "PENDING")):
            with self.subTest(key=key):
                decision = dict(self.decision, **{key: value})
                self.approval = deepcopy(decision)
                with patch.object(vh.owner_gate, "authenticated_decision", return_value=decision):
                    self.assertFalse(self.export()["exported"])


if __name__ == "__main__":
    unittest.main()
