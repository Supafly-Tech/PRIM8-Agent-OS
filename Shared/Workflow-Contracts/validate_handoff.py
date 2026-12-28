#!/usr/bin/env python3
"""Validate PRIM8 handoff receipts (schema, idempotency, exact-version approval lock, secret scan)."""
import json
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
SECRET_KEYS = {
    "password", "api_key", "access_token", "refresh_token", "secret",
    "secret_key", "client_secret", "token", "recovery_code", "cookie",
}

SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{16,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"(?i)(password|api_key|access_token|secret_key)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{8,}"),
]

def scan_for_secret_fields(obj) -> List[str]:
    """Flag non-empty strings stored under a secret key name. Never include the value."""
    hits = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            if str(key).lower() in SECRET_KEYS and isinstance(value, str) and value:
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

    for field in REQUIRED_FIELDS:
        if field not in receipt:
            errors.append(f"Missing required field: {field}")

    if errors:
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

    task_id = receipt["task_id"]
    if seen_task_ids is not None and isinstance(task_id, str) and task_id in seen_task_ids:
        errors.append(f"Duplicate task_id rejected (idempotency): {task_id}")

    # A list or object here may hold a secret, so only string values are echoed.
    for field, allowed in (("sender", VALID_AGENTS), ("receiver", VALID_AGENTS), ("status", VALID_STATUSES)):
        value = receipt[field]
        if not is_one_of(value, allowed):
            shown = value if isinstance(value, str) else "not a string"
            errors.append(f"Invalid {field}: {shown}")

    approval = receipt["approval"]
    if isinstance(approval, dict) and not isinstance(approval.get("required"), bool):
        errors.append("approval.required must be present and a boolean")
    if not isinstance(approval, dict) or not is_one_of(approval.get("status"), VALID_APPROVAL_STATUSES):
        errors.append("Invalid approval object or status")
    else:
        if approval.get("required") and receipt["status"] == "COMPLETE" and approval.get("status") != "APPROVED":
            errors.append("Cannot mark COMPLETE when required approval is not APPROVED")
        if approval.get("status") == "APPROVED":
            if approval.get("approved_by") != "Jacob":
                errors.append("Approval must be granted by Jacob (not an agent)")
            # Exact-version lock check
            digest = approval.get("approved_sha256")
            refs = receipt.get("output_refs")
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
                errors.append("Approval must include a valid approved_sha256")
            elif not isinstance(refs, list) or not any(
                isinstance(ref, dict)
                and isinstance(ref.get("path"), str) and ref["path"].strip()
                and isinstance(ref.get("sha256"), str) and ref["sha256"].lower() == digest.lower()
                for ref in refs
            ):
                errors.append("Approval INVALIDATED: no named output matches approved_sha256")

    ack = receipt["acknowledgment"]
    if not isinstance(ack, dict) or not is_one_of(ack.get("state"), VALID_ACK_STATES):
        errors.append("Invalid acknowledgment object or state")
    elif receipt["status"] == "COMPLETE" and ack.get("state") != "ACCEPTED":
        errors.append("Cannot mark COMPLETE before receiver acknowledgment is ACCEPTED")

    errors.extend(scan_for_secrets(receipt))
    return (len(errors) == 0), errors

def main():
    if len(sys.argv) != 2:
        print("Usage: python3 validate_handoff.py <receipt.json>", file=sys.stderr)
        sys.exit(2)
    path = Path(sys.argv[1])
    data = json.loads(path.read_text(encoding="utf-8"))
    ok, errs = validate_handoff(data)
    if ok:
        print(f"PASS: {path.name} is valid.")
        sys.exit(0)
    print(f"FAIL: {path.name}")
    for e in errs:
        print(f"  - {e}")
    sys.exit(1)

if __name__ == "__main__":
    main()
