"""Offline distribution. Keep identical copies in Dre and Simone Tools."""
import re

GATES = {
    "G0": {"connect", "expand_scope"},
    "G1": {"lock_visual"},
    "G2": {"export_master", "file_master"},
    "G3": {"publish", "schedule", "launch", "upload", "release_date", "next_single", "share", "spend"},
    "GUARD": {"rename", "delete", "bulk_reconcile"},
}


def authenticated_decision():
    """No trusted runtime adapter installed. Never read this from a receipt or file."""
    return None


def authorized(approval, gate, song_id, asset_path, version, sha256, action, destination, **extra):
    binding = dict(song_id=song_id, asset_path=asset_path, version=version, sha256=sha256,
                   action=action, destination=destination, scope=approval.get("approved_scope"), **extra)
    if not all(isinstance(v, str) and v.strip() for v in [gate, *binding.values()]):
        return False
    if action not in GATES.get(gate, ()) or not re.fullmatch("[0-9a-f]{64}", sha256):
        return False
    expected = dict(required=True, status="APPROVED", approved_by="Jacob", gate=gate,
                    **{"approved_" + key: value for key, value in binding.items()})
    return (approval.get("required") is True and approval == expected
            and authenticated_decision() == expected)
