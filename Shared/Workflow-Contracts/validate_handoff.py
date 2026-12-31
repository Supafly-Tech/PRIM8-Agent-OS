#!/usr/bin/env python3
"""Validate PRIM8 handoff receipts (schema, listed files, idempotency, exact-version approval lock, secret scan)."""
import argparse
import datetime as dt
import hashlib
import json
import owner_gate
import re
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple

VALID_AGENTS = {"COS", "Simone", "Dre", "Shakir", "Jacob"}
VALID_STATUSES = {"QUEUED", "IN PROGRESS", "READY FOR REVIEW", "APPROVED", "COMPLETE", "BLOCKED", "FAILED"}
VALID_APPROVAL_STATUSES = {"NOT_REQUIRED", "PENDING", "APPROVED", "REJECTED", "INVALIDATED"}
VALID_ACK_STATES = {"PENDING", "ACCEPTED", "REJECTED"}
REQUIRED_FIELDS = [
    "task_id", "song_id", "sender", "receiver", "status",
    "timestamp", "timezone", "source_refs", "output_refs",
    "checks_performed", "next_step", "deliverable",
    "missing_inputs", "blockers", "approval", "acknowledgment"
]
ID_FIELDS = ["task_id", "song_id"]
LIST_FIELDS = ["source_refs", "output_refs", "checks_performed", "missing_inputs", "blockers"]
STRING_FIELDS = ["timestamp", "timezone", "next_step", "deliverable"]
# Compared after key_name(). Must match FORBIDDEN_KEYS in Agents/COS/Tools/onboarding_check.py.
SECRET_KEYS = {
    "password", "apikey", "accesstoken", "refreshtoken", "secret", "secretkey", "clientsecret",
    "token", "authtoken", "recoverycode", "recoverycodes", "cookie", "cookies",
}

SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{16,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"(?i)(password|api_key|access_token|secret_key)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{8,}"),
]

def key_name(key) -> str:
    return re.sub(r"[_\- ]", "", str(key).lower())

def scan_for_secret_fields(obj) -> List[str]:
    """Flag any value but null, a boolean or an empty one under a secret key name. Never include the value."""
    hits = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key_name(key) in SECRET_KEYS and value not in (None, "", [], {}) and not isinstance(value, bool):
                hits.append(f"Potential secret detected in JSON field: {str(key).lower()}")
            hits.extend(scan_for_secret_fields(value))
    elif isinstance(obj, list):
        for item in obj:
            hits.extend(scan_for_secret_fields(item))
    return hits

def is_one_of(value, allowed: Set[str]) -> bool:
    return isinstance(value, str) and value in allowed

def scan_for_secrets(obj) -> List[str]:
    text = json.dumps(obj)
    hits = []
    for pat in SECRET_PATTERNS:
        if pat.search(text):
            hits.append(f"Potential secret detected matching pattern: {pat.pattern}")
    return hits + scan_for_secret_fields(obj)

def files_expected(receipt: Dict) -> bool:
    """A blocked, queued or rejected handoff may honestly point at files that are missing or wrong."""
    ack = receipt.get("acknowledgment")
    state = ack.get("state") if isinstance(ack, dict) else None
    if state == "ACCEPTED" or receipt.get("status") == "COMPLETE":
        return True
    return state != "REJECTED" and receipt.get("status") not in ("QUEUED", "BLOCKED", "FAILED")

def _version_numbers(text: str) -> Set[int]:
    return {int(n) for n in re.findall(r"(?i)(?<![a-z0-9])v([0-9]+)(?![a-z0-9])", text)}

def _header(text: str, key: str) -> List[str]:
    return re.findall(rf"(?m)^(?:- )?{key}:[ \t]*(.*?)[ \t]*$", text)

def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()

