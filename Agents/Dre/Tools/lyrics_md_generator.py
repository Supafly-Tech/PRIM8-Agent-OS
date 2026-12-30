#!/usr/bin/env python3
"""Create or update ONE canonical timestamped Lyrics.md with provenance and uncertainty flags."""
import hashlib
import os
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def generate_lyrics_md(
    output_dir: Path,
    song_id: str,
    title: str,
    source_audio: Path,
    source_version: str,
    lines: list[dict],
    timing_change_note: str | None = None,
) -> dict:
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / "Lyrics.md"
    src_sha = sha256_file(source_audio) if source_audio.exists() else "UNAVAILABLE"
    now = datetime.now(ZoneInfo("America/Los_Angeles"))

    md = [
        f"# {title} — Lyrics",
        "",
        f"- song_id: {song_id}",
        f"- source_version: {source_version}",
        f"- source_audio: {source_audio.name}",
        f"- source_sha256: {src_sha}",
        f"- updated_at: {now.isoformat()}",
    ]
    if timing_change_note:
        md.append(f"- timing_update_note: {timing_change_note}")
    md.extend(["", "## Timestamped Lyrics", ""])

    uncertain_count = 0
    for item in lines:
        ts = item.get("timestamp") or "[TIMING_PENDING]"
        if ts != "[TIMING_PENDING]" and not ts.startswith("["):
            ts = f"[{ts}]"
        text = item.get("text", "").strip()
        flags = []
        if item.get("uncertain_word"):
            flags.append("[UNCERTAIN]")
        if item.get("uncertain_timing"):
            flags.append("[TIMING_PENDING]")
        if flags:
            uncertain_count += 1
        suffix = (" " + " ".join(flags)) if flags else ""
        md.append(f"{ts} {text}{suffix}")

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
        "line_count": len(lines),
        "flagged_uncertain_lines": uncertain_count,
        "duplicate_created": False,
        "backup": str(backup) if backup else None,
    }

if __name__ == "__main__":
    print(json.dumps({"tool": "dre_lyrics_md_generator", "status": "ready"}))
