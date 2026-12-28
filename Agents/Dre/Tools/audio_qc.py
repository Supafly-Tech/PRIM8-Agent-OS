#!/usr/bin/env python3
"""Dre technical audio QC: WAV properties, SHA-256 integrity, and real FFmpeg ebur128 measurement."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import wave
from pathlib import Path

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def analyze_wav(wav_path: Path, listening_available: bool = False) -> dict:
    if not wav_path.exists():
        return {"pass": False, "error": f"File not found: {wav_path}"}
    with wave.open(str(wav_path), "rb") as w:
        channels = w.getnchannels()
        sr = w.getframerate()
        bit_depth = w.getsampwidth() * 8
        duration = round(w.getnframes() / float(sr), 3)

    report = {
        "file": str(wav_path.name),
        "sha256": sha256_file(wav_path),
        "channels": channels,
        "sample_rate_hz": sr,
        "bit_depth": bit_depth,
        "duration_sec": duration,
        "listening_review": "PENDING_OWNER_G2" if listening_available else "NOT_HEARD",
    }

    if shutil.which("ffmpeg"):
        proc = subprocess.run(
            ["ffmpeg", "-nostats", "-i", str(wav_path), "-af", "ebur128=peak=true", "-f", "null", "-"],
            capture_output=True, text=True
        )
        text = proc.stderr
        lufs_m = re.findall(r"I:\s+(-?\d+(?:\.\d+)?)\s+LUFS", text)
        lra_m = re.findall(r"LRA:\s+(-?\d+(?:\.\d+)?)\s+LU", text)
        tp_m = re.findall(r"Peak:\s+(-?\d+(?:\.\d+)?)\s+dBFS", text)
        if lufs_m:
            lufs = float(lufs_m[-1])
            lra = float(lra_m[-1]) if lra_m else None
            tp = float(tp_m[-1]) if tp_m else None
            report["measured"] = True
            report["integrated_lufs"] = lufs
            report["lra_lu"] = lra
            report["true_peak_dbtp"] = tp
            report["lufs_pass"] = (-14.0 <= lufs <= -9.0)
            report["true_peak_pass"] = (tp is not None and tp <= -1.0)
            report["technical_pass"] = bool(report["lufs_pass"] and report["true_peak_pass"])
        else:
            report["measured"] = False
            report["technical_pass"] = False
            report["reason"] = "ffmpeg ebur128 did not emit summary"
    else:
        report["measured"] = False
        report["technical_pass"] = False
        report["reason"] = "ffmpeg unavailable"

    report["official_export_allowed"] = False  # Always requires Gate G2 approval separately
    return report

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    args = ap.parse_args()
    print(json.dumps(analyze_wav(Path(args.input)), indent=2))

if __name__ == "__main__":
    main()
