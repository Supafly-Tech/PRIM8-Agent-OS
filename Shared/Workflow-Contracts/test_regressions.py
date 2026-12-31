"""Offline probes using only generated signals and temporary directories."""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import integration_test as pipeline
import perf_analyzer

cm = pipeline.cm
tools = pipeline.ROOT / "Agents"


class SafetyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.wav = self.root / "candidate.wav"
        pipeline.make_wav(self.wav)
        self.catalog = self.root / "catalog"

    def test_isolated_cos(self):
        isolated = shutil.copytree(tools / "COS/Tools", self.root / "Tools")
        subprocess.run([sys.executable, "-E", str(isolated / "audio_meta_audit.py"), "--help"],
                       check=True, capture_output=True)
        self.assertEqual((isolated / "audio_qc.py").read_bytes(),
                         (tools / "Dre/Tools/audio_qc.py").read_bytes())

    def test_audio_cli(self):
        lyrics = self.root / "Lyrics.md"
        lyrics.write_text("song_id: CAT-001\nsource_version: v01\n[00:00.00] Test")
        good = self.wav.read_bytes()
        pipeline.make_wav(self.wav, sec=0)
        for data in (self.wav.read_bytes(), good[:-80], good):
            self.wav.write_bytes(data)
            for script, args in (("COS/Tools/audio_meta_audit.py", ["--lyrics", lyrics, "--audio"]),
                                 ("Dre/Tools/audio_qc.py", ["--input"])):
                with self.subTest(script=script, size=len(data)):
                    proc = subprocess.run([sys.executable, tools / script, *args, self.wav],
                                          env={"PATH": ""} if data == good else None, capture_output=True)
                    self.assertNotEqual(proc.returncode, 0)
                    report = json.loads(proc.stdout)
                    self.assertFalse(report.get("audio", {}).get("loudness", report)["measured"])

    def test_false_completion(self):
        receipt = json.loads(Path(pipeline.vh.__file__).with_name("handoff_receipt_template.json").read_text())
        receipt.update(status="COMPLETE", receiver="Dre", source_refs=[], output_refs=[
            {"path": str(self.wav), "version": "v01", "sha256": cm.sha256_file(self.wav)}])
        for by, status in (("Shakir", "NOT_REQUIRED"), ("Dre", "PENDING"), ("Dre", "NOT_REQUIRED")):
            with self.subTest(by=by, status=status):
                receipt.update(acknowledgment=dict(state="ACCEPTED", by=by),
                               approval=dict(required=False, status=status, gate="G2"))
                self.assertFalse(pipeline.vh.validate_handoff(receipt, allowed_root=self.root)[0])

    def test_json_cannot_export(self):
        approval = dict(status="APPROVED", approved_by="Jacob", approved_version="v01",
                        approved_sha256=cm.sha256_file(self.wav), gate="G2", required=True)
        out = self.root / "out"
        self.assertFalse(pipeline.meg.export_official_master(self.wav, out, "v01", approval)["exported"])
        self.assertFalse(out.exists())

    def test_scan_incomplete_receipt(self):
        self.assertIn("secret", str(pipeline.vh.validate_handoff({"token": "fixture"})[1]))

    def intake(self, title):
        return cm.intake_song(dict(next_cat_num=1, songs={}, seen_task_ids=[]), title, title, self.wav, self.catalog)

    def test_lost_ledger(self):
        (self.catalog / "CAT-001_Different_song").mkdir(parents=True)
        self.assertEqual(self.intake("new")["status"], "BLOCKED")

    def test_concurrent_intake(self):
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(self.intake, ["one", "two"]))
        self.assertEqual(sum(r["status"] == "OK" for r in results), 1)

    def test_unreadable_catalog(self):
        with patch.object(Path, "iterdir", side_effect=PermissionError):
            self.assertEqual(self.intake("new")["status"], "BLOCKED")

    def test_title_symbols(self):
        self.assertNotEqual(cm.normalize_title("C#"), cm.normalize_title("C++"))

    def test_bad_campaign(self):
        for change in ({"caption": "example.ee"}, {"caption": "listen.fi"},
                       {"caption": "x@linktr.ee/niko"}, {"hashtags": ["#OutNow"]},
                       {"hook": "Out", "cta": "now"}, {"caption": "#PreSave"},
                       {"spend_usd": -1}, {"spend_usd": float("-inf")},
                       {"caption": []}, {"aspect_ratio": []}):
            with self.subTest(change=change):
                posts = [dict(platform=p, aspect_ratio="vertical") for p in pipeline.campaign_validator.REQUIRED_PLATFORMS]
                posts[0].update(change)
                self.assertFalse(pipeline.campaign_validator.validate_batch({"posts": posts})[0])

    def test_ordinary_text(self):
        posts = [dict(platform=p, aspect_ratio="vertical", caption="Dre.and/or /tmp/demo.wav/copy")
                 for p in pipeline.campaign_validator.REQUIRED_PLATFORMS]
        self.assertTrue(pipeline.campaign_validator.validate_batch({"posts": posts})[0])

    def test_metrics(self):
        for value in ("", True, -1, float("nan"), float("inf"), []):
            with self.subTest(value=value):
                self.assertEqual(perf_analyzer.analyze_posts([{"views": value}])["status"], "INVALID")


    def test_internal_completion_requires_receiver(self):
        receipt = json.loads(Path(pipeline.vh.__file__).with_name("handoff_receipt_template.json").read_text())
        receipt.update(action="internal_handoff", status="COMPLETE", receiver="Dre", sender="Simone",
                       deliverable="Internal report", approval=dict(required=False, status="NOT_REQUIRED"),
                       acknowledgment=dict(state="ACCEPTED", by="Dre"),
                       source_refs=[], output_refs=[dict(path=str(self.root / "report"), version="v1", sha256="a"*64)])
        self.assertFalse(pipeline.vh.validate_handoff(receipt, allowed_root=self.root)[0])  # the listed report does not exist
        report = self.root / "report"
        report.write_text("synthetic report", encoding="utf-8")
        receipt["output_refs"][0].update(path=str(report), sha256=hashlib.sha256(report.read_bytes()).hexdigest())
        self.assertTrue(pipeline.vh.validate_handoff(receipt, allowed_root=self.root)[0])
        receipt["acknowledgment"]["by"] = "Shakir"
        self.assertFalse(pipeline.vh.validate_handoff(receipt, allowed_root=self.root)[0])
        receipt["acknowledgment"]["by"] = "Dre"
        receipt["approval"]["status"] = "PENDING"
        self.assertFalse(pipeline.vh.validate_handoff(receipt, allowed_root=self.root)[0])

    def test_exact_gate(self):
        gate = pipeline.vh.owner_gate
        for name in ("Simone", "Dre"):
            self.assertEqual(Path(gate.__file__).read_bytes(), (tools / name / "Tools/owner_gate.py").read_bytes())
        fields = dict(song_id="CAT-001", asset_path="draft", version="v1", sha256="a"*64,
                      action="publish", destination="test", scope="fixture")
        approval = dict(required=True, status="APPROVED", approved_by="Jacob", gate="G3",
                        **{"approved_" + k: v for k, v in fields.items()})
        fields.pop("scope")
        self.assertFalse(gate.authorized(approval, "G3", **fields))
        with patch.object(gate, "authenticated_decision", return_value=approval.copy()):
            self.assertTrue(gate.authorized(approval, "G3", **fields))
            for key in fields:
                self.assertFalse(gate.authorized(approval, "G3", **{**fields, key: "changed"}))
            self.assertFalse(gate.authorized(approval, "G2", **fields))
            self.assertFalse(gate.authorized(dict(approval, approved_scope="other"), "G3", **fields))

    def test_missing_ledger_is_not_a_new_catalog(self):
        with self.assertRaises(FileNotFoundError):
            cm.load_ledger(self.root / "missing")

    def test_invisible_title(self):
        self.assertEqual(self.intake("niko\u200b")["status"], "BLOCKED")

    def test_backup_sync_failure(self):
        target = self.root / "Lyrics.md"
        target.write_bytes(b"fixture")
        with patch("os.fsync", side_effect=OSError), self.assertRaises(OSError):
            pipeline.lmg.generate_lyrics_md(self.root, "CAT-001", "Test", self.wav, "v1", [])
        self.assertEqual(target.read_bytes(), b"fixture")

    def test_mixed_case_platform(self):
        config = self.root / "state.json"
        config.write_text(json.dumps({"connections": {"tIkToK": {
            "status": "VERIFIED", "artist_account_confirmed": "Nikó"}}}))
        for name, args, field, status in (("Shakir", ["--cos-state"], "platforms", "REUSED_FROM_COS"),
                                           ("COS", [], "accounts", "VERIFIED")):
            with self.subTest(name=name):
                out = subprocess.check_output([sys.executable, tools / name / "Tools/onboarding_check.py",
                                               *args, config])
                record = next(x for x in json.loads(out)[field] if x["platform"] == "TikTok")
                self.assertEqual(record["status"], status)

    def test_unsubstantiated_claim_flags(self):
        posts = [dict(platform=p, aspect_ratio="vertical", caption="#OutNow")
                 for p in pipeline.campaign_validator.REQUIRED_PLATFORMS]
        batch = dict(posts=posts, streaming_link_verified=True, release_status_verified=True)
        self.assertFalse(pipeline.campaign_validator.validate_batch(batch)[0])

    def test_cli_rejects_bad_campaign_and_receipt(self):
        bad = self.root / "bad.json"
        bad.write_text("{")
        for script in (tools / "Shakir/Tools/campaign_validator.py", Path(pipeline.vh.__file__)):
            proc = subprocess.run([sys.executable, script, bad], capture_output=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertNotIn(b"Traceback", proc.stderr)


    def test_isolated_entry_points(self):
        lyrics = self.root / "Lyrics.md"
        lyrics.write_text("song_id: CAT-001\nsource_version: v01\n"
                          f"source_sha256: {cm.sha256_file(self.wav)}\nlyrics_status: DRAFT\n"
                          "updated_at: 2026-01-01T00:00:00Z\n[00:00.00] Test")
        batch = self.root / "batch.json"
        batch.write_text(json.dumps({"posts": [dict(platform=p, aspect_ratio="vertical", caption="#OutNow")
                                               for p in pipeline.campaign_validator.REQUIRED_PLATFORMS]}))
        for name, script, args, code in (
            ("COS", "audio_meta_audit", ["--audio", self.wav, "--lyrics", lyrics, "--song-id", "CAT-001"], 0),
            ("Dre", "audio_qc", ["--input", self.wav], 0),
            ("Dre", "master_export_gate", [], 1),
            ("Shakir", "campaign_validator", [batch], 1),
            ("Simone", "catalog_manager", [], 0),
        ):
            with self.subTest(name=name, script=script), tempfile.TemporaryDirectory() as td:
                folder = shutil.copytree(tools / name / "Tools", Path(td) / "Tools",
                                         ignore=shutil.ignore_patterns("__pycache__"))
                proc = subprocess.run([sys.executable, "-E", "-s", folder / (script + ".py"), *args],
                                      cwd=td, capture_output=True)
                self.assertEqual(proc.returncode, code, proc.stderr)
                self.assertIsInstance(json.loads(proc.stdout), dict)

    def test_glued_link_and_file(self):
        for caption, valid in (("example.comNow", False), ("example.fiGo", False),
                               ("example.art/track", False), ("./draft.md and Lyrics.md", True)):
            with self.subTest(caption=caption):
                posts = [dict(platform=p, aspect_ratio="vertical", caption=caption)
                         for p in pipeline.campaign_validator.REQUIRED_PLATFORMS]
                self.assertEqual(pipeline.campaign_validator.validate_batch({"posts": posts})[0], valid)

    def test_invalid_float(self):
        import struct
        fmt = struct.pack("<HHIIHH", 3, 1, 44100, 176400, 4, 32)
        samples = struct.pack("<f", float("nan")) * 22050
        body = b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(samples)) + samples
        self.wav.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)
        self.assertFalse(pipeline.audio_qc.analyze_wav(self.wav)["measured"])

    def test_bad_ffmpeg_summary(self):
        output = "Summary: I: -12.0 LUFS LRA: 0.0 LU Peak: -2.0 dBFS"
        for status, stderr in ((1, output), (0, output.split("Peak")[0])):
            result = subprocess.CompletedProcess([], status, stderr=stderr)
            with patch("subprocess.run", return_value=result):
                self.assertFalse(pipeline.audio_qc.analyze_wav(self.wav)["measured"])


    def test_receipt_cli_rejects_local_approval(self):
        template = Path(pipeline.vh.__file__).with_name("handoff_receipt_template.json")
        receipt = json.loads(template.read_text())
        root = self.root.resolve()
        candidate = self.wav.resolve()
        exported = root / "official_v01.wav"
        shutil.copyfile(candidate, exported)
        sha = cm.sha256_file(candidate)
        lyrics = root / "Lyrics.md"
        lyrics.write_text(f"song_id: CAT-000\nsource_version: v01\nsource_sha256: {sha}\n", encoding="utf-8")
        lyrics_sha = cm.sha256_file(lyrics)
        lyric_ref = dict(path=str(lyrics), version="v01", sha256=lyrics_sha)

        receipt.update(status="COMPLETE", acknowledgment=dict(state="ACCEPTED", by="Simone"),
                       source_refs=[dict(path=str(candidate), version="v01", sha256=sha), lyric_ref],
                       output_refs=[dict(path=str(exported), version="v01", sha256=sha), lyric_ref],
                       destination=str(exported))
        receipt["approval"].update(
            status="APPROVED", approved_by="Jacob", approved_song_id=receipt["song_id"],
            approved_asset_path=str(candidate), approved_version="v01", approved_sha256=sha,
            approved_scope=pipeline.vh.owner_gate.G2_SCOPE, approved_operations=pipeline.vh.owner_gate.G2_OPERATIONS,
            approved_export_destination=str(exported), approved_master_destination=str(root / "filed_v01.wav"),
            approved_lyrics_path=str(lyrics), approved_lyrics_sha256=lyrics_sha,
            approved_lyrics_destination=str(root / "filed" / "Lyrics.md"))
        local = root / "receipt.json"
        local.write_text(json.dumps(receipt), encoding="utf-8")
        proc = subprocess.run([sys.executable, pipeline.vh.__file__, local, "--allowed-root", root],
                              capture_output=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn(b"authenticated", proc.stdout)

    def test_filing_denies_json(self):
        ledger = dict(next_cat_num=1, songs={}, seen_task_ids=[], filed_assets=[])
        result = cm.intake_song(ledger, "one", "One", self.wav, self.catalog)
        lyrics = self.root / "Lyrics.md"
        lyrics.write_text("song_id: CAT-001\n")
        approval = dict(status="APPROVED", approved_by="Jacob", approved_version="v1",
                        approved_sha256=cm.sha256_file(self.wav))
        self.assertEqual(cm.file_approved_outputs(ledger, result["song_id"], self.wav, lyrics,
                                                 approval)["status"], "BLOCKED")
        self.assertFalse(any((Path(result["folder"]) / "Audio/Masters").iterdir()))

    def test_nested_controls_and_split_claims(self):
        for fields in (dict(settings={"spend_usd": -5}), dict(settings={"auto_publish": True}),
                       dict(cta="now", hook="Out"), dict(caption="example.eelisten")):
            with self.subTest(fields=fields):
                posts = [dict(platform=p, aspect_ratio="vertical", **fields)
                         for p in pipeline.campaign_validator.REQUIRED_PLATFORMS]
                self.assertFalse(pipeline.campaign_validator.validate_batch({"posts": posts})[0])


if __name__ == "__main__":
    unittest.main()
