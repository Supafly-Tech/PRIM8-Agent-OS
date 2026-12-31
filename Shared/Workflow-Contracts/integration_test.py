#!/usr/bin/env python3
"""Cross-agent integration & runtime portability test suite (run AFTER individual agent acceptance)."""
import importlib.util
import json
import math
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Shared/Workflow-Contracts"))
sys.path.insert(0, str(ROOT / "Agents/COS/Tools"))
sys.path.insert(0, str(ROOT / "Agents/Simone/Tools"))
sys.path.insert(0, str(ROOT / "Agents/Dre/Tools"))
sys.path.insert(0, str(ROOT / "Agents/Shakir/Tools"))

import validate_handoff as vh
import audio_meta_audit
import daily_report_builder
import catalog_manager as cm
import audio_qc
import lyrics_md_generator as lmg
import master_export_gate as meg
import campaign_validator

# Shakir also has an onboarding_check.py, so load the COS one by path.
_spec = importlib.util.spec_from_file_location("cos_onboarding_check", ROOT / "Agents/COS/Tools/onboarding_check.py")
cos_onboard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cos_onboard)

def make_wav(path: Path, amp: int = 8000, sr: int = 44100, sec: float = 0.5):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        frames = bytearray()
        for i in range(int(sr * sec)):
            val = int(amp * math.sin(2 * math.pi * 440 * i / sr))
            frames.extend(struct.pack("<hh", val, val))
        w.writeframes(bytes(frames))

