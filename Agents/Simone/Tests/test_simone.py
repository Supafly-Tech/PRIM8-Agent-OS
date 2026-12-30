#!/usr/bin/env python3
"""Independent unit & regression tests for Simone."""
import sys
import tempfile
import unittest
from unittest.mock import patch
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

    def test_system_files_do_not_block_intake(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            src = d / "demo.wav"
            src.write_bytes(b"AUDIO")
            catalog = d / "Catalog"
            catalog.mkdir()
            for name in (".DS_Store", "desktop.ini", "Thumbs.db"):
                (catalog / name).write_bytes(b"x")
            ledger = {"next_cat_num": 1, "songs": {}, "seen_task_ids": [], "filed_assets": []}
            self.assertEqual(cm.intake_song(ledger, "T-1", "Song", src, catalog)["status"], "OK")
            (catalog / "stray.wav").write_bytes(b"x")
            self.assertEqual(cm.intake_song(ledger, "T-2", "Other", src, catalog)["status"], "BLOCKED")

    def test_rename_protection_blocks_nonempty_dir(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td) / "ExistingSong"
            folder.mkdir()
            (folder / "master.wav").write_bytes(b"audio")
            blocked = cm.safe_rename_check(folder, "RenamedSong", owner_approved=False)
            self.assertFalse(blocked["allowed"])
            self.assertEqual(blocked["status"], "APPROVAL_REQUIRED")
            allowed = cm.safe_rename_check(folder, "RenamedSong", owner_approved=True)
            self.assertFalse(allowed["allowed"])  # an argument cannot authorize a rename

    @patch("owner_gate.g2_authorized", return_value=True)  # isolate synthetic file handling
    def test_filing_enforces_gate_g2_and_readback(self, _synthetic_gate):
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

    @patch("owner_gate.g2_authorized", return_value=True)  # isolate synthetic file handling
    def test_filing_never_replaces_different_lyrics(self, _synthetic_gate):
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

    def intake_titles(self, *titles):
        """Intake each title with its own audio bytes, so only the title can match."""
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            ledger = {"next_cat_num": 1, "songs": {}, "seen_task_ids": [], "filed_assets": []}
            results = []
            for i, title in enumerate(titles):
                src = d / f"src_{i}.wav"
                src.write_bytes(f"AUDIO_{i}".encode())
                results.append(cm.intake_song(ledger, f"T-{i}", title, src, d / "Catalog"))
            return results

    def test_intake_skips_retired_ids(self):
        results = self.intake_titles(*[f"Song {n}" for n in range(1, 13)])
        self.assertEqual(
            [r["song_id"] for r in results],
            [f"CAT-{n:03d}" for n in (1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 13, 14)],
        )

    def test_symbol_only_titles_are_not_duplicates(self):
        # The last two differ only by the symbol before an invisible emoji variation selector.
        results = self.intake_titles("???", "$$$", "\u2764\ufe0f", "\u26a0\ufe0f")
        self.assertEqual([r["status"] for r in results], ["OK"] * 4)

    def test_different_non_latin_titles_are_not_duplicates(self):
        # The last two differ only by a combining vowel sign.
        results = self.intake_titles("Ночь", "День", "東京", "大阪", "की", "कि")
        self.assertEqual([r["status"] for r in results], ["OK"] * 6)

    def test_same_title_variants_are_still_duplicates(self):
        for first, again in [
            ("Nikó Flow", "nikó-flow"),
            ("Nikó Flow", "  NIKÓ   FLOW!! "),
            ("Nikó Flow", "Niko\u0301 Flow"),  # decomposed accent
            ("Ночь Город", "ночь-город"),
            ("Love", "love \u2764\ufe0f"),
            ("???", " ? ? ? "),
        ]:
            with self.subTest(first=first, again=again):
                result = self.intake_titles(first, again)[1]
                self.assertEqual(result["status"], "DUPLICATE_DETECTED")
                self.assertEqual(result["match"], "title")

    def test_intake_never_replaces_a_record_when_counter_is_stale(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            old = {"song_id": "CAT-006", "title": "Old Song", "source_sha256": "0" * 64}
            ledger = {"next_cat_num": 6, "songs": {"CAT-006": dict(old)}, "seen_task_ids": [], "filed_assets": []}
            src = d / "new.wav"
            src.write_bytes(b"NEW_AUDIO")

            result = cm.intake_song(ledger, "T-1", "New Song", src, d / "Catalog")

            self.assertEqual(ledger["songs"]["CAT-006"], old)
            self.assertEqual(result["song_id"], "CAT-008")  # 006 is taken, 007 is retired
            self.assertEqual(ledger["next_cat_num"], 9)

if __name__ == "__main__":
    unittest.main(verbosity=2)
