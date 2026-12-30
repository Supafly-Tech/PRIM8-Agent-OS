#!/usr/bin/env python3
"""COS verification tool: inspect audio file type/metadata/loudness and verify Dre's SINGLE Lyrics.md."""
import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audio_qc import analyze_wav


def verify_single_lyrics(lyrics_dir_or_file: Path, expected_song_id: str | None = None,
                         audio: Path | None = None, expected_version: str | None = None) -> dict:
    info = audit_wav(audio) if audio else {}
    return _verify_lyrics(lyrics_dir_or_file, expected_song_id, info, expected_version)


def _verify_lyrics(lyrics_dir_or_file, expected_song_id, audio_info, expected_version):
    folder = lyrics_dir_or_file if lyrics_dir_or_file.is_dir() else lyrics_dir_or_file.parent
    path = folder / "Lyrics.md" if folder == lyrics_dir_or_file else lyrics_dir_or_file
    try:
        siblings = sorted(p.name for p in folder.iterdir()
                          if "lyrics" in p.name.casefold() and p.suffix.casefold() == ".md")
        if len(siblings) > 1:
            return {"status": "DUPLICATE_ERROR", "count": len(siblings), "files": siblings}
        if not path.is_file():
            return {"status": "MISSING", "count": 0}
        if path.name != "Lyrics.md" or path.is_symlink() or siblings != ["Lyrics.md"]:
            return {"status": "NEEDS_FIX", "count": len(siblings)}
        text = path.read_text(encoding="utf-8")
    except (OSError, ValueError):
        return {"status": "NEEDS_FIX", "error": "Unreadable lyrics"}

    sections = re.split(r"(?m)^## Timestamped Lyrics$|^(?=\[)", text, maxsplit=1)
    if len(sections) != 2:
        return {"status": "NEEDS_FIX", "error": "Missing timestamped lyrics", "count": 1}
    header, body = sections

    def field(name):
        values = re.findall(rf"(?m)^(?:- )?{name}:[ \t]*(.*)$", header)
        return values[0] if len(values) == 1 else ""

    song_id = field("song_id")
    version = field("source_version")
    song_ok = bool(re.fullmatch(r"CAT-[0-9]{3}", song_id) and song_id == expected_song_id)
    version_ok = bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", version)
                      and (expected_version is None or version == expected_version))
    digest = field("source_sha256")
    try:
        datetime.fromisoformat(field("updated_at"))
    except ValueError:
        return {"status": "NEEDS_FIX", "error": "Missing or invalid updated_at", "count": 1}
    audio_ok = bool(re.fullmatch(r"[0-9a-f]{64}", digest) and digest == audio_info.get("sha256"))

    lines = [line for line in body.splitlines() if line.strip()]
    duration = audio_info.get("duration_sec", 0)
    timestamp_count = 0
    for line in lines:
        match = re.fullmatch(r"\[([0-9]{2}):([0-5][0-9])\.([0-9]{2})\] +\S.*", line)
        if match:
            minutes, seconds, fraction = map(int, match.groups())
            if minutes * 60 + seconds + fraction / 100 < duration:
                timestamp_count += 1
    flags = re.findall(r"\[UNCERTAIN\]|\[TIMING_PENDING\]", text)
    valid = (song_ok and version_ok and audio_ok and "wav_error" not in audio_info and lines and not flags
             and len(lines) == timestamp_count and field("lyrics_status") in {"DRAFT", "VERIFIED", "COMPLETE"})
    return {
        "status": "VERIFIED" if valid else "NEEDS_FIX",
        "file": path.name,
        "count": 1,
        "has_song_id": song_ok,
        "has_source_version": version_ok,
        "source_hash_matches": audio_ok,
        "timestamp_count": timestamp_count,
        "uncertain_flag_count": len(flags),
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
    ap.add_argument("--source-version")
    args = ap.parse_args()
    audio = audit_wav(Path(args.audio))
    out = {
        "agent": "COS",
        "mode": "verify_only_no_duplicate_lyrics",
        "audio": audio,
        "lyrics": _verify_lyrics(Path(args.lyrics), args.song_id, audio, args.source_version),
        "hit_scoring_performed": False,
    }
    print(json.dumps(out, indent=2))
    audio_ok = out["audio"].get("exists") and "wav_error" not in out["audio"]
    sys.exit(0 if audio_ok and out["lyrics"]["status"] == "VERIFIED" else 1)

if __name__ == "__main__":
    main()
