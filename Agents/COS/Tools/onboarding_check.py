#!/usr/bin/env python3
"""Inspect COS onboarding state for Nikó's 6 accounts without requesting or storing credentials."""
import json
import re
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

# Compared after key_name(). Must match SECRET_KEYS in Shared/Workflow-Contracts/validate_handoff.py.
FORBIDDEN_KEYS = {
    "password", "apikey", "accesstoken", "refreshtoken", "secret", "secretkey", "clientsecret",
    "token", "authtoken", "recoverycode", "recoverycodes", "cookie", "cookies",
}

def key_name(key) -> str:
    return re.sub(r"[_\- ]", "", str(key).lower())

def strip_forbidden(node, path: tuple = ()) -> tuple:
    """Copy of node without credential keys at any depth, plus the path of each removed key (never its value)."""
    if not isinstance(node, (dict, list)):
        return node, []
    kept, found = {}, []
    for key, value in node.items() if isinstance(node, dict) else enumerate(node):
        child_path = (*path, str(key))
        if key_name(key) in FORBIDDEN_KEYS:
            found.append(child_path)
            continue
        kept[key], below = strip_forbidden(value, child_path)
        found.extend(below)
    return (kept if isinstance(node, dict) else list(kept.values())), found

def platform_record(connections, name):
    """Resolve casing only for an unambiguous platform record."""
    if not isinstance(connections, dict):
        return {"status": "PERMISSION_GAP"}
    matches = [record for key, record in connections.items() if key.casefold() == name.casefold()]
    if len(matches) > 1:
        return {"status": "PERMISSION_GAP"}
    return matches[0] if matches and isinstance(matches[0], dict) else {}


def check_accounts(state: dict | None = None) -> dict:
    # Everything below reads the stripped copy, so a credential value cannot be echoed into the report
    clean_state, forbidden_paths = strip_forbidden(state or {})
    existing = clean_state.get("connections", {})
    results = []
    forbidden_by_platform = {}
    for path in forbidden_paths:
        in_record = path[0] == "connections" and len(path) > 2
        platform = path[1] if in_record else None
        forbidden_by_platform.setdefault(platform, []).append(".".join(path[2:] if in_record else path))
    secrets_detected = [{"platform": platform, "forbidden_keys": keys, "credentials_stored": True}
                        for platform, keys in forbidden_by_platform.items()]

    for acct in REQUIRED_ACCOUNTS:
        name = acct["platform"]
        rec = platform_record(existing, name)
        if not isinstance(rec, dict):
            rec = {}
        status = rec.get("status")
        if not isinstance(status, str):
            status = "NOT_CONNECTED"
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
            "credentials_stored": any(k and k.casefold() == name.casefold() for k in forbidden_by_platform),
        })

    return {
        "agent": "COS",
        "gate": "G0",
        "all_connected": all(r["status"] in {"CONNECTED_READ_ONLY", "VERIFIED"} for r in results),
        "secrets_detected": secrets_detected,
        "accounts": results,
    }

def main():
    state_path = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        state = {} if state_path is None else json.loads(Path(state_path).read_text(encoding="utf-8"))
        if not isinstance(state, dict) or not isinstance(state.get("connections", {}), dict):
            raise ValueError
        if any(not isinstance(record, dict) for record in state.get("connections", {}).values()):
            raise ValueError
    except (OSError, ValueError, RecursionError):
        print(json.dumps({"status": "UNAVAILABLE", "error": "Cannot read a valid account state"}))
        raise SystemExit(1)
    report = check_accounts(state)
    print(json.dumps(report, indent=2))
    sys.exit(1 if report["secrets_detected"] else 0)

if __name__ == "__main__":
    main()
