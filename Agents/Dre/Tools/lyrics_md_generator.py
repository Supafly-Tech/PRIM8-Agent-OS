#!/usr/bin/env python3
"""Create or update ONE canonical timestamped Lyrics.md with provenance and uncertainty flags."""
import argparse
import json
import os
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from audio_qc import read_wav_properties, sha256_file

def format_line(item: dict, duration: float) -> tuple[str, bool]:
    text = (item.get("text") or "").strip()
    uncertain = not text or item.get("uncertain_word") or "[UNCERTAIN]" in text
    raw = item.get("timestamp")
    stamp = raw if isinstance(raw, str) else ""
    if stamp.startswith("[") and stamp.endswith("]"):
        stamp = stamp[1:-1]
    match = re.fullmatch(r"([0-9]{2}):([0-5][0-9])\.([0-9]{2})", stamp)
    timed = False
    if match and not item.get("uncertain_timing"):
        minutes, seconds, fraction = map(int, match.groups())
        timed = minutes * 60 + seconds + fraction / 100 < duration
    prefix = f"[{stamp}]" if timed else "[TIMING_PENDING]"
    if uncertain and "[UNCERTAIN]" not in text:
        text = (text + " [UNCERTAIN]").strip()
    return f"{prefix} {text}", bool(uncertain or not timed or "[TIMING_PENDING]" in text)


def generate_lyrics_md(
    output_dir: Path,
    song_id: str,
    title: str,
    source_audio: Path,
    source_version: str,
    lines: list[dict],
    timing_change_note: str | None = None,
) -> dict:
    if not re.fullmatch(r"CAT-[0-9]{3}", song_id) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", source_version):
        raise ValueError("Invalid song ID or source version")
    if not isinstance(lines, list):
        raise ValueError("Expected a JSON array of lyric lines")
    values = [title, source_audio.name, timing_change_note or ""]
    for line in lines:
        if not isinstance(line, dict):
            raise ValueError("Expected a lyric object")
        values.append(line.get("text") or "")
    for value in values:
        if not isinstance(value, str) or "\n" in value or "\r" in value:
            raise ValueError("Expected single-line metadata and lyrics")
    properties = None
    if source_audio.is_file() and source_audio.suffix.lower() == ".wav":
        properties = read_wav_properties(source_audio)
    duration = properties["duration_sec"] if properties else 0
    formatted = [format_line(item, duration) for item in lines or [{}]]
    uncertain_count = sum(flagged for _, flagged in formatted)
    status = "JACOB_REVIEW_REQUIRED" if uncertain_count else "DRAFT"
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / "Lyrics.md"
    if target.is_symlink() or (target.exists() and source_audio.exists() and target.samefile(source_audio)):
        raise ValueError("Unsafe lyrics destination")
    src_sha = sha256_file(source_audio) if properties else "UNAVAILABLE"
    now = datetime.now(ZoneInfo("America/Los_Angeles"))

    md = [
        f"# {title} — Lyrics",
        "",
        f"- song_id: {song_id}",
        f"- source_version: {source_version}",
        f"- source_audio: {source_audio.name}",
        f"- source_sha256: {src_sha}",
        f"- lyrics_status: {status}",
        f"- updated_at: {now.isoformat()}",
    ]
    if timing_change_note:
        md.append(f"- timing_update_note: {timing_change_note}")
    md.extend(["", "## Timestamped Lyrics", ""])

    md.extend(line for line, _ in formatted)

    backup = None
    if target.exists():
        data = target.read_bytes()
        backup = output_dir / f"Lyrics.md.{now:%Y%m%d-%H%M%S-%f}.bak"
        # "xb" never replaces an earlier backup; any error here stops before the original is touched
        with backup.open("xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    target.write_text("\n".join(md) + "\n", encoding="utf-8")
    return {
        "file": str(target),
        "filename": "Lyrics.md",
        "song_id": song_id,
        "source_version": source_version,
        "source_sha256": src_sha,
        "lyrics_status": status,
        "line_count": len(lines),
        "flagged_uncertain_lines": uncertain_count,
        "duplicate_created": False,
        "backup": str(backup) if backup else None,
    }

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("song_id")
    parser.add_argument("title")
    parser.add_argument("source_audio", type=Path)
    parser.add_argument("source_version")
    parser.add_argument("lines", type=Path, help="JSON array of timestamp and text objects")
    args = parser.parse_args()
    try:
        result = generate_lyrics_md(args.output_dir, args.song_id, args.title, args.source_audio,
                                    args.source_version, json.loads(args.lines.read_text(encoding="utf-8")))
    except (OSError, ValueError, RecursionError) as exc:
        parser.error(str(exc))
    print(json.dumps(result))
