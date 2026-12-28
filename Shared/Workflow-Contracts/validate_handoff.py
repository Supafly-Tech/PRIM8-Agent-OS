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

SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{16,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"(?i)(password|api_key|access_token|secret_key)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{8,}"),
]

def scan_for_secrets(obj) -> List[str]:
    text = json.dumps(obj)
    hits = []
    for pat in SECRET_PATTERNS:
        if pat.search(text):
            hits.append(f"Potential secret detected matching pattern: {pat.pattern}")
    return hits

def validate_handoff(receipt: Dict, seen_task_ids: Set[str] | None = None) -> Tuple[bool, List[str]]:
    errors: List[str] = []
    if not isinstance(receipt, dict):
        return False, ["Receipt must be a JSON object"]

    for field in REQUIRED_FIELDS:
        if field not in receipt:
            errors.append(f"Missing required field: {field}")

    if errors:
        return False, errors

    if seen_task_ids is not None and receipt["task_id"] in seen_task_ids:
        errors.append(f"Duplicate task_id rejected (idempotency): {receipt['task_id']}")

    if receipt["sender"] not in VALID_AGENTS:
        errors.append(f"Invalid sender: {receipt['sender']}")
    if receipt["receiver"] not in VALID_AGENTS:
        errors.append(f"Invalid receiver: {receipt['receiver']}")
    if receipt["status"] not in VALID_STATUSES:
        errors.append(f"Invalid status: {receipt['status']}")

    approval = receipt["approval"]
    if not isinstance(approval, dict) or approval.get("status") not in VALID_APPROVAL_STATUSES:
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
    if not isinstance(ack, dict) or ack.get("state") not in VALID_ACK_STATES:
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