class TestIntegrationAndPortability(unittest.TestCase):
    @patch("owner_gate.authenticated_decision")
    def test_end_to_end_supervised_pipeline(self, synthetic_decision):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            src = d / "Inbox/fixture_demo.wav"
            src.parent.mkdir(parents=True, exist_ok=True)
            make_wav(src, amp=8000)
            orig_sha = cm.sha256_file(src)

            # 1. Simone intake
            ledger = {"next_cat_num": 1, "songs": {}, "seen_task_ids": [], "filed_assets": []}
            intake = cm.intake_song(ledger, "TASK-INT-001", "Fixture Signal", src, d / "Catalog")
            self.assertEqual(intake["status"], "OK")
            song_id = intake["song_id"]
            self.assertEqual(cm.sha256_file(src), orig_sha)

            # 2. Duplicate intake rejected
            dup = cm.intake_song(ledger, "TASK-INT-002", "Fixture Signal Copy", src, d / "Catalog")
            self.assertEqual(dup["status"], "DUPLICATE_DETECTED")

            # 3. Dre audio QC + ONE canonical timestamped Lyrics.md
            cand = d / "DreWork/fixture_cand_v01.wav"
            cand.parent.mkdir(parents=True, exist_ok=True)
            make_wav(cand, amp=8000)
            qc = audio_qc.analyze_wav(cand)
            self.assertTrue(qc["measured"])
            self.assertFalse(qc["official_export_allowed"])

            lyr = lmg.generate_lyrics_md(
                d / "DreWork", song_id, "Fixture Signal", cand, "v01",
                [{"timestamp": "00:00.20", "text": "Synthetic test lyric"}],
            )
            self.assertEqual(lyr["filename"], "Lyrics.md")

            # 4. Official export blocked without Jacob G2 approval
            blocked = meg.export_official_master(cand, d / "DreExport", "v01", {"status": "PENDING"})
            self.assertFalse(blocked["exported"])

            # 5. Simulate the decision boundary. No owner identity is authenticated.
            cand_sha = meg.sha256_file(cand)
            approval = {
                "required": True,
                "gate": "G2",
                "status": "APPROVED",
                "approved_by": "Jacob",
                "approved_version": "v01",
                "approved_sha256": cand_sha,
                "approved_scope": "official master export & internal filing",
            }
            dest = d / "DreExport" / f"{cand.stem}_OFFICIAL_v01.wav"
            folder = Path(intake["folder"])
            lyrics = Path(lyr["file"]).resolve()
            approval.update(approved_song_id=song_id, approved_asset_path=str(cand.resolve()),
                            approved_operations={"Dre": "export_master", "Simone": "file_master"},
                            approved_export_destination=str(dest.resolve()),
                            approved_master_destination=str((folder / "Audio/Masters" / dest.name).resolve()),
                            approved_lyrics_path=str(lyrics),
                            approved_lyrics_destination=str((folder / "Song Assets/Lyrics.md").resolve()),
                            approved_lyrics_sha256=cm.sha256_file(lyrics))
            synthetic_decision.return_value = json.loads(json.dumps(approval))
            exp = meg.export_official_master(cand, d / "DreExport", "v01", approval,
                                             song_id=song_id, lyrics_md=lyrics)
            self.assertTrue(exp["exported"])

            # 6. The same pair goes from Dre to Simone and back as a filing receipt.
            lyric_ref = dict(path=str(lyrics), version="v01", sha256=cm.sha256_file(lyrics))
            receipt = {
                "task_id": "TASK-EXPORT-001",
                "song_id": song_id,
                "sender": "Dre",
                "receiver": "Simone",
                "status": "COMPLETE",
                "timestamp": "2026-12-28T12:00:00-08:00",
                "timezone": "America/Los_Angeles",
                "source_refs": [{"path": str(cand.resolve()), "version": "v01", "sha256": cand_sha}, lyric_ref],
                "output_refs": [{"path": exp["dest"], "version": "v01", "sha256": exp["sha256"]}, lyric_ref],
                "checks_performed": ["sha256_verified", "ebur128_measured", "single_lyrics_md"],
                "next_step": "COS verification",
                "deliverable": "Official master WAV + single Lyrics.md",
                "missing_inputs": [],
                "blockers": [],
                "action": "export_master",
                "destination": str(dest.resolve()),
                "approval": approval,
                "acknowledgment": {"state": "ACCEPTED", "by": "Simone", "reason": None, "timestamp": "2026-12-28T12:01:00-08:00"},
            }
            ok, errs = vh.validate_handoff(receipt, seen_task_ids=set(), allowed_root=d)
            self.assertTrue(ok, errs)

            filed = cm.file_approved_outputs(ledger, song_id, Path(exp["dest"]), lyrics, approval)
            self.assertEqual(filed["status"], "ACCEPTED")
            self.assertEqual(ledger["songs"][song_id]["status"], "READY FOR REVIEW")
            filing = dict(receipt, task_id="TASK-FILE-001", sender="Simone", receiver="Dre",
                          action="file_master", destination=filed["master_dest"],
                          source_refs=receipt["output_refs"],
                          output_refs=[dict(path=filed["master_dest"], version="v01", sha256=filed["master_sha256"]),
                                       dict(path=filed["lyrics_dest"], version="v01", sha256=filed["lyrics_sha256"])],
                          checks_performed=["master_readback", "lyrics_readback"],
                          acknowledgment=dict(state="ACCEPTED", by="Dre"))
            ok, errs = vh.validate_handoff(filing, seen_task_ids={receipt["task_id"]}, allowed_root=d)
            self.assertTrue(ok, errs)
            self.assertEqual(approval, synthetic_decision.return_value)

            # 7. COS verifies filed master + single Lyrics.md (never generates duplicate)
            cos_lyr = audio_meta_audit.verify_single_lyrics(
                Path(filed["lyrics_dest"]).parent, song_id, Path(filed["master_dest"]), "v01")
            self.assertEqual(cos_lyr["status"], "VERIFIED")
            self.assertEqual(cos_lyr["count"], 1)
            self.assertFalse(cos_lyr["generated_duplicate"])

            report = daily_report_builder.build_report({
                "tasks": [{"agent": "Simone", "task_id": "TASK-FILE-001", "status": "COMPLETE", "summary": f"Filed {song_id}"}],
                "visibility_gaps": ["Live OAuth not connected"],
                "owner_decisions_pending": [],
            })
            self.assertIn("Hit scoring performed: **NO**", report)

            # 8. Shakir draft batch check (no auto-publish, no unverified claims)
            ok_camp, errs_camp = campaign_validator.validate_batch({
                "release_status_verified": False,
                "streaming_link_verified": False,
                "posts": [
                    {"platform": "TikTok", "aspect_ratio": "9:16", "caption": "Late night draft teaser.", "auto_publish": False, "spend_usd": 0},
                    {"platform": "Instagram Reels", "aspect_ratio": "9:16", "caption": "Follow Nikó.", "auto_publish": False, "spend_usd": 0},
                    {"platform": "YouTube Shorts", "aspect_ratio": "9:16", "caption": "Studio mood.", "auto_publish": False, "spend_usd": 0},
                ],
            })
            self.assertTrue(ok_camp, errs_camp)

    def test_handoff_validator_blocks_leaked_secret_and_duplicate_task(self):
        receipt = json.loads((ROOT / "Shared/Workflow-Contracts/handoff_receipt_template.json").read_text(encoding="utf-8"))
        receipt["task_id"] = "TASK-DUP-1"
        ok_dup, errs_dup = vh.validate_handoff(receipt, seen_task_ids={"TASK-DUP-1"})
        self.assertFalse(ok_dup)
        self.assertTrue(any("Duplicate task_id" in e for e in errs_dup))

        receipt["deliverable"] = "api_key=ABCDEFGH1234567890"
        ok_sec, errs_sec = vh.validate_handoff(receipt, seen_task_ids=set())
        self.assertFalse(ok_sec)
        self.assertTrue(any("secret" in e.lower() for e in errs_sec))

    def test_approval_without_fingerprint_is_rejected(self):
        receipt = json.loads((ROOT / "Shared/Workflow-Contracts/handoff_receipt_template.json").read_text(encoding="utf-8"))
        receipt["approval"] = {"required": True, "status": "APPROVED", "approved_by": "Jacob"}
        ok, errs = vh.validate_handoff(receipt, seen_task_ids=set())
        self.assertFalse(ok)
        self.assertTrue(any("approved_sha256" in e for e in errs), errs)

    def _template_receipt(self):
        return json.loads((ROOT / "Shared/Workflow-Contracts/handoff_receipt_template.json").read_text(encoding="utf-8"))

    def test_secret_stored_as_json_field_is_rejected_without_echoing_value(self):
        value = "hunter2abcdef"
        keys = [
            "password", "api_key", "access_token", "refresh_token", "secret",
            "secret_key", "client_secret", "token", "recovery_code", "cookie", "PassWord",
        ]
        for key in keys:
            with self.subTest(key=key):
                receipt = self._template_receipt()
                receipt["checks_performed"] = [{"nested": [{key: value}]}]
                ok, errs = vh.validate_handoff(receipt)
                self.assertFalse(ok)
                self.assertTrue(any("secret" in e.lower() for e in errs), errs)
                self.assertNotIn(value, " ".join(errs))

        with self.subTest("secret object in an enum field"):
            receipt = self._template_receipt()
            receipt["sender"] = {"password": value}
            ok, errs = vh.validate_handoff(receipt)
            self.assertFalse(ok)
            self.assertNotIn(value, " ".join(errs))

        for empty in ("", None, False):
            with self.subTest(non_secret=empty):
                receipt = self._template_receipt()
                receipt["checks_performed"] = [{"password": empty}]
                ok, errs = vh.validate_handoff(receipt)
                self.assertTrue(ok, errs)

    def test_field_types_match_schema_basics(self):
        bad = {
            "task_id": (None, 12345, "ab"),
            "song_id": (None, 12345, "ab"),
            "source_refs": ("x", {}),
            "output_refs": ("x", {}),
            "checks_performed": ("x", {}),
            "missing_inputs": (None, {}),
            "blockers": (None, {}),
            "timestamp": (None, 5),
            "timezone": (None, 5),
            "next_step": (None, []),
            "deliverable": (None, []),
        }
        for field, values in bad.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    receipt = self._template_receipt()
                    receipt[field] = value
                    ok, errs = vh.validate_handoff(receipt, seen_task_ids=set())
                    self.assertFalse(ok)
                    self.assertTrue(any(field in e for e in errs), errs)

        for required in ("missing", None, "true", 1):
            with self.subTest(approval_required=required):
                receipt = self._template_receipt()
                if required == "missing":
                    del receipt["approval"]["required"]
                else:
                    receipt["approval"]["required"] = required
                ok, errs = vh.validate_handoff(receipt)
                self.assertFalse(ok)
                self.assertTrue(any("approval.required" in e for e in errs), errs)

    def test_list_or_object_in_enum_field_returns_error(self):
        for value in (["Dre"], {"a": 1}):
            for path in (("sender",), ("receiver",), ("status",), ("approval", "status"), ("acknowledgment", "state")):
                with self.subTest(path=path, value=value):
                    receipt = self._template_receipt()
                    target = receipt
                    for part in path[:-1]:
                        target = target[part]
                    target[path[-1]] = value
                    ok, errs = vh.validate_handoff(receipt)
                    self.assertFalse(ok)
                    self.assertTrue(errs)

    def test_handoff_receipt_template_passes(self):
        ok, errs = vh.validate_handoff(self._template_receipt(), seen_task_ids=set())
        self.assertTrue(ok, errs)

    def test_validator_and_cos_reject_the_same_secret_key_names(self):
        names = {
            "password", "apikey", "accesstoken", "refreshtoken", "secret", "secretkey", "clientsecret",
            "token", "authtoken", "recoverycode", "recoverycodes", "cookie", "cookies",
        }
        self.assertEqual(vh.SECRET_KEYS, names)
        self.assertEqual(cos_onboard.FORBIDDEN_KEYS, names)
        value = "hunter2abcdef"
        for key in ("apiKey", "access-token", "client_secret", "Refresh Token", "auth_token", "recovery_codes", "Cookies"):
            with self.subTest(key=key):
                receipt = self._template_receipt()
                receipt["checks_performed"] = [{key: value}]
                ok, errs = vh.validate_handoff(receipt)
                self.assertFalse(ok)
                self.assertTrue(any("secret" in e.lower() for e in errs), errs)
                self.assertNotIn(value, " ".join(errs))
                report = cos_onboard.check_accounts({"connections": {"TikTok": {key: value}}})
                self.assertEqual(report["secrets_detected"][0]["forbidden_keys"], [key])
                self.assertNotIn(value, json.dumps(report))

    def test_secret_key_holding_number_list_or_object_is_rejected(self):
        for value in (123456, 0, 1.5, ["aaa-bbb"], {"a": "aaa-bbb"}):
            with self.subTest(value=value):
                receipt = self._template_receipt()
                receipt["checks_performed"] = [{"recovery_codes": value}]
                ok, errs = vh.validate_handoff(receipt)
                self.assertFalse(ok)
                self.assertTrue(any("secret" in e.lower() for e in errs), errs)
                self.assertNotIn("aaa-bbb", " ".join(errs))
                self.assertNotIn("123456", " ".join(errs))
        for value in ("", None, True, False, [], {}):
            with self.subTest(non_secret=value):
                receipt = self._template_receipt()
                receipt["checks_performed"] = [{"recovery_code": value}]
                ok, errs = vh.validate_handoff(receipt)
                self.assertTrue(ok, errs)

    def test_error_messages_never_echo_received_values(self):
        value = "hunter2abcdef"
        paths = (
            ("task_id",), ("song_id",), ("sender",), ("receiver",), ("status",),
            ("approval", "status"), ("approval", "required"), ("acknowledgment", "state"),
        )
        for path in paths:
            with self.subTest(path=path):
                receipt = self._template_receipt()
                target = receipt
                for part in path[:-1]:
                    target = target[part]
                target[path[-1]] = value
                _, errs = vh.validate_handoff(receipt, seen_task_ids={value})
                self.assertNotIn(value, " ".join(errs))
        for field, allowed in (("sender", "Simone"), ("receiver", "Simone"), ("status", "READY FOR REVIEW")):
            with self.subTest(allowed_values_named=field):
                receipt = self._template_receipt()
                receipt[field] = value
                _, errs = vh.validate_handoff(receipt)
                self.assertTrue(any(field in e and allowed in e for e in errs), errs)

    def test_runtime_portability_files_and_shared_structure(self):
        required_runtimes = [
            "Shared/Runtimes/CLAUDE.md",
            "Shared/Runtimes/CODEX_INSTRUCTIONS.md",
            "Shared/Runtimes/CHATGPT_PROJECT_INSTRUCTIONS.md",
            "Shared/Runtimes/CUE_PROFILE_SETUP.md",
            "Shared/Runtimes/GENERIC_STARTUP.md",
        ]
        for rel in required_runtimes:
            p = ROOT / rel
            self.assertTrue(p.exists(), f"Missing runtime adapter: {rel}")
            self.assertIn("OPERATING_POLICY.md", p.read_text(encoding="utf-8"))

        for agent in ["COS", "Simone", "Dre", "Shakir"]:
            base = ROOT / "Agents" / agent
            self.assertTrue((base / "AGENTS.md").exists())
            for sub in ["Knowledge", "Skills", "Workflows", "Tools", "Memory", "Templates", "Tests"]:
                self.assertTrue((base / sub).is_dir(), f"Missing {agent}/{sub}")

    def test_approved_hash_requires_matching_named_output(self):
        template = ROOT / "Shared/Workflow-Contracts/handoff_receipt_template.json"
        receipt = json.loads(template.read_text(encoding="utf-8"))
        digest = "a" * 64
        receipt["approval"] = {"required": True, "status": "APPROVED", "approved_by": "Jacob", "approved_sha256": digest}
        for refs in ([], [{"sha256": digest}], [{"path": "master.wav", "sha256": "b" * 64}]):
            receipt["output_refs"] = refs
            self.assertFalse(vh.validate_handoff(receipt)[0], refs)
        receipt["output_refs"] = [{"path": "master.wav", "sha256": digest}]
        self.assertFalse(vh.validate_handoff(receipt)[0])  # hash alone cannot authenticate approval
        receipt["approval"]["approved_sha256"] = receipt["output_refs"][0]["sha256"] = "placeholder"
        self.assertFalse(vh.validate_handoff(receipt)[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
