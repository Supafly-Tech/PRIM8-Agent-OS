#!/usr/bin/env python3
"""COS verification tool: inspect audio file type/metadata/loudness and verify Dre's SINGLE Lyrics.md."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2] / "Dre" / "Tools"))
from audio_qc import read_wav_properties

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def measure_ebur128(wav_path: Path) -> dict:
    if not shutil.which("ffmpeg"):
        return {"measured": False, "reason": "ffmpeg not installed"}
    cmd = ["ffmpeg", "-nostats", "-i", str(wav_path), "-af", "ebur128=peak=true", "-f", "null", "-"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    text = proc.stderr
    lufs_match = re.findall(r"I:\s+(-?\d+(?:\.\d+)?)\s+LUFS", text)
    lra_match = re.findall(r"LRA:\s+(-?\d+(?:\.\d+)?)\s+LU", text)
    peak_match = re.findall(r"Peak:\s+(-?\d+(?:\.\d+)?)\s+dBFS", text)
    if not lufs_match:
        return {"measured": False, "reason": "ebur128 summary not found"}
    lufs = float(lufs_match[-1])
    lra = float(lra_match[-1]) if lra_match else None
    peak = float(peak_match[-1]) if peak_match else None
    return {
        "measured": True,
        "integrated_lufs": lufs,
        "lra_lu": lra,
        "true_peak_dbtp": peak,
        "lufs_in_target_range": (-14.0 <= lufs <= -9.0),
        "true_peak_pass": (peak is not None and peak <= -1.0),
    }

def verify_single_lyrics(lyrics_dir_or_file: Path, expected_song_id: str | None = None) -> dict:
    if lyrics_dir_or_file.is_file():
        siblings = [p for p in lyrics_dir_or_file.parent.glob("*.md") if "lyrics" in p.name.lower()]
        if len(siblings) > 1:
            return {"status": "DUPLICATE_ERROR", "count": len(siblings), "files": sorted(p.name for p in siblings)}
    if lyrics_dir_or_file.is_dir():
        matches = sorted(lyrics_dir_or_file.glob("*Lyrics*.md")) + sorted(lyrics_dir_or_file.glob("*lyrics*.md"))
        unique = list({p.resolve(): p for p in matches}.values())
        if len(unique) == 0:
            return {"status": "MISSING", "count": 0, "error": "No Lyrics.md found"}
        if len(unique) > 1:
            return {"status": "DUPLICATE_ERROR", "count": len(unique), "files": [p.name for p in unique]}
        lyrics_path = unique[0]
    else:
        lyrics_path = lyrics_dir_or_file
        if not lyrics_path.exists():
            return {"status": "MISSING", "count": 0, "error": f"{lyrics_path} not found"}

    text = lyrics_path.read_text(encoding="utf-8")
    has_song_id = bool(re.search(r"CAT-\d{3}", text))
    song_id_ok = (expected_song_id in text) if expected_song_id else has_song_id
    has_version = bool(re.search(r"(?i)source_version|version\s*:", text))
    timestamps = re.findall(r"\[\d{2}:\d{2}(?:\.\d{1,3})?\]", text)
    uncertain_flags = re.findall(r"\[UNCERTAIN\]|\[TIMING_PENDING\]", text)
    return {
        "status": "VERIFIED" if (song_id_ok and has_version and timestamps) else "NEEDS_FIX",
        "file": str(lyrics_path.name),
        "count": 1,
        "has_song_id": song_id_ok,
        "has_source_version": has_version,
        "timestamp_count": len(timestamps),
        "uncertain_flag_count": len(uncertain_flags),
        "generated_duplicate": False,
    }

def audit_wav(wav_path: Path) -> dict:
    if not wav_path.exists():
        return {"exists": False, "error": f"{wav_path} not found"}
    info = {
        "exists": True,
        "file": wav_path.name,
        "suffix": wav_path.suffix.lower(),
        "size_bytes": wav_path.stat().st_size,
        "sha256": sha256_file(wav_path),
    }
    if wav_path.suffix.lower() == ".wav":
        try:
            properties = read_wav_properties(wav_path)
            if properties is None:
                info["wav_error"] = "not a readable WAV file"
            else:
                info.update(properties)
        except Exception as exc:
            info["wav_error"] = str(exc)
        info["loudness"] = measure_ebur128(wav_path)
    return info

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", required=True)
    ap.add_argument("--lyrics", required=True)
    ap.add_argument("--song-id", default=None)
    args = ap.parse_args()
    out = {
        "agent": "COS",
        "mode": "verify_only_no_duplicate_lyrics",
        "audio": audit_wav(Path(args.audio)),
        "lyrics": verify_single_lyrics(Path(args.lyrics), args.song_id),
        "hit_scoring_performed": False,
    }
    print(json.dumps(out, indent=2))
    audio_ok = out["audio"].get("exists") and "wav_error" not in out["audio"]
    sys.exit(0 if audio_ok and out["lyrics"]["status"] == "VERIFIED" else 1)

if __name__ == "__main__":
    main()
