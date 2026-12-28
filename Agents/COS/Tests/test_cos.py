#!/usr/bin/env python3
"""Independent unit & regression tests for COS."""
import json
import subprocess
import sys
import tempfile
import unittest
import wave
import struct
import math
from pathlib import Path

COS_TOOLS = Path(__file__).resolve().parents[1] / "Tools"
sys.path.insert(0, str(COS_TOOLS))
import onboarding_check
import audio_meta_audit
import daily_report_builder

def make_test_wav(path: Path, duration_sec: float = 0.5, sr: int = 44100):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        frames = bytearray()
        for i in range(int(sr * duration_sec)):
            val = int(16000 * math.sin(2 * math.pi * 440 * i / sr))
            frames.extend(struct.pack("<hh", val, val))
        w.writeframes(bytes(frames))

class TestCOS(unittest.TestCase):
    def test_onboarding_reports_unconnected_without_secrets(self):
        report = onboarding_check.check_accounts({})
        self.assertEqual(len(report["accounts"]), 6)
        self.assertFalse(report["all_connected"])
        self.assertEqual(report["secrets_detected"], [])
        self.assertTrue(all(a["status"] == "NOT_CONNECTED" for a in report["accounts"]))

    def test_onboarding_detects_forbidden_secret_keys(self):
        bad_state = {"connections": {"TikTok": {"status": "CONNECTED_READ_ONLY", "password": "oops", "artist_account_confirmed": "Nikó"}}}
        report = onboarding_check.check_accounts(bad_state)
        self.assertTrue(len(report["secrets_detected"]) > 0)

    def test_onboarding_requires_niko_confirmation(self):
        state = {"connections": {"YouTube": {"status": "CONNECTED_READ_ONLY", "artist_account_confirmed": "WrongChannel"}}}
        report = onboarding_check.check_accounts(state)
        yt = [a for a in report["accounts"] if a["platform"] == "YouTube"][0]
        self.assertEqual(yt["status"], "PERMISSION_GAP")

    def test_verify_single_lyrics_rejects_duplicates(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "Lyrics.md").write_text("# Lyrics\nsong_id: CAT-099\nsource_version: v01\n[00:00.00] Test line\n", encoding="utf-8")
            (d / "Lyrics_copy.md").write_text("# Duplicate", encoding="utf-8")
            res = audio_meta_audit.verify_single_lyrics(d, "CAT-099")
            self.assertEqual(res["status"], "DUPLICATE_ERROR")
            self.assertEqual(res["count"], 2)

    def test_verify_single_lyrics_and_wav_audit(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            wav_p = d / "test.wav"
            lyr_p = d / "Lyrics.md"
            make_test_wav(wav_p)
            lyr_p.write_text("# Lyrics\nsong_id: CAT-099\nsource_version: v01\n[00:00.00] Test line [UNCERTAIN]\n", encoding="utf-8")
            a = audio_meta_audit.audit_wav(wav_p)
            self.assertEqual(a["sample_rate_hz"], 44100)
            self.assertEqual(a["channels"], 2)
            self.assertTrue(a["loudness"]["measured"])
            l = audio_meta_audit.verify_single_lyrics(lyr_p, "CAT-099")
            self.assertEqual(l["status"], "VERIFIED")
            self.assertFalse(l["generated_duplicate"])
            self.assertEqual(l["uncertain_flag_count"], 1)

    def test_daily_report_no_hit_scoring(self):
        report = daily_report_builder.build_report({
            "tasks": [{"agent": "Dre", "task_id": "T-1", "status": "BLOCKED", "blocker_reason": "Awaiting G2"}],
            "visibility_gaps": ["Local D:\\ drive inaccessible"],
            "owner_decisions_pending": ["Listen to v02 candidate"],
        })
        self.assertIn("Hit scoring performed: **NO**", report)
        self.assertIn("Awaiting G2", report)
        self.assertIn("Visibility Gaps", report)

    def test_duplicate_lyrics_caught_when_given_one_file(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "Lyrics.md").write_text("CAT-099", encoding="utf-8")
            (d / "Lyrics_copy.md").write_text("copy", encoding="utf-8")
            self.assertEqual(audio_meta_audit.verify_single_lyrics(d / "Lyrics.md", "CAT-099")["status"], "DUPLICATE_ERROR")

if __name__ == "__main__":
    unittest.main(verbosity=2)
