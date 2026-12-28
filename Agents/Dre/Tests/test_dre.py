#!/usr/bin/env python3
"""Independent unit & regression tests for Dre."""
import math
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Tools"))
import audio_qc
import lyrics_md_generator as lmg
import master_export_gate as meg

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

class TestDre(unittest.TestCase):
    def test_real_ebur128_measurement(self):
        with tempfile.TemporaryDirectory() as td:
            wav = Path(td) / "cand.wav"
            make_wav(wav, amp=8000)
            res = audio_qc.analyze_wav(wav, listening_available=False)
            self.assertTrue(res["measured"])
            self.assertEqual(res["listening_review"], "NOT_HEARD")
            self.assertFalse(res["official_export_allowed"])
            self.assertIsNotNone(res["integrated_lufs"])
            self.assertIsNotNone(res["true_peak_dbtp"])

    def test_single_lyrics_md_flags_uncertain_and_updates_version(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            src = d / "src.wav"
            make_wav(src)
            r1 = lmg.generate_lyrics_md(
                d, "CAT-099", "Test Track", src, "v01",
                [{"timestamp": "00:01.20", "text": "Line one", "uncertain_word": True}, {"text": "Line two", "uncertain_timing": True}],
            )
            self.assertEqual(r1["filename"], "Lyrics.md")
            self.assertEqual(r1["flagged_uncertain_lines"], 2)
            # Update timing on v02 without creating second file
            r2 = lmg.generate_lyrics_md(
                d, "CAT-099", "Test Track", src, "v02",
                [{"timestamp": "00:01.50", "text": "Line one"}],
                timing_change_note="Shifted +0.30s on final master",
            )
            self.assertEqual(len(list(d.glob("*Lyrics*.md"))), 1)
            self.assertIn("v02", Path(r2["file"]).read_text(encoding="utf-8"))

    def test_master_export_gate_blocks_unapproved_and_version_rotation(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            cand = d / "cand_v01.wav"
            make_wav(cand)
            sha_v1 = meg.sha256_file(cand)

            # Unapproved blocked
            b1 = meg.export_official_master(cand, d / "out", "v01", {"status": "PENDING"})
            self.assertFalse(b1["exported"])
            self.assertEqual(b1["status"], "BLOCKED")

            # Approved v01 succeeds
            ok = meg.export_official_master(cand, d / "out", "v01", {"status": "APPROVED", "approved_by": "Jacob", "approved_version": "v01", "approved_sha256": sha_v1})
            self.assertTrue(ok["exported"])

            # Mutated file invalidates old approval
            make_wav(cand, amp=12000)
            inv = meg.export_official_master(cand, d / "out", "v02", {"status": "APPROVED", "approved_by": "Jacob", "approved_version": "v01", "approved_sha256": sha_v1})
            self.assertFalse(inv["exported"])
            self.assertEqual(inv["status"], "INVALIDATED")

    def test_export_blocks_failed_qc_and_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            def approve(p):
                return {"status": "APPROVED", "approved_by": "Jacob", "approved_version": "v01", "approved_sha256": meg.sha256_file(p)}
            loud = d / "loud.wav"
            make_wav(loud, amp=32767)
            self.assertEqual(meg.export_official_master(loud, d / "out", "v01", approve(loud))["status"], "BLOCKED")
            song = d / "song.wav"
            make_wav(song, amp=8000)
            self.assertTrue(meg.export_official_master(song, d / "out", "v01", approve(song))["exported"])
            make_wav(song, amp=6000)
            self.assertEqual(meg.export_official_master(song, d / "out", "v01", approve(song))["status"], "BLOCKED")

    def test_concurrent_exports_preserve_one_approved_master(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ready = Barrier(2)
            def export(amplitude):
                folder = root / str(amplitude)
                folder.mkdir()
                candidate = folder / "song.wav"
                make_wav(candidate, amp=amplitude)
                approval = {"status": "APPROVED", "approved_by": "Jacob", "approved_version": "v01",
                            "approved_sha256": meg.sha256_file(candidate)}
                ready.wait(timeout=10)
                return meg.export_official_master(candidate, root / "out", "v01", approval)

            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(export, (8000, 8500)))
            self.assertCountEqual([r["status"] for r in results], ["APPROVED", "BLOCKED"])
            winner = next(r for r in results if r["exported"])
            self.assertEqual(meg.sha256_file(Path(winner["dest"])), winner["sha256"])

    def test_float_wav_exports_and_unreadable_file_is_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            def approve(p):
                return {"status": "APPROVED", "approved_by": "Jacob", "approved_version": "v01", "approved_sha256": meg.sha256_file(p)}
            def float_wav(p, amp):
                data = b"".join(struct.pack("<ff", v, v) for v in (amp * math.sin(2 * math.pi * 440 * i / 44100) for i in range(44100)))
                fmt = struct.pack("<HHIIHH", 3, 2, 44100, 44100 * 8, 8, 32)
                p.write_bytes(b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " + struct.pack("<I", 16) + fmt + b"data" + struct.pack("<I", len(data)) + data)
            good = d / "float.wav"
            float_wav(good, 0.25)
            self.assertEqual(audio_qc.analyze_wav(good)["bit_depth"], 32)
            self.assertTrue(meg.export_official_master(good, d / "out", "v01", approve(good))["exported"])
            loud = d / "float_loud.wav"
            float_wav(loud, 1.0)
            self.assertEqual(meg.export_official_master(loud, d / "out", "v01", approve(loud))["status"], "BLOCKED")
            broken = d / "broken.wav"
            broken.write_bytes(b"not audio")
            self.assertEqual(meg.export_official_master(broken, d / "out", "v01", approve(broken))["status"], "BLOCKED")

if __name__ == "__main__":
    unittest.main(verbosity=2)
