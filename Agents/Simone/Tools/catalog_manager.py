#!/usr/bin/env python3
"""Simone catalog manager: idempotent intake, SHA-256 dedupe, rename protection, and approved asset filing."""
import hashlib
import json
import re
import shutil
import os
import tempfile
import unicodedata
from pathlib import Path

import owner_gate

RETIRED_SONG_IDS = {"CAT-007", "CAT-012"}  # never reused: Knowledge/catalog_standards.md
OS_JUNK_FILES = {".ds_store", "desktop.ini", "thumbs.db"}  # made by Mac, Windows or Drive

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def normalize_title(title: str) -> str:
    """Duplicate key: letters and numbers in any script, with their accents and vowel marks."""
    folded = unicodedata.normalize("NFC", title.casefold())
    key = []
    keep = False
    for ch in folded:
        kind = unicodedata.category(ch)[0]
        keep = kind in "LN" or (kind == "M" and keep)  # drops marks that sit on symbols
        if keep or ch in "#+":
            key.append(ch)
    # A title with no letters or numbers is compared as written, ignoring spacing.
    return "".join(key) or "".join(folded.split())

def load_ledger(path: Path) -> dict:
    # Only explicitly initialized local fixtures may start with an empty ledger.
    return json.loads(path.read_text(encoding="utf-8"))