def timestamp_error(value, field: str) -> str | None:
    """Validate a supplied clock time; null is handled by the caller for pending acknowledgments."""
    try:
        stamp = dt.datetime.fromisoformat(value)
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError("timezone required")
        if stamp > dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=5):
            return f"{field} is ahead of the computer clock: read it from the clock"
    except (TypeError, ValueError, OverflowError):
        return f"{field} must be an ISO 8601 timestamp with a timezone"
    return None


def resolve_refs(receipt: Dict, allowed_root: str | Path | None):
    """Resolve listed paths before any checker opens their contents."""
    if allowed_root is None:
        return [], ["An allowed root is required for file checks"]
    try:
        root = Path(allowed_root).resolve(strict=True)
        if not root.is_dir():
            return [], ["Allowed root must be an existing directory"]
    except (OSError, ValueError, RuntimeError):
        return [], ["Allowed root must be an existing directory"]

    errors, resolved_refs = [], []
    output_paths = set()
    for field in ("source_refs", "output_refs"):
        for i, ref in enumerate(receipt[field] if isinstance(receipt[field], list) else []):
            name = f"{field}[{i}]"
            if not isinstance(ref, dict) or not all(isinstance(ref.get(k), str) and ref[k].strip()
                                                    for k in ("path", "version", "sha256")):
                errors.append(f"{name}: needs path, version and sha256")
                continue
            path = Path(ref["path"])
            try:
                resolved = path.resolve()
                if not resolved.is_relative_to(root):
                    errors.append(f"{name}: file is outside the allowed root")
                    continue
                if path.is_symlink() or not resolved.is_file():
                    errors.append(f"{name}: file not found")
                    continue
            except (OSError, ValueError, RuntimeError):
                errors.append(f"{name}: file not found or unreadable")
                continue
            if field == "output_refs":
                if resolved in output_paths:
                    errors.append(f"{name}: duplicate output path")
                    continue
                output_paths.add(resolved)
            resolved_refs.append((field, name, ref, resolved))
    return resolved_refs, errors


def verify_files(receipt: Dict, resolved_refs, expected_song_id: str | None = None,
                 expected_version: str | None = None, expected_audio_sha256: str | None = None,
                 *, observed_hashes: Dict[str, str] | None = None) -> List[str]:
    """Check file contents against the receipt and the receiver's assignment."""
    errors = []
    song_id = receipt["song_id"]
    if expected_song_id is not None and song_id != expected_song_id:
        errors.append("Receipt song_id is not the assigned song")

    audio = {"source_refs": set(), "output_refs": set()}
    lyrics = []
    for field, name, ref, resolved in resolved_refs:
        path = Path(ref["path"])
        if field == "output_refs" and expected_version is not None and ref["version"] != expected_version:
            errors.append(f"{name}: output is not the assigned version")
        try:
            sha = file_sha256(resolved)
        except (OSError, ValueError):
            errors.append(f"{name}: file not found or unreadable")
            continue
        if observed_hashes is not None:
            observed_hashes[name] = sha
        if field == "output_refs" and sha == hashlib.sha256(b"").hexdigest():
            errors.append(f"{name}: empty output file")
        if sha != ref["sha256"]:
            errors.append(f"{name}: file does not match its recorded SHA-256")
        if {n.upper() for n in re.findall(r"(?i)(?<![a-z0-9])CAT-[0-9]{3}(?![0-9])", ref["path"])} - {song_id}:
            errors.append(f"{name}: path belongs to a different song")
        named, stated = _version_numbers(path.name), _version_numbers(ref["version"])
        if named and stated and not named & stated:
            errors.append(f"{name}: file name shows a different version")
        suffix = resolved.suffix.lower()
        if suffix == ".wav":
            audio[field].add(sha)
        elif resolved.name.casefold() == "lyrics.md":
            try:
                text = resolved.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                text = ""
            if _header(text, "song_id") != [song_id]:
                errors.append(f"{name}: lyrics are for a different song")
            if _header(text, "source_version") != [ref["version"]]:
                errors.append(f"{name}: lyrics are for a different version")
            lyrics.append((field, name, _header(text, "source_sha256")))
        elif suffix == ".json":
            try:
                data = json.loads(resolved.read_text(encoding="utf-8"))
            except (OSError, ValueError, RecursionError):
                errors.append(f"{name}: unreadable JSON")
                continue
            if isinstance(data, dict) and data.get("song_id") not in (None, song_id):
                errors.append(f"{name}: contents are for a different song")
            if (field == "output_refs" and isinstance(data, dict)
                    and data.get("version") not in (None, ref["version"])):
                errors.append(f"{name}: contents are for a different version")

    sources, outputs = audio["source_refs"], audio["output_refs"]
    output_lyrics = []
    for field, name, header in lyrics:
        if field == "output_refs":
            output_lyrics.append(header)
        if field == "output_refs" and outputs:
            matches = len(header) == 1 and set(header) == outputs
        else:
            available = sources or outputs
            matches = not available or (len(header) == 1 and header[0] in available)
        if not matches:
            errors.append(f"{name}: lyrics were made from different audio")

    if expected_audio_sha256 is not None:
        if outputs:
            matches = outputs == {expected_audio_sha256}
        else:
            matches = (expected_audio_sha256 in sources and bool(output_lyrics)
                       and all(header == [expected_audio_sha256] for header in output_lyrics))
        if not matches:
            errors.append("Output does not match the assigned audio")
    return errors


