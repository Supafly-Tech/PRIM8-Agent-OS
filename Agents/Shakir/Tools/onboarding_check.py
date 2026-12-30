#!/usr/bin/env python3
"""Check Shakir onboarding for TikTok, Instagram, and YouTube — reusing COS approved auth."""
import argparse
import json
from pathlib import Path

PLATFORMS = [
    ("TikTok", "https://www.tiktok.com/login"),
    ("Instagram", "https://www.instagram.com/accounts/login/"),
    ("YouTube", "https://studio.youtube.com/"),
]

def platform_record(connections, name):
    """Resolve casing only for an unambiguous platform record."""
    if not isinstance(connections, dict):
        return {"status": "PERMISSION_GAP"}
    matches = [record for key, record in connections.items() if key.casefold() == name.casefold()]
    if len(matches) > 1:
        return {"status": "PERMISSION_GAP"}
    return matches[0] if matches and isinstance(matches[0], dict) else {}


def check_with_reuse(cos_state: dict | None = None, shakir_state: dict | None = None) -> dict:
    cos_conns = (cos_state or {}).get("connections", {})
    sh_conns = (shakir_state or {}).get("connections", {})
    results = []
    for platform, url in PLATFORMS:
        cos_rec = platform_record(cos_conns, platform)
        if cos_rec.get("status") in ("CONNECTED_READ_ONLY", "VERIFIED") and cos_rec.get("artist_account_confirmed") == "Nikó":
            results.append({
                "platform": platform,
                "status": "REUSED_FROM_COS",
                "duplicate_auth_requested": False,
                "artist_account_confirmed": "Nikó",
                "next_action": "Use shared approved connection (read-only / draft prep)",
            })
            continue
        sh_rec = platform_record(sh_conns, platform)
        status = sh_rec.get("status", "NOT_CONNECTED")
        results.append({
            "platform": platform,
            "status": status,
            "duplicate_auth_requested": False,
            "artist_account_confirmed": sh_rec.get("artist_account_confirmed"),
            "next_action": f"Present official connector card or open {url} for Jacob to sign in",
        })
    return {"agent": "Shakir", "gate": "G0", "platforms": results}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cos-state", default=None)
    args = ap.parse_args()
    state_path = args.cos_state
    try:
        state = {} if state_path is None else json.loads(Path(state_path).read_text(encoding="utf-8"))
        if not isinstance(state, dict) or not isinstance(state.get("connections", {}), dict):
            raise ValueError
        if any(not isinstance(record, dict) for record in state.get("connections", {}).values()):
            raise ValueError
    except (OSError, ValueError, RecursionError):
        print(json.dumps({"status": "UNAVAILABLE", "error": "Cannot read a valid account state"}))
        raise SystemExit(1)
    print(json.dumps(check_with_reuse(state), indent=2))

if __name__ == "__main__":
    main()
