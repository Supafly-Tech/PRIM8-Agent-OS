#!/usr/bin/env python3
"""Independent unit & regression tests for Simone."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Tools"))
import catalog_manager as cm

class TestSimone(unittest.TestCase):
    def test_intake_dedupe_and_idempotency(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            src = d / "demo.wav"
            src.write_bytes(b"FAKEWAVDATA123456")
            ledger = {"next_cat_num": 1, "songs": {}, "seen_task_ids": [], "filed_assets": []}

            r1 = cm.intake_song(ledger, "T-1", "Night Cruise", src, d / "Catalog")
            self.assertEqual(r1["status"], "OK")
            self.assertEqual(r1["song_id"], "CAT-001")

            # Repeat same task_id
            r2 = cm.intake_song(ledger, "T-1", "Night Cruise", src, d / "Catalog")
            self.assertEqual(r2["status"], "IDEMPOTENT_SKIP")

            # Different task_id, same SHA-256
            r3 = cm.intake_song(ledger, "T-2", "Different Title", src, d / "Catalog")
            self.assertEqual(r3["status"], "DUPLICATE_DETECTED")
            self.assertEqual(r3["match"], "sha256")

    def test_rename_protection_blocks_nonempty_dir(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td) / "ExistingSong"
            folder.mkdir()
            (folder / "master.wav").write_bytes(b"audio")
            blocked = cm.safe_rename_check(folder, "RenamedSong", owner_approved=False)
            self.assertFalse(blocked["allowed"])
            self.assertEqual(blocked["status"], "APPROVAL_REQUIRED")
            allowed = cm.safe_rename_check(folder, "RenamedSong", owner_approved=True)
            self.assertTrue(allowed["allowed"])

    def test_filing_enforces_gate_g2_and_readback(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            src = d / "demo.wav"
            src.write_bytes(b"SOURCE_AUDIO")
            ledger = {"next_cat_num": 1, "songs": {}, "seen_task_ids": [], "filed_assets": []}
            cm.intake_song(ledger, "T-1", "Test Track", src, d / "Catalog")

            master = d / "Test_Track_MASTER_v01.wav"
            master.write_bytes(b"MASTER_AUDIO_V1")
            lyr = d / "Lyrics.md"
            lyr.write_text("song_id: CAT-001\nsource_version: v01\n[00:00.00] Hook\n", encoding="utf-8")

            # Unapproved rejected
            res_unapproved = cm.file_approved_outputs(ledger, "CAT-001", master, lyr, {"status": "PENDING"})
            self.assertEqual(res_unapproved["status"], "BLOCKED")

            # Wrong SHA rejected (version rotation invalidation)
            res_bad_sha = cm.file_approved_outputs(ledger, "CAT-001", master, lyr, {"status": "APPROVED", "approved_by": "Jacob", "approved_sha256": "deadbeef"})
            self.assertEqual(res_bad_sha["status"], "BLOCKED")

            # Exact version approved succeeds with readback
            sha = cm.sha256_file(master)
            res_ok = cm.file_approved_outputs(ledger, "CAT-001", master, lyr, {"status": "APPROVED", "approved_by": "Jacob", "approved_sha256": sha, "approved_version": "v01"})
            self.assertEqual(res_ok["status"], "ACCEPTED")
            self.assertTrue(Path(res_ok["master_dest"]).exists())
            self.assertTrue(Path(res_ok["lyrics_dest"]).exists())

    def test_filing_never_replaces_different_lyrics(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            src = d / "demo.wav"
            src.write_bytes(b"SOURCE")
            ledger = {"next_cat_num": 1, "songs": {}, "seen_task_ids": [], "filed_assets": []}
            cm.intake_song(ledger, "T-1", "Track", src, d / "Catalog")
            master = d / "M_v01.wav"
            master.write_bytes(b"MASTER")
            lyr = d / "Lyrics.md"
            approval = {"status": "APPROVED", "approved_by": "Jacob", "approved_sha256": cm.sha256_file(master), "approved_version": "v01"}
            lyr.write_text("song_id: CAT-001\nfirst\n", encoding="utf-8")
            first = cm.file_approved_outputs(ledger, "CAT-001", master, lyr, approval)
            lyr.write_text("song_id: CAT-001\nchanged\n", encoding="utf-8")
            self.assertEqual(cm.file_approved_outputs(ledger, "CAT-001", master, lyr, approval)["status"], "BLOCKED")
            self.assertIn("first", Path(first["lyrics_dest"]).read_text(encoding="utf-8"))

if __name__ == "__main__":
    unittest.main(verbosity=2)
