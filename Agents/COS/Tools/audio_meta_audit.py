#!/usr/bin/env python3
"""COS verification tool: inspect audio file type/metadata/loudness and verify Dre's SINGLE Lyrics.md."""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audio_qc import analyze_wav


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
    report = analyze_wav(wav_path)
    info = {"exists": wav_path.is_file(), "file": wav_path.name, "suffix": wav_path.suffix.lower()}
    if info["exists"]:
        info["size_bytes"] = wav_path.stat().st_size
    for field in ("sha256", "channels", "sample_rate_hz", "bit_depth", "duration_sec"):
        if field in report:
            info[field] = report.pop(field)
    if not report["measured"]:
        info["wav_error"] = report["reason"]
    else:
        report["lufs_in_target_range"] = report["lufs_pass"]
    info["loudness"] = report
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
