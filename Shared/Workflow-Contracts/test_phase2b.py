"""Four-agent tool regressions using generated WAVs and local state only."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from integration_test import ROOT, audio_meta_audit, cm, make_wav, vh


class ToolCorrections(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.audio = self.root / "fixture.wav"
        make_wav(self.audio)
        self.digest = hashlib.sha256(self.audio.read_bytes()).hexdigest()
        self.lyrics = self.root / "Lyrics.md"
        self.valid = ("song_id: CAT-001\nsource_version: v01\n"
                      f"source_sha256: {self.digest}\nlyrics_status: DRAFT\n"
                      "updated_at: 2026-01-01T00:00:00Z\n[00:00.20] Fixture\n")

    def cli(self, agent, tool, *args, code=0):
        script = ROOT / "Agents" / agent / "Tools" / (tool + ".py")
        proc = subprocess.run([sys.executable, "-B", script, *args], cwd=self.root,
                              capture_output=True, text=True)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(proc.returncode, code, proc.stderr)
        return proc.stdout

    def verify(self):
        return audio_meta_audit.verify_single_lyrics(self.lyrics, "CAT-001", self.audio, "v01")["status"]

    def test_exact_identity(self):
        self.lyrics.write_text(self.valid)
        self.assertEqual(self.verify(), "VERIFIED")
        for original, replacement in [
            ("CAT-001", "CAT-0019"), ("CAT-001", "CAT-002\n# CAT-001"),
            ("CAT-001", "CAT-001\nsong_id: CAT-002"), ("v01", "v02"),
            ("source_sha256", "missing"), (self.digest, "bad"), (self.digest, "0"*64),
            ("00:00.20", "00:61.20"), ("DRAFT", "JACOB_REVIEW_REQUIRED"),
        ]:
            with self.subTest(replacement=replacement):
                self.lyrics.write_text(self.valid.replace(original, replacement))
                self.assertNotEqual(self.verify(), "VERIFIED")

    def test_changed_audio(self):
        self.lyrics.write_text(self.valid)
        make_wav(self.audio, amp=100)
        self.assertNotEqual(self.verify(), "VERIFIED")

    def test_canonical_filename(self):
        draft = self.root / "DraftLyrics.md"
        draft.write_text(self.valid)
        for path in (draft, self.root):
            self.assertNotEqual(audio_meta_audit.verify_single_lyrics(
                path, "CAT-001", self.audio, "v01")["status"], "VERIFIED")

    def generate(self, lines):
        (self.root / "lines.json").write_text(json.dumps(lines))
        out = self.cli("Dre", "lyrics_md_generator", ".", "CAT-001", "Synthetic",
                       self.audio, "v01", "lines.json")
        result = json.loads(out)
        self.assertEqual(result["source_sha256"], self.digest)
        self.assertIn("lyrics_status: " + result["lyrics_status"], self.lyrics.read_text())
        return result

    def test_dre_documented_command(self):
        report = self.generate([{"timestamp": "00:00.20", "text": "Fixture"}])
        self.assertEqual(report["lyrics_status"], "DRAFT")
        self.assertIn("[00:00.20] Fixture", self.lyrics.read_text())
        self.assertEqual(hashlib.sha256(self.audio.read_bytes()).hexdigest(), self.digest)

    def test_review_timing(self):
        for stamp in ("Tuesday", "00:60.00", "00:00.50", "00:00.123", None, 123):
            with self.subTest(stamp=stamp):
                result = self.generate([{"timestamp": stamp, "text": "Fixture"}])
                self.assertEqual(result["lyrics_status"], "JACOB_REVIEW_REQUIRED")
                self.assertIn("[TIMING_PENDING] Fixture", self.lyrics.read_text())

    def test_missing_or_uncertain_words(self):
        for lines in ([], [{}], [{"text": "Fixture", "uncertain_word": True, "timestamp": "00:00.10"}]):
            result = self.generate(lines)
            self.assertEqual(result["lyrics_status"], "JACOB_REVIEW_REQUIRED")
            self.assertIn("[UNCERTAIN]", self.lyrics.read_text())

    def test_ledger_errors(self):
        for value in ("[", "[]", '{"tasks":[null]}'):
            (self.root / "invalid.json").write_text(value)
            self.assertFalse(self.cli("COS", "daily_report_builder", "--ledger", "invalid.json", code=2))
        self.assertFalse(self.cli("COS", "daily_report_builder", "--ledger", "missing", code=2))

    def test_explicit_state(self):
        for agent, args, key in (("COS", [], "accounts"), ("Shakir", ["--cos-state"], "platforms")):
            for name, content in (("absent", None), ("bad", "{"), ("wrong", "[]"), ("nested", '{"connections":[]}')):
                if content is not None:
                    (self.root / name).write_text(content)
                out = json.loads(self.cli(agent, "onboarding_check", *args, name, code=1))
                self.assertEqual(out["status"], "UNAVAILABLE")
                self.assertNotIn(key, out)
            (self.root / "empty").write_text("{}")
            out = json.loads(self.cli(agent, "onboarding_check", *args, "empty"))
            self.assertTrue(all(p["status"] == "NOT_CONNECTED" for p in out[key]))

    def test_malformed_approvals(self):
        for approval in (None, [], "APPROVED", 1):
            self.assertFalse(vh.owner_gate.authorized(approval, "G0", "CAT-001", str(self.audio),
                                                      "v01", self.digest, "connect", "fixture"))

    def test_simone_documented_intake(self):
        path = self.root / "ledger.json"
        path.write_text('{"next_cat_num":1,"songs":{},"seen_task_ids":[],"filed_assets":[]}')
        ledger = cm.load_ledger(path)
        result = cm.intake_song(ledger, "TEST-1", "Synthetic", self.audio, self.root / "catalog")
        self.assertEqual(result["status"], "OK")
        cm.save_ledger(path, ledger)
        record = cm.load_ledger(path)["songs"]["CAT-001"]
        self.assertEqual(record["source_sha256"], self.digest)
        self.assertTrue((Path(record["folder"]) / "Audio/Masters").is_dir())

    def test_shakir_documented_metrics(self):
        (self.root / "posts.json").write_text('[{"views":120,"likes":9}]')
        report = json.loads(self.cli("Shakir", "perf_analyzer", "posts.json"))
        self.assertEqual(report["overall_like_rate_pct"], 7.5)
        self.assertEqual(report["posts_missing_retention"], 1)

    def test_shakir_documented_batch(self):
        platforms = ("TikTok", "Instagram Reels", "YouTube Shorts")
        posts = [dict(platform=p, aspect_ratio="9:16", caption="Synthetic studio draft",
                      auto_publish=False, spend_usd=0) for p in platforms]
        (self.root / "batch.json").write_text(json.dumps({"posts": posts}))
        report = json.loads(self.cli("Shakir", "campaign_validator", "batch.json"))
        self.assertTrue(report["pass"] and report["local_checks_only"])
        self.assertFalse(report["authorized"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
