#!/usr/bin/env python3
"""Inspect COS onboarding state for Nikó's 6 accounts without requesting or storing credentials."""
import json
import sys
from pathlib import Path

REQUIRED_ACCOUNTS = [
    {"platform": "UnitedMasters", "owner": "COS", "shared_with": [], "required_scope": "read_only_releases_and_analytics", "signin_url": "https://unitedmasters.com/login"},
    {"platform": "Spotify for Artists", "owner": "COS", "shared_with": [], "required_scope": "read_only_analytics", "signin_url": "https://artists.spotify.com/"},
    {"platform": "Apple Music for Artists", "owner": "COS", "shared_with": [], "required_scope": "read_only_analytics", "signin_url": "https://artists.apple.com/"},
    {"platform": "TikTok", "owner": "COS", "shared_with": ["Shakir"], "required_scope": "read_only_analytics_and_drafts", "signin_url": "https://www.tiktok.com/login"},
    {"platform": "Instagram", "owner": "COS", "shared_with": ["Shakir"], "required_scope": "read_only_analytics_and_drafts", "signin_url": "https://www.instagram.com/accounts/login/"},
    {"platform": "YouTube", "owner": "COS", "shared_with": ["Shakir"], "required_scope": "read_only_analytics_and_drafts", "signin_url": "https://studio.youtube.com/"},
]

FORBIDDEN_KEYS = {"password", "token", "access_token", "refresh_token", "api_key", "secret", "cookie", "recovery_code"}

def check_accounts(state: dict | None = None) -> dict:
    existing = (state or {}).get("connections", {})
    results = []
    secrets_detected = []

    for acct in REQUIRED_ACCOUNTS:
        name = acct["platform"]
        rec = existing.get(name, {})
        # Reject any credential storage attempts
        bad_keys = [k for k in rec.keys() if k.lower() in FORBIDDEN_KEYS]
        if bad_keys:
            secrets_detected.append({"platform": name, "forbidden_keys": bad_keys})
        status = rec.get("status", "NOT_CONNECTED")
        verified_artist = rec.get("artist_account_confirmed") == "Nikó"
        if status in {"CONNECTED_READ_ONLY", "VERIFIED"} and not verified_artist:
            status = "PERMISSION_GAP"
        results.append({
            "platform": name,
            "owner": acct["owner"],
            "shared_with": acct["shared_with"],
            "required_scope": acct["required_scope"],
            "status": status,
            "artist_account_confirmed": rec.get("artist_account_confirmed"),
            "missing_permissions": rec.get("missing_permissions", [] if verified_artist else ["owner_auth_and_account_verification"]),
            "next_action": "Reuse approved connection" if status in {"CONNECTED_READ_ONLY", "VERIFIED"} else f"Present official connector card or open {acct['signin_url']} for Jacob to sign in",
            "credentials_stored": False if not bad_keys else True,
        })

    return {
        "agent": "COS",
        "gate": "G0",
        "all_connected": all(r["status"] in {"CONNECTED_READ_ONLY", "VERIFIED"} for r in results),
        "secrets_detected": secrets_detected,
        "accounts": results,
    }

def main():
    state_path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path and state_path.exists() else {}
    report = check_accounts(state)
    print(json.dumps(report, indent=2))
    sys.exit(1 if report["secrets_detected"] else 0)

if __name__ == "__main__":
    main()