def validate_handoff(receipt: Dict, seen_task_ids: Set[str] | None = None, *, check_files: bool | None = None,
                     expected_song_id: str | None = None, expected_version: str | None = None,
                     expected_audio_sha256: str | None = None,
                     allowed_root: str | Path | None = None,
                     observed_hashes: Dict[str, str] | None = None) -> Tuple[bool, List[str]]:
    """Require the receiver's allowed root whenever the receipt needs file checks."""
    errors: List[str] = []
    if not isinstance(receipt, dict):
        return False, ["Receipt must be a JSON object"]

    errors.extend(scan_for_secrets(receipt))
    for field in REQUIRED_FIELDS:
        if field not in receipt:
            errors.append(f"Missing required field: {field}")

    if any(field not in receipt for field in REQUIRED_FIELDS):
        return False, errors

    for field in ID_FIELDS:
        if not isinstance(receipt[field], str) or len(receipt[field]) < 3:
            errors.append(f"{field} must be a string of 3 or more characters")
    for field in LIST_FIELDS:
        if not isinstance(receipt[field], list):
            errors.append(f"{field} must be a list")
    for field in STRING_FIELDS:
        if not isinstance(receipt[field], str):
            errors.append(f"{field} must be a string")

    for field in ("action", "destination"):
        if field in receipt and (not isinstance(receipt[field], str) or not receipt[field].strip()):
            errors.append(f"{field} must be a nonempty string")

    task_id = receipt["task_id"]
    if seen_task_ids is not None and isinstance(task_id, str) and task_id in seen_task_ids:
        errors.append("Duplicate task_id rejected (idempotency): task_id was already used")

    # A received value may be a secret, so errors name the field and allowed values only.
    for field, allowed in (("sender", VALID_AGENTS), ("receiver", VALID_AGENTS), ("status", VALID_STATUSES)):
        if not is_one_of(receipt[field], allowed):
            errors.append(f"Invalid {field}: must be one of {', '.join(sorted(allowed))}")

    approval = receipt["approval"]
    ack = receipt["acknowledgment"]
    stamp_error = timestamp_error(receipt["timestamp"], "timestamp")
    if stamp_error:
        errors.append(stamp_error)
    if isinstance(ack, dict) and ack.get("timestamp") is not None:
        stamp_error = timestamp_error(ack["timestamp"], "acknowledgment.timestamp")
        if stamp_error:
            errors.append(stamp_error)
    if receipt["sender"] == "Shakir" and isinstance(approval, dict) and approval.get("gate") == "G3":
        listed = receipt.get("public_disclosures")
        if not (isinstance(listed, list) and listed
                and all(isinstance(item, str) and item.strip() for item in listed)):
            errors.append("public_disclosures must list what would become public, for Jacob")
    accepted = receipt["status"] == "COMPLETE" or (isinstance(ack, dict) and ack.get("state") == "ACCEPTED")
    expected = (expected_song_id, expected_version, expected_audio_sha256)
    approved_g2 = (isinstance(approval, dict) and approval.get("status") == "APPROVED"
                   and approval.get("gate") == "G2")
    needs_files = accepted or check_files or approved_g2 or any(value is not None for value in expected)
    if accepted and receipt["status"] != "COMPLETE" and not receipt["output_refs"]:
        errors.append("Expected at least one versioned output for an accepted handoff")
    if needs_files:
        resolved_refs, path_errors = resolve_refs(receipt, allowed_root)
        errors.extend(path_errors)

    if isinstance(approval, dict) and not isinstance(approval.get("required"), bool):
        errors.append("approval.required must be present and a boolean")
    if not isinstance(approval, dict) or not is_one_of(approval.get("status"), VALID_APPROVAL_STATUSES):
        errors.append("Invalid approval object or status")
    else:
        state = approval["status"]
        gate = approval.get("gate")
        terminal = receipt["status"] in ("APPROVED", "COMPLETE")
        refs = receipt["output_refs"]
        if approval.get("required") is False:
            if (state != "NOT_REQUIRED" or gate is not None or receipt.get("gate") is not None
                    or receipt.get("action") != "internal_handoff" or receipt["status"] == "APPROVED"
                    or any(v is not None for k, v in approval.items() if k.startswith("approved_"))):
                errors.append("Only ungated internal handoffs may use NOT_REQUIRED")
        elif (not is_one_of(gate, owner_gate.GATES) or state == "NOT_REQUIRED"
              or receipt.get("gate", gate) != gate or (terminal and state != "APPROVED")):
            errors.append("Invalid gate or approval state")
        if (is_one_of(gate, owner_gate.GATES) and "action" in receipt
                and not is_one_of(receipt["action"], owner_gate.GATES[gate])):
            errors.append("Action does not match approval gate")
        if state == "APPROVED" or receipt["status"] == "COMPLETE":
            if not isinstance(refs, list) or not refs or not all(
                isinstance(ref, dict) and all(isinstance(ref.get(k), str) and ref[k].strip()
                                              for k in ("path", "version", "sha256"))
                and re.fullmatch("[0-9a-f]{64}", ref["sha256"]) for ref in refs
            ):
                errors.append("Expected versioned output with valid SHA-256")
            elif approved_g2 and not errors:
                sources = receipt["source_refs"]
                if (len(refs) != 2 or not isinstance(sources, list) or len(sources) != 2
                        or not all(isinstance(r, dict) for r in sources)
                        or not owner_gate.g2_authorized(
                            approval, receipt["sender"], receipt.get("action"), receipt["song_id"],
                            refs[0]["version"], sources[0].get("path"), refs[0]["sha256"],
                            sources[1].get("path"), receipt.get("destination"),
                            refs[1]["path"] if receipt.get("action") == "file_master" else None,
                            receipt=receipt)):
                    errors.append("Missing authenticated G2 decision or mismatched master and lyrics")
            elif state == "APPROVED" and gate != "G2":
                ref = refs[0]
                if len(refs) != 1 or not owner_gate.authorized(
                    approval, gate, receipt["song_id"], ref.get("path"), ref["version"], ref["sha256"],
                    receipt.get("action"), receipt.get("destination")
                ):
                    errors.append("Missing authenticated owner decision for exact output and action")
            if not receipt["checks_performed"] or receipt["blockers"] or receipt["missing_inputs"]:
                errors.append("Verified output with no outstanding blockers required")
        if state == "APPROVED" and not re.fullmatch("[0-9a-f]{64}", str(approval.get("approved_sha256"))):
            errors.append("Approval must include a valid approved_sha256")

    if not isinstance(ack, dict) or not is_one_of(ack.get("state"), VALID_ACK_STATES):
        errors.append("Invalid acknowledgment object or state")
    elif receipt["status"] == "COMPLETE" and ack.get("state") != "ACCEPTED":
        errors.append("Cannot mark COMPLETE before receiver acknowledgment is ACCEPTED")
    elif ack["state"] == "ACCEPTED" and ack.get("by") != receipt["receiver"]:
        errors.append("Acknowledgment must be by the receiver")

    if needs_files and not errors:
        errors.extend(verify_files(receipt, resolved_refs, *expected, observed_hashes=observed_hashes))

    return (len(errors) == 0), errors

