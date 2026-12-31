#!/usr/bin/env python3
"""Three faults found in the team pilot: an unsaved public list, typed-in results and estimated times."""
import datetime as dt
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import validate_handoff as vh


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.wav = self.root / "song_v02.wav"
        self.wav.write_bytes(b"synthetic audio v02")
        self.sha = hashlib.sha256(self.wav.read_bytes()).hexdigest()
        ref = dict(path=str(self.wav), version="v02", sha256=self.sha)
        self.receipt = dict(
            task_id="T-1", song_id="CAT-101", sender="Simone", receiver="Shakir", status="READY FOR REVIEW",
            timestamp="2026-12-28T12:00:00-08:00", timezone="America/Los_Angeles",
            source_refs=[dict(ref)], output_refs=[dict(ref)], checks_performed=["hashes recomputed"],
            next_step="Check", deliverable="Audio", missing_inputs=[], blockers=[], action="internal_handoff",
            approval=dict(required=False, gate=None, status="NOT_REQUIRED"),
            acknowledgment=dict(state="PENDING", by=None, reason=None, timestamp=None))


class TestPublicList(Base):
    def setUp(self):
        super().setUp()
        self.receipt.update(sender="Shakir", receiver="Jacob", action="publish", destination="TikTok",
                            approval=dict(required=True, gate="G3", status="PENDING"))

    def test_missing_or_empty_list_is_rejected(self):
        for value in (None, [], "names the song", [""], ["  "], [1]):
            with self.subTest(value=value):
                receipt = dict(self.receipt)
                if value is not None:
                    receipt["public_disclosures"] = value
                ok, errs = vh.validate_handoff(receipt)
                self.assertFalse(ok)
                self.assertTrue(any("public_disclosures" in e for e in errs), errs)

    def test_saved_list_passes(self):
        self.receipt["public_disclosures"] = ["The song title Glass Harbor"]
        self.assertEqual(vh.validate_handoff(self.receipt), (True, []))

    def test_other_handoffs_need_no_list(self):
        self.receipt.update(sender="Simone", receiver="Shakir", action="internal_handoff",
                            approval=dict(required=False, gate=None, status="NOT_REQUIRED"))
        self.assertEqual(vh.validate_handoff(self.receipt), (True, []))


class TestTimesComeFromTheClock(Base):
    def ahead(self, seconds):
        return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=seconds)).isoformat()

    def test_time_ahead_of_the_clock_is_rejected(self):
        for place in ("timestamp", "acknowledgment"):
            with self.subTest(place=place):
                receipt = json.loads(json.dumps(self.receipt))
                if place == "timestamp":
                    receipt["timestamp"] = self.ahead(30)
                else:
                    receipt["acknowledgment"]["timestamp"] = self.ahead(30)
                ok, errs = vh.validate_handoff(receipt)
                self.assertFalse(ok)
                self.assertTrue(any("ahead of the computer clock" in e for e in errs), errs)

    def test_invalid_or_timezone_free_timestamps_fail(self):
        for place in ("timestamp", "acknowledgment"):
            for value in ("not a timestamp", "2099-01-01T12:00:00", "2026-12-28", ""):
                with self.subTest(place=place, value=value):
                    receipt = json.loads(json.dumps(self.receipt))
                    if place == "timestamp":
                        receipt["timestamp"] = value
                    else:
                        receipt["acknowledgment"]["timestamp"] = value
                    ok, errs = vh.validate_handoff(receipt)
                    self.assertFalse(ok, (place, value, errs))
                    self.assertTrue(any("timestamp" in e for e in errs), errs)

    def test_current_time_passes(self):
        self.receipt["timestamp"] = self.ahead(0)
        self.assertEqual(vh.validate_handoff(self.receipt), (True, []))


class TestCheckRecord(Base):
    def run_checker(self, report, *extra):
        path = self.root / "receipt.json"
        path.write_text(json.dumps(self.receipt))
        return subprocess.run(
            [sys.executable, "-B", str(HERE / "validate_handoff.py"), str(path), "--allowed-root", str(self.root),
             "--song-id", "CAT-101", "--version", "v02", "--report", str(report), *extra],
            capture_output=True, text=True, cwd=self.root)

    def test_record_holds_what_was_computed(self):
        report = self.root / "check.json"
        self.assertEqual(self.run_checker(report).returncode, 0)
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(data["result"], "PASS")
        self.assertEqual(data["task_id"], "T-1")
        self.assertEqual(data["expected"], dict(song_id="CAT-101", version="v02", audio_sha256=None))
        self.assertEqual([(f["computed"], f["match"]) for f in data["files"]], [(self.sha, True)] * 2)
        self.assertLessEqual(dt.datetime.fromisoformat(data["checked_at"]), dt.datetime.now().astimezone())

    def test_changed_file_is_recorded_as_a_failure(self):
        self.wav.write_bytes(b"changed")
        report = self.root / "check.json"
        self.assertEqual(self.run_checker(report).returncode, 1)
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(data["result"], "FAIL")
        self.assertTrue(data["errors"])
        self.assertEqual(data["files"][0]["computed"], hashlib.sha256(b"changed").hexdigest())
        self.assertFalse(data["files"][0]["match"])

    def test_report_uses_the_hashes_from_validation_not_a_second_read(self):
        # A second read can observe changed bytes after a successful validation.
        # An evidence record must describe the original check, not another check.
        path = self.root / "receipt.json"
        path.write_text(json.dumps(self.receipt))
        report = self.root / "check.json"
        args = ["validate_handoff.py", str(path), "--allowed-root", str(self.root),
                "--song-id", "CAT-101", "--version", "v02", "--report", str(report)]
        with patch.object(sys, "argv", args), patch.object(
                vh, "file_sha256", side_effect=[self.sha, self.sha, "f" * 64, "f" * 64]) as hashed:
            with self.assertRaises(SystemExit) as result:
                vh.main()
        self.assertEqual(result.exception.code, 0)
        self.assertEqual(hashed.call_count, 2)
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(data["result"], "PASS")
        self.assertEqual([(f["computed"], f["match"]) for f in data["files"]], [(self.sha, True)] * 2)

    def test_report_cannot_write_outside_assigned_root(self):
        with tempfile.TemporaryDirectory() as other:
            report = Path(other) / "unauthorized-check.json"
            result = self.run_checker(report)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(report.exists())

    def test_existing_record_is_not_replaced(self):
        report = self.root / "check.json"
        report.write_text("earlier record")
        result = self.run_checker(report)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("PASS:", result.stdout)
        self.assertEqual(report.read_text(), "earlier record")

    def test_files_outside_the_root_are_not_opened(self):
        with tempfile.TemporaryDirectory() as other:
            outside = Path(other) / "outside_v02.wav"
            outside.write_bytes(b"private")
            self.receipt["source_refs"] = [dict(path=str(outside), version="v02", sha256=self.sha)]
            report = self.root / "check.json"
            self.assertEqual(self.run_checker(report).returncode, 1)
            entry = json.loads(report.read_text(encoding="utf-8"))["files"][0]
            self.assertIsNone(entry["computed"])
            self.assertFalse(entry["match"])


if __name__ == "__main__":
    unittest.main()
