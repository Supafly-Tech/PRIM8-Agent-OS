# Status Vocabulary & Lifecycle Rules

Standard transitions:
`QUEUED` → `IN PROGRESS` → `READY FOR REVIEW` → `APPROVED` → `COMPLETE`

Exception states (reachable from any active state):
- `BLOCKED` — waiting on missing input, owner decision/auth, or external tool
- `FAILED` — unrecoverable step failure after bounded retry; requires investigation & recovery

Completion rule: A task may only be marked `COMPLETE` after verified output **and** receiver acknowledgment (`acknowledgment.state == "ACCEPTED"`).

## Local validation and approval

An accepted acknowledgment must name the receiver. Completion also needs versioned, hashed outputs, recorded checks and no open blockers or missing inputs. The validator checks declarations. It cannot establish who sent an acknowledgment or that a remote output exists.

Use `action=internal_handoff` with `required=false`, no gate and `status=NOT_REQUIRED` only for ordinary internal transfers. Gated receipts use `required=true`, the gate and action from `owner_gate.GATES`, and an exact destination. An approved decision binds the song ID, asset path, version, SHA-256, action, destination and scope through the corresponding `approved_*` fields. Export binds the source candidate and checks the destination output against it. Filing requires a separate decision covering the actual master and lyrics paths, hashes and destinations.

The offline runtime has no authenticated decision provider. A JSON file cannot authorize gated completion, master export or filing. Local tests simulate a decision only inside temporary fixtures. No validation result authorizes external action. Jacob retains all decisions under the [owner approval policy](../Governance/OWNER_APPROVAL_GATES.md).

## Offline checks

Run each Python suite separately from the repository root.

```sh
for suite in Agents/*/Tests/test_*.py Shared/Workflow-Contracts/*test*.py
do
    python3 -Werror "$suite" || exit 1
done
python3 -Werror -m compileall -q Agents Shared
```

- Copy the entire Tools folder for standalone use. The regressions compare the packaged audio and approval modules byte for byte.
- COS reports successful inspection when lyrics verify and audio is measurable. Dre additionally requires technical targets. Both use at least 400 ms for integrated loudness and require a complete FFmpeg summary. PCM and float RIFF WAV parsing needs no ffprobe.
- Simone intake is for explicitly initialized local fixtures. Keep the ledger outside the catalog root. A missing ledger, unexpected directory, abandoned lock or partially created folder requires reconciliation. The local lock cannot coordinate a live database or multiple synced catalogs.
- Shakir checks drafts locally. A matching URL list is a declaration and performs no live link verification. Claims additionally require a separate Simone check supplied as `verified_claims` pairs of song ID and rendered text. The CLI has no such provider. Missing or null draft spend denotes no request under the existing template convention. Any explicit number must be zero.
