# Status Vocabulary & Lifecycle Rules

Standard transitions:
`QUEUED` → `IN PROGRESS` → `READY FOR REVIEW` → `APPROVED` → `COMPLETE`

Exception states (reachable from any active state):
- `BLOCKED` — waiting on missing input, owner decision/auth, or external tool
- `FAILED` — unrecoverable step failure after bounded retry; requires investigation & recovery

Completion rule: A task may only be marked `COMPLETE` after verified output **and** receiver acknowledgment (`acknowledgment.state == "ACCEPTED"`).

## Local validation and approval

An accepted acknowledgment must name the receiver. Acceptance requires at least one output. Completion also needs versioned, hashed outputs, recorded checks and no open blockers or missing inputs. File checks require an allowed root and reject listed paths that resolve outside it, missing or changed files, zero-byte outputs, duplicate output paths, and a different song or version (including an explicit conflicting JSON output version). It cannot establish who sent an acknowledgment or that a remote output exists.

### Receiving a handoff

The receiver, never the sender, does this before accepting:

1. Run the checker with `--allowed-root` set to the assigned test root. Take the root, song and version from your own assignment. Never copy those values from the receipt. Add `--audio-sha256` when your assignment includes it. The assigned version applies to every output. Every output WAV must match the assigned audio fingerprint, and output `Lyrics.md` must identify that WAV. A lyrics-only handoff can use its assigned source WAV.

   ```sh
   python3 Shared/Workflow-Contracts/validate_handoff.py RECEIPT.json --allowed-root /path/to/assigned-test-root --song-id CAT-101 --version v02 --report checks/RECEIVER_TASK-ID.json
   ```

   `--report` saves your check record from what the checker computed on this run, including each file's recorded and computed fingerprint. Keep that file as your record. Never type a result, fingerprint match or check time yourself, and never write a helper that stores a fixed PASS. The report must be inside the assigned root. It records the hashes computed by validation itself, not a second read. A missing computed hash means the validator did not read that file. An existing record is not overwritten, so use a new name for each run. Use the same option for your run after accepting.
2. If it fails, record `REJECTED` with the reason and leave the work open. The sender corrects it under a new `task_id`.
3. If it passes, record `ACCEPTED` in your own name, then run the checker again.

Relative paths start at the folder you run the checker from. The checker requires the root for all file checks, including checks triggered by an expected value, acceptance, completion, or G2 approval. It checks resolved paths at validation time. Receipts marked `QUEUED`, `BLOCKED`, `FAILED` or `REJECTED` may list missing files and are checked for form only unless a file check is required.

Use `action=internal_handoff` with `required=false`, no gate and `status=NOT_REQUIRED` only for ordinary internal transfers. Gated receipts use `required=true`, the gate and action from `owner_gate.GATES`, and an exact destination. An approved decision binds the song ID, asset path, version, SHA-256, action, destination and scope through the corresponding `approved_*` fields. For G2, Jacob gives one listening approval for one finished master and its matching lyrics. Both operations must match that same decision.

### Times and public lists

- Read every `timestamp` from the computer clock when you write it. Never type or estimate one. The checker rejects invalid or timezone-free timestamps and a time more than five seconds ahead of the clock. An absent or null acknowledgment time remains allowed by the existing contract; local validation cannot establish whether an otherwise valid timestamp was genuinely read from the clock.
- A Shakir handoff at Gate `G3` must save `public_disclosures`: a list with one plain line for each thing that would become public, such as the song title, preview audio or cover art. Include every `decisions_for_jacob` line from `campaign_validator.py`. Saying it only in a chat message does not count.

### G2 receipt fields

Use the exact scope `official master export & internal filing` and `approved_operations` equal to `{"Dre":"export_master","Simone":"file_master"}`. Bind the song ID, shared version, candidate path and SHA-256, lyrics path and SHA-256, export destination and both filing destinations. Use canonical absolute paths. An altered binding requires fresh approval. The pending template contains illustrative placeholders only.

Both reference arrays contain the WAV first and lyrics second, each with path, version and SHA-256. The receipt destination is the output WAV path. Lyrics stay at their original approved location until Simone copies them.

| Action | Sender → accepting receiver | Sources | Outputs |
| --- | --- | --- | --- |
| `export_master` | Dre → Simone | candidate and lyrics | exported WAV and same lyrics |
| `file_master` | Simone → Dre | exported WAV and same lyrics | catalog WAV and catalog lyrics |

Use distinct task IDs. Supply previously processed IDs to the validator. Only record completion after successful readback and receiver acceptance. Simone's local filing result confirms copy and readback only. The ledger stays ready for review pending receipt acceptance. An identical filing retry checks existing bytes and skips duplicate ledger updates. A missing or altered filed asset blocks replay.

The trusted runtime must authenticate each caller, verify the current decision and receiver acknowledgment, and enforce task history. The local validator checks declared roles and reads approved local assets only after the decision matches. It cannot authenticate people or maintain distributed replay state.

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
- Shakir checks drafts locally. A matching URL list is a declaration and performs no live link verification. Release dates and availability claims additionally require a separate Simone check supplied as `verified_claims` pairs of song ID and rendered text. The CLI has no such provider. Missing or null draft spend denotes no request under the existing template convention. Any explicit number must be zero.
