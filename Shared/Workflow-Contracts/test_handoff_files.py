#!/usr/bin/env python3
"""Ordinary handoffs: the checker opens the files instead of trusting the receipt."""
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import validate_handoff as vh


class TestHandoffFiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.wav = self.root / "song_v02.wav"
        self.wav.write_bytes(b"synthetic audio v02")
        self.lyrics = self.root / "Lyrics.md"
        self.write_lyrics()
        self.receipt = dict(
            task_id="T-1", song_id="CAT-101", sender="Dre", receiver="Simone", status="COMPLETE",
            timestamp="2026-12-28T12:00:00-08:00", timezone="America/Los_Angeles",
            source_refs=[self.ref(self.wav)], output_refs=[self.ref(self.wav), self.ref(self.lyrics)],
            checks_performed=["hashes recomputed"], next_step="File", deliverable="Pair", missing_inputs=[],
            blockers=[], action="internal_handoff", approval=dict(required=False, gate=None, status="NOT_REQUIRED"),
            acknowledgment=dict(state="ACCEPTED", by="Simone"))

    def sha(self, path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def ref(self, path, version="v02"):
        return dict(path=str(path), version=version, sha256=self.sha(path))

    def write_lyrics(self, song="CAT-101", version="v02", source=None):
        self.lyrics.write_text(f"# T\n\n- song_id: {song}\n- source_version: {version}\n"
                               f"- source_sha256: {source or self.sha(self.wav)}\n\n[00:01.00] line\n")

    def check(self, **kwargs):
        kwargs.setdefault("allowed_root", self.root)
        return vh.validate_handoff(self.receipt, **kwargs)

    def refresh(self):
        self.receipt["output_refs"][1] = self.ref(self.lyrics)

    def assertRejected(self, text, **kwargs):
        ok, errs = self.check(**kwargs)
        self.assertFalse(ok)
        self.assertTrue(any(text in e for e in errs), errs)

    def test_matching_files_pass(self):
        self.assertEqual(self.check(), (True, []))
        self.assertEqual(self.check(expected_song_id="CAT-101", expected_version="v02",
                                    expected_audio_sha256=self.sha(self.wav)), (True, []))

    def test_missing_folder_or_linked_file(self):
        self.wav.unlink()
        self.assertRejected("not found")
        self.wav.mkdir()
        self.assertRejected("not found")
        self.wav.rmdir()
        real = self.root / "real.wav"
        real.write_bytes(b"synthetic audio v02")
        try:
            self.wav.symlink_to(real)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            # Windows can deny file symlink creation. Exercise the leaf check
            # with a narrow mock. The parent-link test uses a real junction there.
            self.wav.write_bytes(real.read_bytes())
            is_symlink = type(self.wav).is_symlink
            with patch.object(type(self.wav), "is_symlink", lambda path: path == self.wav or is_symlink(path)):
                self.assertRejected("not found")
        else:
            self.assertRejected("not found")

    def test_changed_file(self):
        self.wav.write_bytes(b"synthetic audio v02 changed")
        self.assertRejected("does not match its recorded SHA-256")

    def test_changed_source_file(self):
        source = self.root / "source.wav"
        source.write_bytes(b"original")
        self.receipt["source_refs"].append(self.ref(source))
        source.write_bytes(b"other")
        self.assertRejected("source_refs[1]")

    def test_wrong_song(self):
        self.receipt["song_id"] = "CAT-999"
        self.assertRejected("different song")
        self.receipt["song_id"] = "CAT-101"
        self.write_lyrics(song="CAT-102")
        self.refresh()
        self.assertRejected("different song")

    def test_wrong_song_in_path_or_json(self):
        folder = self.root / "CAT-102_Orbit"
        folder.mkdir()
        other = folder / "x.wav"
        other.write_bytes(b"orbit")
        self.receipt["output_refs"] = [self.ref(other)]
        self.assertRejected("different song")
        batch = self.root / "campaign_batch.json"
        batch.write_text(json.dumps(dict(song_id="CAT-102", posts=[])))
        self.receipt["output_refs"] = [self.ref(batch)]
        self.assertRejected("different song")

    def test_wrong_version(self):
        self.write_lyrics(version="v01")
        self.refresh()
        self.assertRejected("different version")
        self.write_lyrics()
        self.refresh()
        old = self.root / "song_v01.wav"
        old.write_bytes(b"old")
        self.receipt["output_refs"][0] = self.ref(old)  # says v02, file is v01
        self.assertRejected("different version")

    def test_lyrics_made_from_other_audio(self):
        self.write_lyrics(source="b" * 64)
        self.refresh()
        self.assertRejected("different audio")

    def test_source_audio_does_not_satisfy_assigned_output(self):
        wrong = self.root / "wrong.wav"
        wrong.write_bytes(b"different synthetic output")
        self.receipt["output_refs"][0] = self.ref(wrong)
        self.assertRejected("assigned audio", expected_audio_sha256=self.sha(self.wav))

    def test_every_output_wav_must_match_assigned_audio(self):
        other = self.root / "extra.wav"
        other.write_bytes(b"different synthetic output")
        self.receipt["output_refs"] = [self.ref(self.wav), self.ref(other)]
        self.assertRejected("assigned audio", expected_audio_sha256=self.sha(self.wav))

    def test_output_lyrics_must_match_output_audio(self):
        other = self.root / "render.wav"
        other.write_bytes(b"different synthetic output")
        self.receipt["output_refs"][0] = self.ref(other)
        self.assertRejected("different audio")
        self.write_lyrics(source=self.sha(other))
        self.refresh()
        self.assertEqual(self.check(), (True, []))

    def test_lyrics_only_can_match_assigned_source_audio(self):
        self.receipt["output_refs"] = [self.ref(self.lyrics)]
        self.assertEqual(self.check(expected_audio_sha256=self.sha(self.wav)), (True, []))
        self.assertRejected("assigned audio", expected_audio_sha256="f" * 64)

    def test_accepted_and_complete_require_outputs(self):
        self.receipt["output_refs"] = []
        for status in ("READY FOR REVIEW", "COMPLETE"):
            with self.subTest(status=status):
                self.receipt["status"] = status
                self.assertRejected("versioned output")

    def test_zero_byte_output_rejected_even_when_hash_matches(self):
        empty = self.root / "empty.txt"
        empty.write_bytes(b"")
        self.receipt["output_refs"] = [self.ref(empty)]
        self.assertRejected("empty output")

    def test_json_embedded_version_must_match_output_reference(self):
        report = self.root / "report.json"
        report.write_text(json.dumps({"song_id": "CAT-101", "version": "v01"}))
        self.receipt["output_refs"] = [self.ref(report, "v02")]
        self.assertRejected("different version", expected_version="v02")
        report.write_text(json.dumps({"song_id": "CAT-101", "version": "v02"}))
        self.receipt["output_refs"] = [self.ref(report, "v02")]
        self.assertTrue(self.check(expected_version="v02")[0])

    def test_duplicate_output_path(self):
        self.receipt["output_refs"].append(self.ref(self.wav))
        self.assertRejected("duplicate output path")

    def test_expected_version_applies_to_json_output(self):
        report = self.root / "report.json"
        report.write_text('{"song_id": "CAT-101"}', encoding="utf-8")
        self.receipt["output_refs"] = [self.ref(report, "v01")]
        self.assertRejected("assigned version", expected_version="v02")

    def outside_fixture(self):
        # Use a local fixture for out-of-root checks on every platform.
        outside = self.root / "outside.txt"
        outside.write_bytes(b"synthetic fixture")
        assigned = self.root / "assigned"
        assigned.mkdir()
        self.receipt["source_refs"] = []
        self.receipt["output_refs"] = [self.ref(outside)]
        return assigned, outside

    def test_rejects_absolute_file_outside_root(self):
        assigned, _ = self.outside_fixture()
        self.assertRejected("outside the allowed root", allowed_root=assigned)

    def test_rejects_dot_dot_path_outside_root(self):
        assigned, outside = self.outside_fixture()
        path = Path("..") / outside.name
        self.receipt["output_refs"][0]["path"] = str(path)
        original = Path.cwd()
        try:
            os.chdir(assigned)
            self.assertRejected("outside the allowed root", allowed_root=assigned)
        finally:
            os.chdir(original)

    def test_rejects_file_under_parent_link_outside_root(self):
        assigned, outside = self.outside_fixture()
        other = outside.parent / "other"
        other.mkdir()
        outside.rename(other / outside.name)
        link = assigned / "linked"
        try:
            link.symlink_to(other, target_is_directory=True)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            import _winapi
            _winapi.CreateJunction(str(other), str(link))
            self.assertTrue(link.is_junction())
        self.receipt["output_refs"][0]["path"] = str(link / outside.name)
        self.assertRejected("outside the allowed root", allowed_root=assigned)

    def test_accepts_file_in_root_subfolder(self):
        folder = self.root / "nested"
        folder.mkdir()
        nested = folder / self.wav.name
        nested.write_bytes(self.wav.read_bytes())
        self.receipt["output_refs"][0] = self.ref(nested)
        self.assertEqual(self.check(expected_audio_sha256=self.sha(self.wav)), (True, []))

    def test_file_checks_require_allowed_root(self):
        self.assertRejected("allowed root is required", allowed_root=None)
        self.receipt.update(status="READY FOR REVIEW", acknowledgment=dict(state="PENDING"))
        self.assertRejected("allowed root is required", check_files=True, allowed_root=None)
        self.assertRejected("allowed root is required", expected_version="v02", allowed_root=None)

    def test_lyrics_header_must_be_present_once(self):
        text = self.lyrics.read_text()
        for changed in (text.replace("- song_id: CAT-101\n", ""), text + "- song_id: CAT-102\n"):
            self.lyrics.write_text(changed)
            self.refresh()
            self.assertRejected("different song")
        self.lyrics.write_bytes(b"\xff\xfe")
        self.refresh()
        self.assertRejected("different song")

    def test_receivers_own_assignment(self):
        self.receipt["output_refs"] = [self.ref(self.wav)]
        self.assertTrue(self.check()[0])  # plain audio carries no song number
        self.assertRejected("assigned song", expected_song_id="CAT-102")
        self.assertRejected("assigned version", expected_version="v03")
        self.assertRejected("assigned audio", expected_audio_sha256="c" * 64)

    def test_accepting_unfinished_status_still_checks_files(self):
        self.receipt["status"] = "READY FOR REVIEW"
        self.assertTrue(self.check()[0])
        self.wav.unlink()
        self.assertRejected("not found")

    def test_pending_blocked_and_rejected(self):
        self.wav.unlink()
        self.receipt.update(status="READY FOR REVIEW", acknowledgment=dict(state="PENDING"))
        self.assertTrue(self.check()[0])  # shape only until someone receives it
        self.assertRejected("not found", check_files=True)
        for change in (dict(status="BLOCKED"), dict(acknowledgment=dict(state="REJECTED", by="Simone", reason="missing"))):
            receipt = {**self.receipt, **change}
            self.assertFalse(vh.files_expected(receipt))
        self.assertTrue(vh.files_expected(self.receipt))

    def test_malformed_references(self):
        for bad in (None, "x", {}, dict(path=1, version="v02", sha256="a" * 64), dict(path="\0", version="v02", sha256="a" * 64)):
            for field in ("source_refs", "output_refs"):
                receipt = copy.deepcopy(self.receipt)
                receipt[field] = [bad]
                self.assertFalse(vh.validate_handoff(receipt, allowed_root=self.root)[0], (field, bad))

    def test_command_line_opens_files(self):
        path = self.root / "receipt.json"
        def run(*args, with_root=True):
            path.write_text(json.dumps(self.receipt))
            if with_root:
                args = ("--allowed-root", str(self.root), *args)
            return subprocess.run([sys.executable, "-B", str(HERE / "validate_handoff.py"), str(path), *args],
                                  capture_output=True, text=True, cwd=self.root)
        self.receipt.update(status="READY FOR REVIEW", acknowledgment=dict(state="PENDING"))
        self.assertEqual(run("--song-id", "CAT-101", "--version", "v02").returncode, 0)
        self.assertEqual(run("--song-id", "CAT-102").returncode, 1)
        result = run("--song-id", "CAT-101", with_root=False)
        self.assertEqual(result.returncode, 1)
        self.assertIn("allowed root is required", result.stdout)
        wrong = self.root / "wrong.wav"
        wrong.write_bytes(b"wrong output")
        self.receipt["output_refs"] = [self.ref(wrong), self.ref(self.lyrics)]
        result = run("--audio-sha256", self.sha(self.wav))
        self.assertEqual(result.returncode, 1)
        self.assertIn("assigned audio", result.stdout)
        self.receipt["output_refs"] = [dict(path=os.path.basename(self.wav), version="v02", sha256=self.sha(self.wav))]
        self.assertEqual(run().returncode, 0)  # relative to the working folder
        self.wav.write_bytes(b"changed")
        result = run()
        self.assertEqual(result.returncode, 1)
        self.assertIn("SHA-256", result.stdout)


if __name__ == "__main__":
    unittest.main()
