#!/usr/bin/env python3
"""Independent unit & regression tests for COS."""
import hashlib
import json
import shutil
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

def make_float_wav(path: Path, duration_sec: float = 0.5, sr: int = 44100):
    """32-bit IEEE float stereo WAV, which Python's wave module cannot read."""
    frames = bytearray()
    for i in range(int(sr * duration_sec)):
        val = 0.5 * math.sin(2 * math.pi * 440 * i / sr)
        frames.extend(struct.pack("<ff", val, val))
    fmt = struct.pack("<HHIIHH", 3, 2, sr, sr * 8, 8, 32)
    body = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(frames)) + bytes(frames)
    path.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)

def write_lyrics(audio: Path):
    lyrics = audio.parent / "Lyrics.md"
    digest = hashlib.sha256(audio.read_bytes()).hexdigest()
    lyrics.write_text("# Lyrics\nsong_id: CAT-099\nsource_version: v01\n"
                      f"source_sha256: {digest}\nlyrics_status: DRAFT\n"
                      "updated_at: 2026-01-01T00:00:00Z\n[00:00.00] Test line\n", encoding="utf-8")
    return lyrics


def run_audit(audio: Path):
    lyrics = write_lyrics(audio)
    proc = subprocess.run(
        [sys.executable, str(COS_TOOLS / "audio_meta_audit.py"), "--audio", str(audio),
         "--lyrics", str(lyrics), "--song-id", "CAT-099"],
        capture_output=True, text=True
    )
    return proc.returncode, proc.stdout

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
            write_lyrics(wav_p)
            a = audio_meta_audit.audit_wav(wav_p)
            self.assertEqual(a["sample_rate_hz"], 44100)
            self.assertEqual(a["channels"], 2)
            self.assertTrue(a["loudness"]["measured"])
            l = audio_meta_audit.verify_single_lyrics(lyr_p, "CAT-099", wav_p)
            self.assertEqual(l["status"], "VERIFIED")
            self.assertFalse(l["generated_duplicate"])
            lyr_p.write_text(lyr_p.read_text().rstrip() + " [UNCERTAIN]\n")
            flagged = audio_meta_audit.verify_single_lyrics(lyr_p, "CAT-099", wav_p)
            self.assertEqual(flagged["uncertain_flag_count"], 1)
            self.assertEqual(flagged["status"], "NEEDS_FIX")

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

    def assert_audit_refuses(self, audio: Path):
        code, out = run_audit(audio)
        self.assertEqual(code, 1, out)
        report = json.loads(out)
        self.assertEqual(report["lyrics"]["status"], "NEEDS_FIX")
        self.assertIn("wav_error", report["audio"])

    def test_audit_fails_on_random_bytes_named_wav(self):
        with tempfile.TemporaryDirectory() as td:
            audio = Path(td) / "noise.wav"
            audio.write_bytes(bytes(range(256)) * 16)
            self.assert_audit_refuses(audio)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg needed to build the FLAC fixture")
    def test_audit_fails_on_other_format_renamed_to_wav(self):
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / "source.wav"
            make_test_wav(source)
            audio = Path(td) / "renamed.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(source), "-f", "flac", str(audio)], check=True)
            self.assert_audit_refuses(audio)

    def test_audit_fails_on_wav_with_zero_sample_rate(self):
        with tempfile.TemporaryDirectory() as td:
            audio = Path(td) / "zero_rate.wav"
            make_test_wav(audio)
            header = bytearray(audio.read_bytes())
            header[24:28] = bytes(4)
            audio.write_bytes(bytes(header))
            self.assert_audit_refuses(audio)

    def test_audit_passes_integer_wav(self):
        with tempfile.TemporaryDirectory() as td:
            audio = Path(td) / "int16.wav"
            make_test_wav(audio)
            code, out = run_audit(audio)
            self.assertEqual(code, 0, out)
            self.assertNotIn("wav_error", json.loads(out)["audio"])

    @unittest.skipUnless(shutil.which("ffprobe"), "ffprobe needed to read float WAVs")
    def test_audit_passes_float_wav(self):
        with tempfile.TemporaryDirectory() as td:
            audio = Path(td) / "float32.wav"
            make_float_wav(audio)
            code, out = run_audit(audio)
            self.assertEqual(code, 0, out)
            info = json.loads(out)["audio"]
            self.assertNotIn("wav_error", info)
            self.assertEqual((info["channels"], info["sample_rate_hz"], info["bit_depth"]), (2, 44100, 32))

    def test_onboarding_finds_nested_secret_keys_without_values(self):
        state = {"connections": {"TikTok": {"auth": {"Token": "s3cret-value"}}}}
        report = onboarding_check.check_accounts(state)
        self.assertEqual(report["secrets_detected"],
                         [{"platform": "TikTok", "forbidden_keys": ["auth.Token"], "credentials_stored": True}])
        stored = {a["platform"]: a["credentials_stored"] for a in report["accounts"]}
        self.assertTrue(stored.pop("TikTok"))
        self.assertFalse(any(stored.values()))
        self.assertNotIn("s3cret-value", json.dumps(report))

    def test_onboarding_finds_secret_keys_under_unlisted_platform(self):
        state = {"connections": {"SoundCloud": {"sessions": [{"API_KEY": "s3cret-value"}]}}}
        report = onboarding_check.check_accounts(state)
        self.assertEqual(report["secrets_detected"],
                         [{"platform": "SoundCloud", "forbidden_keys": ["sessions.0.API_KEY"], "credentials_stored": True}])
        self.assertNotIn("s3cret-value", json.dumps(report))

    def test_onboarding_finds_secret_keys_outside_platform_records(self):
        state = {"auth": {"token": "s3cret-value"}, "connections": {"Cookie": "other-s3cret"}}
        report = onboarding_check.check_accounts(state)
        self.assertEqual(report["secrets_detected"],
                         [{"platform": None, "forbidden_keys": ["auth.token", "connections.Cookie"], "credentials_stored": True}])
        self.assertNotIn("s3cret", json.dumps(report))

    def test_onboarding_never_echoes_secret_inside_reported_fields(self):
        state = {"connections": {"YouTube": {
            "artist_account_confirmed": {"password": "s3cret-value"},
            "missing_permissions": [{"secret": "other-s3cret"}],
        }}}
        report = onboarding_check.check_accounts(state)
        self.assertEqual(report["secrets_detected"][0]["forbidden_keys"],
                         ["artist_account_confirmed.password", "missing_permissions.0.secret"])
        self.assertNotIn("s3cret", json.dumps(report))

    def test_onboarding_reports_secret_in_non_object_record(self):
        state = {"connections": {"TikTok": [{"refresh_token": "s3cret-value"}]}}
        report = onboarding_check.check_accounts(state)
        self.assertEqual(report["secrets_detected"][0]["forbidden_keys"], ["0.refresh_token"])
        tiktok = [a for a in report["accounts"] if a["platform"] == "TikTok"][0]
        self.assertEqual(tiktok["status"], "NOT_CONNECTED")

    def test_onboarding_finds_secret_keys_however_they_are_written(self):
        keys = ["apiKey", "access-token", "client_secret", "Secret Key", "authToken", "recovery_codes", "cookies"]
        state = {"connections": {"TikTok": {key: "s3cret-value" for key in keys}}}
        report = onboarding_check.check_accounts(state)
        self.assertEqual(report["secrets_detected"][0]["forbidden_keys"], keys)
        self.assertNotIn("s3cret-value", json.dumps(report))

    def test_onboarding_never_echoes_differently_written_secret_in_reported_fields(self):
        state = {"connections": {"YouTube": {
            "status": [{"apiKey": "s3cret-status"}],
            "artist_account_confirmed": {"client-secret": "s3cret-artist"},
            "missing_permissions": [{"Access Token": "s3cret-perm"}],
        }}}
        report = onboarding_check.check_accounts(state)
        self.assertEqual(len(report["secrets_detected"][0]["forbidden_keys"]), 3)
        self.assertNotIn("s3cret", json.dumps(report))

    def test_daily_report_does_not_claim_unchecked_actions(self):
        report = daily_report_builder.build_report({})
        self.assertIn("- External posts/spends/deletions: **NOT CHECKED** by this report.\n", report)
        self.assertNotIn("**NONE**", report)

if __name__ == "__main__":
    unittest.main(verbosity=2)