def save_ledger(path: Path, ledger: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "ledger.json"
        staged.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
        os.replace(staged, path)

def intake_song(ledger: dict, task_id: str, title: str, source_file: Path, catalog_root: Path) -> dict:
    """Local fixture catalogs only. An abandoned lock requires manual reconciliation."""
    try:
        if not title.strip() or any(unicodedata.category(c) == "Cf" for c in title):
            return {"status": "BLOCKED", "error": "Review empty or invisible title characters"}
        catalog_root.mkdir(parents=True, exist_ok=True)
        if catalog_root.is_symlink():
            raise ValueError
        lock = catalog_root / ".intake-lock"
        lock.mkdir()
        try:
            songs = ledger["songs"]
            if (type(ledger["next_cat_num"]) is not int or ledger["next_cat_num"] < 1
                    or not isinstance(ledger["seen_task_ids"], list) or not isinstance(songs, dict)):
                raise ValueError
            for key, record in songs.items():
                if not re.fullmatch(r"CAT-[0-9]{3}", key) or record["song_id"] != key:
                    raise ValueError
                if "folder" in record and (not Path(record["folder"]).is_dir()
                                           or Path(record["folder"]).parent.absolute() != catalog_root.absolute()):
                    raise ValueError
            for entry in catalog_root.iterdir():
                if entry == lock or (entry.name.casefold() in OS_JUNK_FILES
                                     and entry.is_file() and not entry.is_symlink()):
                    continue
                key = entry.name.split("_", 1)[0]
                if (entry.is_symlink() or not entry.is_dir() or key not in songs
                        or Path(songs[key]["folder"]).absolute() != entry.absolute()):
                    raise ValueError
            return _intake_locked(ledger, task_id, title, source_file, catalog_root)
        finally:
            lock.rmdir()
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {"status": "BLOCKED", "error": "Catalog busy, unreadable or inconsistent. Reconcile before retry."}


def _intake_locked(ledger, task_id, title, source_file, catalog_root):
    if task_id in ledger["seen_task_ids"]:
        return {"status": "IDEMPOTENT_SKIP", "task_id": task_id, "reason": "task_id already processed"}
    if not source_file.exists():
        return {"status": "FAILED", "task_id": task_id, "error": f"Source file missing: {source_file}"}

    digest = sha256_file(source_file)
    norm_title = normalize_title(title)
    for cat_id, rec in ledger["songs"].items():
        if rec["source_sha256"] == digest:
            return {"status": "DUPLICATE_DETECTED", "existing_song_id": cat_id, "match": "sha256"}
        if normalize_title(rec["title"]) == norm_title:
            return {"status": "DUPLICATE_DETECTED", "existing_song_id": cat_id, "match": "title"}

    cat_num = max(ledger["next_cat_num"], 1 + max((int(k[4:]) for k in ledger["songs"]), default=0))
    taken = RETIRED_SONG_IDS | ledger["songs"].keys()  # a stale counter must not replace a record
    while f"CAT-{cat_num:03d}" in taken:
        cat_num += 1
    if cat_num > 999:
        raise ValueError
    song_id = f"CAT-{cat_num:03d}"
    song_dir = catalog_root / f"{song_id}_{re.sub(r'[^A-Za-z0-9_-]+', '_', title.strip())}"
    song_dir.mkdir()
    for sub in ["Audio/Stems", "Audio/Mixes", "Audio/Masters", "Song Assets", "Promos/Clips", "Promos/Pics", "Promos/Posts", "Release Pack"]:
        (song_dir / sub).mkdir(parents=True, exist_ok=True)

    ledger["next_cat_num"] = cat_num + 1
    ledger["songs"][song_id] = {
        "song_id": song_id,
        "title": title,
        "source_file": str(source_file),
        "source_sha256": digest,
        "folder": str(song_dir),
        "status": "QUEUED",
        "isrc": None,
        "upc": None,
    }
    ledger["seen_task_ids"].append(task_id)
    return {"status": "OK", "song_id": song_id, "folder": str(song_dir), "source_sha256": digest}

def safe_rename_check(path: Path, new_name: str, owner_approved: bool = False) -> dict:
    has_work = path.exists() and (path.is_file() or any(path.iterdir()))
    if has_work or path.is_symlink():
        return {
            "allowed": False,
            "status": "APPROVAL_REQUIRED",
            "reason": f"Path '{path.name}' already contains work. Ask Jacob before renaming to '{new_name}'.",
        }
    return {"allowed": True, "status": "APPROVED_TO_RENAME"}

def file_approved_outputs(ledger: dict, song_id: str, master_wav: Path, lyrics_md: Path, approval: dict) -> dict:
    if song_id not in ledger["songs"]:
        return {"status": "FAILED", "error": f"Unknown song_id: {song_id}"}
    if not master_wav.exists() or not lyrics_md.exists():
        return {"status": "FAILED", "error": "Master WAV or Lyrics.md missing"}

    master_sha = sha256_file(master_wav)
    if not isinstance(approval, dict) or approval.get("status") != "APPROVED" or approval.get("approved_by") != "Jacob":
        return {"status": "BLOCKED", "error": "Gate G2 listening approval by Jacob is required before filing official master"}
    if approval.get("approved_sha256") != master_sha:
        return {"status": "BLOCKED", "error": "Approval invalidated: master WAV SHA-256 does not match approved_sha256"}

    try:
        lyrics_text = lyrics_md.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return {"status": "BLOCKED", "error": "Unreadable Lyrics.md"}
    if not re.search(rf"(?m)^(?:- )?song_id: {re.escape(song_id)}[ \t]*$", lyrics_text):
        return {"status": "FAILED", "error": f"Lyrics.md does not reference {song_id}"}

    song_dir = Path(ledger["songs"][song_id]["folder"]).absolute()
    master_dest = song_dir / "Audio/Masters" / master_wav.name
    lyrics_dest = song_dir / "Song Assets" / "Lyrics.md"

    lyrics_digest = sha256_file(lyrics_md)
    if not owner_gate.g2_authorized(
        approval, "Simone", "file_master", song_id, approval.get("approved_version"),
        str(master_wav.absolute()), master_sha, str(lyrics_md.absolute()),
        str(master_dest), str(lyrics_dest), filing_lyrics_hash=lyrics_digest
    ):
        return {"status": "BLOCKED", "error": "Authenticated exact G2 decision unavailable"}

    entry = {
        "song_id": song_id,
        "master_dest": str(master_dest),
        "master_sha256": master_sha,
        "lyrics_dest": str(lyrics_dest),
        "lyrics_sha256": lyrics_digest,
        "approved_version": approval.get("approved_version"),
    }
    replay = entry in ledger["filed_assets"]
    for dest, digest in ((master_dest, master_sha), (lyrics_dest, lyrics_digest)):
        if dest.is_symlink() or ((replay or dest.exists()) and
                                (not dest.is_file() or sha256_file(dest) != digest)):
            return {"status": "BLOCKED", "error": "Missing or conflicting filed asset"}
    if replay:
        return {"status": "IDEMPOTENT_SKIP", **entry}

    for source, dest, digest in ((master_wav, master_dest, master_sha), (lyrics_md, lyrics_dest, lyrics_digest)):
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            staged = Path(tmp) / "asset"
            shutil.copy2(source, staged)
            if sha256_file(staged) != digest:
                return {"status": "BLOCKED", "error": "Source changed"}
            try:
                os.link(staged, dest)
            except FileExistsError:
                if dest.is_symlink() or not dest.is_file() or sha256_file(dest) != digest:
                    return {"status": "BLOCKED", "error": "Destination conflict"}

    # Readback verification
    if sha256_file(master_dest) != master_sha:
        return {"status": "FAILED", "error": "Post-copy SHA-256 readback mismatch on master WAV"}

    lyrics_sha = sha256_file(lyrics_dest)
    if lyrics_sha != lyrics_digest:
        return {"status": "FAILED", "error": "Lyrics readback mismatch"}
    ledger["filed_assets"].append(entry)
    # The receiving agent still has to accept the filing receipt.
    ledger["songs"][song_id]["status"] = "READY FOR REVIEW"
    return {"status": "ACCEPTED", **entry}

if __name__ == "__main__":
    print(json.dumps({"usage": "Call intake_song(ledger, task_id, title, source_file, catalog_root) from Python. See Simone/AGENTS.md."}))
