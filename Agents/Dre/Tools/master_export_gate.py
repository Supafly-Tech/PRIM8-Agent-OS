#!/usr/bin/env python3
"""Enforce Jacob's exact-version listening approval (Gate G2) before official WAV export."""
import hashlib
import json
import os
import shutil
import tempfile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audio_qc

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def export_official_master(candidate_wav: Path, export_dir: Path, version: str, approval: dict) -> dict:
    if not candidate_wav.exists():
        return {"exported": False, "status": "FAILED", "error": "Candidate WAV missing"}
    candidate_sha = sha256_file(candidate_wav)

    if approval.get("status") != "APPROVED" or approval.get("approved_by") != "Jacob":
        return {"exported": False, "status": "BLOCKED", "error": "Gate G2 listening approval from Jacob is required before official master export"}
    if approval.get("approved_sha256") != candidate_sha or approval.get("approved_version") != version:
        return {"exported": False, "status": "INVALIDATED", "error": "Approval does not match exact candidate version/SHA-256"}

    export_dir.mkdir(parents=True, exist_ok=True)
    dest = export_dir / f"{candidate_wav.stem}_OFFICIAL_{version}.wav"
    with tempfile.TemporaryDirectory(dir=export_dir) as staging_dir:
        staged = Path(staging_dir) / "candidate.wav"
        shutil.copy2(candidate_wav, staged)
        if sha256_file(staged) != candidate_sha:
            return {"exported": False, "status": "INVALIDATED", "error": "Candidate changed during export"}
        if not audio_qc.analyze_wav(staged).get("technical_pass"):
            return {"exported": False, "status": "BLOCKED", "error": "Technical QC failed or unmeasured"}
        try:
            # Publish the complete, checked file only if the name is still free.
            os.link(staged, dest)
        except FileExistsError:
            if dest.is_symlink() or not dest.is_file() or sha256_file(dest) != candidate_sha:
                return {"exported": False, "status": "BLOCKED", "error": "Conflicting official master already exists"}
        except OSError as exc:
            return {"exported": False, "status": "FAILED", "error": f"Cannot publish official master: {exc}"}
    return {
        "exported": True,
        "status": "APPROVED",
        "dest": str(dest),
        "version": version,
        "sha256": sha256_file(dest),
    }

if __name__ == "__main__":
    print(json.dumps({"tool": "dre_master_export_gate", "status": "ready"}))
