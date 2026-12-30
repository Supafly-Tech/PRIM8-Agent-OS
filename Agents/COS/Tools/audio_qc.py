#!/usr/bin/env python3
"""Dre technical audio QC: WAV properties, SHA-256 integrity, and real FFmpeg ebur128 measurement."""
import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import struct
from pathlib import Path

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def read_wav_properties(wav_path: Path) -> dict | None:
    """Bound every RIFF chunk before decoding PCM or IEEE float samples."""
    size = wav_path.stat().st_size
    with wav_path.open("rb") as stream:
        riff, length, kind = struct.unpack("<4sI4s", stream.read(12))
        if riff != b"RIFF" or kind != b"WAVE" or length + 8 != size:
            return None
        fmt = None
        frames = 0
        while stream.tell() < size:
            name, count = struct.unpack("<4sI", stream.read(8))
            end = stream.tell() + count
            if end > size:
                return None
            if name == b"fmt ":
                if fmt or count < 16:
                    return None
                fmt = stream.read(min(count, 40))
                code, channels, rate, byte_rate, align, bits = struct.unpack("<HHIIHH", fmt[:16])
                if code == 65534 and len(fmt) == 40:
                    code = int.from_bytes(fmt[24:28], "little")
                    if fmt[28:] != bytes.fromhex("00001000800000aa00389b71"):
                        return None
                if bits not in {1: (8, 16, 24, 32), 3: (32, 64)}.get(code, ()):
                    return None
                if not channels or not rate or align != channels * bits // 8 or byte_rate != rate * align:
                    return None
            elif name == b"data":
                if not fmt or frames or not count or count % align:
                    return None
                frames = count // align
                if code == 3:
                    sample = "<f" if bits == 32 else "<d"
                    while stream.tell() < end:
                        block = stream.read(min(65536, end - stream.tell()))
                        if not block or any(not math.isfinite(x) for x, in struct.iter_unpack(sample, block)):
                            return None
            stream.seek(end + (count % 2))
        if frames:
            return {"channels": channels, "sample_rate_hz": rate, "bit_depth": bits,
                    "duration_sec": frames / rate}
    return None


def analyze_wav(wav_path: Path, listening_available: bool = False) -> dict:
    try:
        return _analyze(wav_path, listening_available)
    except (OSError, struct.error, ValueError):
        return {"measured": False, "technical_pass": False, "official_export_allowed": False,
                "reason": "WAV read or measurement failed"}


def _analyze(wav_path, listening_available):
    properties = read_wav_properties(wav_path) if wav_path.suffix.lower() == ".wav" else None
    if properties is None:
        return {"file": str(wav_path.name), "measured": False, "technical_pass": False,
                "official_export_allowed": False, "reason": "not a readable WAV file"}

    report = {
        "file": str(wav_path.name),
        "sha256": sha256_file(wav_path),
        **properties,
        "listening_review": "PENDING_OWNER_G2" if listening_available else "NOT_HEARD",
    }

    if shutil.which("ffmpeg"):
        proc = subprocess.run(
            ["ffmpeg", "-nostdin", "-xerror", "-nostats", "-i", str(wav_path.absolute()), "-af", "ebur128=peak=true", "-f", "null", "-"],
            capture_output=True, text=True
        )
        text = proc.stderr.rpartition("Summary:")[2] if proc.returncode == 0 else ""
        lufs_m = re.findall(r"I:\s+(-?\d+(?:\.\d+)?)\s+LUFS", text)
        lra_m = re.findall(r"LRA:\s+(-?\d+(?:\.\d+)?)\s+LU", text)
        tp_m = re.findall(r"Peak:\s+(-?\d+(?:\.\d+)?)\s+dBFS", text)
        if (lufs_m and lra_m and tp_m and properties["duration_sec"] >= 0.4
                and all(math.isfinite(float(m[-1])) for m in (lufs_m, lra_m, tp_m))
                and report["sha256"] == sha256_file(wav_path)):
            lufs = float(lufs_m[-1])
            lra = float(lra_m[-1])
            tp = float(tp_m[-1])
            report["measured"] = True
            report["integrated_lufs"] = lufs
            report["lra_lu"] = lra
            report["true_peak_dbtp"] = tp
            report["lufs_pass"] = (-14.0 <= lufs <= -9.0)
            report["true_peak_pass"] = (tp <= -1.0)
            report["technical_pass"] = bool(report["lufs_pass"] and report["true_peak_pass"])
        else:
            report["measured"] = False
            report["technical_pass"] = False
            report["reason"] = "Incomplete or failed ebur128 measurement, short or changed WAV"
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
    report = analyze_wav(Path(args.input))
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["technical_pass"] else 1)

if __name__ == "__main__":
    main()
