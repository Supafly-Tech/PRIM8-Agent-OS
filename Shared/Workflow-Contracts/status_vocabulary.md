# Status Vocabulary & Lifecycle Rules

Standard transitions:
`QUEUED` → `IN PROGRESS` → `READY FOR REVIEW` → `APPROVED` → `COMPLETE`

Exception states (reachable from any active state):
- `BLOCKED` — waiting on missing input, owner decision/auth, or external tool
- `FAILED` — unrecoverable step failure after bounded retry; requires investigation & recovery

Completion rule: A task may only be marked `COMPLETE` after verified output **and** receiver acknowledgment (`acknowledgment.state == "ACCEPTED"`).
