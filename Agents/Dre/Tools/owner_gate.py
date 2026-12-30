"""Offline distribution. Keep identical copies in Dre and Simone Tools."""
import hashlib
import re
from pathlib import Path

GATES = {
    "G0": {"connect", "expand_scope"},
    "G1": {"lock_visual"},
    "G2": {"export_master", "file_master"},
    "G3": {"publish", "schedule", "launch", "upload", "release_date", "next_single", "share", "spend"},
    "GUARD": {"rename", "delete", "bulk_reconcile"},
}


def authenticated_decision(*, actor=None, action=None):
    """No trusted runtime adapter installed. Never read this from a receipt or file."""
    return None


def authorized(approval, gate, song_id, asset_path, version, sha256, action, destination, **extra):
    if not isinstance(approval, dict) or not isinstance(gate, str) or gate == "G2":
        return False  # G2 always requires the complete two-asset contract.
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


G2_OPERATIONS = {"Dre": "export_master", "Simone": "file_master"}
G2_SCOPE = "official master export & internal filing"


def g2_authorized(approval, actor, action, song_id, version, master, digest, lyrics, destination,
                  lyrics_destination=None, *, receipt=None, filing_lyrics_hash=None):
    """Match one current runtime decision to an exact operation or its receipt.

    A runtime must independently authenticate the caller and the owner's decision.
    Actor and action are expected constraints, never proof of identity.
    """
    if (not isinstance(approval, dict) or not isinstance(actor, str) or actor not in G2_OPERATIONS
            or G2_OPERATIONS[actor] != action or approval.get("required") is not True):
        return False
    candidate = approval.get("approved_asset_path")
    exported = approval.get("approved_export_destination")
    filed = approval.get("approved_master_destination")
    filed_lyrics = approval.get("approved_lyrics_destination")
    lyric_hash = approval.get("approved_lyrics_sha256")
    paths = [candidate, exported, filed, lyrics, filed_lyrics]
    if not all(isinstance(s, str) and s.strip() for s in [song_id, version, digest, lyric_hash, *paths]):
        return False
    if (not all(re.fullmatch("[a-f0-9]{64}", h) for h in (digest, lyric_hash))
            or len(set(paths)) != len(paths) or not all(Path(p).is_absolute() for p in paths)
            or Path(lyrics).name != "Lyrics.md" or Path(filed_lyrics).name != "Lyrics.md"):
        return False
    exporting = actor == "Dre"
    if not exporting and receipt is None and filing_lyrics_hash != lyric_hash:
        return False
    if (master != (candidate if exporting else exported)
            or destination != (exported if exporting else filed)
            or lyrics_destination != (None if exporting else filed_lyrics)):
        return False
    expected = dict(required=True, gate="G2", status="APPROVED", approved_by="Jacob",
                    approved_scope=G2_SCOPE, approved_operations=G2_OPERATIONS,
                    approved_song_id=song_id, approved_version=version,
                    approved_asset_path=candidate, approved_sha256=digest,
                    approved_lyrics_path=lyrics, approved_lyrics_sha256=lyric_hash,
                    approved_export_destination=exported, approved_master_destination=filed,
                    approved_lyrics_destination=filed_lyrics)
    purpose = "validate_" + action if receipt is not None else action
    if approval != expected or authenticated_decision(actor=actor, action=purpose) != expected:
        return False

    def ref(path, sha):
        return dict(path=path, version=version, sha256=sha)

    sources = [ref(master, digest), ref(lyrics, lyric_hash)]
    outputs = [ref(destination, digest), ref(lyrics if exporting else filed_lyrics, lyric_hash)]
    if receipt is not None:
        if (receipt["receiver"] != ("Simone" if exporting else "Dre")
                or receipt["source_refs"] != sources or receipt["output_refs"] != outputs):
            return False

    # Only inspect paths after matching the trusted decision. Never follow a redirected asset.
    try:
        if any(str(Path(item["path"]).resolve()) != item["path"] for item in outputs):
            return False
        for item in sources + (outputs if receipt is not None else []):
            path = Path(item["path"])
            if str(path.resolve()) != item["path"] or not path.is_file():
                return False
            sha = hashlib.sha256()
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(65536), b""):
                    sha.update(block)
            if sha.hexdigest() != item["sha256"]:
                return False
        text = Path(lyrics).read_text(encoding="utf-8")
        for key, value in (("song_id", song_id), ("source_version", version)):
            if re.findall(rf"(?m)^(?:- )?{key}: (.+)$", text) != [value]:
                return False
    except (OSError, ValueError, RuntimeError):
        return False
    return True
