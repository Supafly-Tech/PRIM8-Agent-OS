#!/usr/bin/env python3
"""Validate PRIM8 handoff receipts (schema, idempotency, exact-version approval lock, secret scan)."""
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

def validate_handoff(receipt: Dict, seen_task_ids: Set[str] | None = None) -> Tuple[bool, List[str]]:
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
            elif state == "APPROVED" and gate == "G2":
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
            elif state == "APPROVED":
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

    ack = receipt["acknowledgment"]
    if not isinstance(ack, dict) or not is_one_of(ack.get("state"), VALID_ACK_STATES):
        errors.append("Invalid acknowledgment object or state")
    elif receipt["status"] == "COMPLETE" and ack.get("state") != "ACCEPTED":
        errors.append("Cannot mark COMPLETE before receiver acknowledgment is ACCEPTED")
    elif ack["state"] == "ACCEPTED" and ack.get("by") != receipt["receiver"]:
        errors.append("Acknowledgment must be by the receiver")

    return (len(errors) == 0), errors

def main():
    if len(sys.argv) != 2:
        print("Usage: python3 validate_handoff.py <receipt.json>", file=sys.stderr)
        sys.exit(2)
    path = Path(sys.argv[1])
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        sys.exit("Invalid or unreadable receipt")
    ok, errs = validate_handoff(data)
    if ok:
        print(f"PASS: {path.name} passed local checks only. No action authorized.")
        sys.exit(0)
    print(f"FAIL: {path.name}")
    for e in errs:
        print(f"  - {e}")
    sys.exit(1)

if __name__ == "__main__":
    main()