def check_record(receipt, expected, ok: bool, errors: List[str], observed_hashes: Dict[str, str]) -> Dict:
    """What this run really computed. Receivers save this instead of typing a result."""
    record = dict(checked_at=dt.datetime.now().astimezone().isoformat(timespec="seconds"), task_id=None,
                  expected=dict(zip(("song_id", "version", "audio_sha256"), expected)),
                  result="PASS" if ok else "FAIL", errors=errors, files=[])
    if not isinstance(receipt, dict) or scan_for_secrets(receipt):
        return record
    record["task_id"] = receipt.get("task_id")
    for field in ("source_refs", "output_refs"):
        for i, ref in enumerate(receipt.get(field) if isinstance(receipt.get(field), list) else []):
            if not isinstance(ref, dict) or not isinstance(ref.get("path"), str):
                continue
            computed = observed_hashes.get(f"{field}[{i}]")
            record["files"].append(dict(field=field, path=ref["path"], recorded=ref.get("sha256"),
                                        computed=computed, match=computed is not None and computed == ref.get("sha256")))
    return record

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--allowed-root", type=Path, help="test root from your own assignment")
    parser.add_argument("--song-id", help="song number from your own assignment")
    parser.add_argument("--version", help="version from your own assignment")
    parser.add_argument("--audio-sha256", help="audio SHA-256 from your own assignment")
    parser.add_argument("--report", type=Path, help="new file to save the computed check results in")
    args = parser.parse_args()
    path = args.receipt
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        sys.exit("Invalid or unreadable receipt")
    report_path = None
    if args.report is not None:
        try:
            root = args.allowed_root.resolve(strict=True) if args.allowed_root is not None else None
            report_path = args.report.resolve()
            if root is None or not root.is_dir() or not report_path.is_relative_to(root):
                raise ValueError("report outside root")
            # Existing files (including links) are never replaced.
            if args.report.is_symlink():
                raise ValueError("report is a link")
        except (OSError, ValueError, RuntimeError):
            sys.exit("Check record not saved: report must be inside the assigned root")
    observed_hashes = {}
    ok, errs = validate_handoff(
        data, check_files=isinstance(data, dict) and (args.report is not None or files_expected(data)),
        expected_song_id=args.song_id, expected_version=args.version, expected_audio_sha256=args.audio_sha256,
        allowed_root=args.allowed_root, observed_hashes=observed_hashes)
    if report_path is not None:
        record = check_record(data, (args.song_id, args.version, args.audio_sha256), ok, errs, observed_hashes)
        try:
            with report_path.open("x", encoding="utf-8") as stream:
                json.dump(record, stream, indent=2)
        except OSError:
            sys.exit("Check record not saved: use a new file name in an existing folder")
    if ok:
        print(f"PASS: {path.name} passed local checks only. No action authorized.")
        sys.exit(0)
    print(f"FAIL: {path.name}")
    for e in errs:
        print(f"  - {e}")
    sys.exit(1)

if __name__ == "__main__":
    main()
