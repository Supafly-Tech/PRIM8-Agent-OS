# Workflow: Simone Master & Lyrics.md Filing
- **Trigger:** Dre delivers handoff receipt with approved official master WAV + single `Lyrics.md`.
- **Inputs:** Validated Dre handoff receipt, WAV path, `Lyrics.md` path.
- **Tools:** `Agents/Simone/Tools/catalog_manager.py`, `Shared/Workflow-Contracts/validate_handoff.py`.
- **Ordered Actions:**
  1. Reject unapproved masters (Gate `G2` must be `APPROVED` by `Jacob` with matching SHA-256).
  2. Reject duplicate `Lyrics.md` filings for the same version.
  3. Copy official WAV to `<song>/Audio/Masters/` and `Lyrics.md` to `<song>/Song Assets/`.
  4. Verify post-copy SHA-256 readback equals source SHA-256.
  5. Record filing receipt and mark `acknowledgment.state = "ACCEPTED"`.
- **Decisions & Approvals:** Requires prior Gate `G2` from Jacob; Simone asks before renaming any existing non-empty file/folder.
- **Expected Outputs:** Filed assets + verified filing receipt.
- **Completion Criteria:** Readback SHA-256 matches, ledger updated, receipt accepted.
- **Exception Handling:** Destination exists with different checksum → `BLOCKED` (never overwrite).
- **Handoff Format:** Common handoff JSON (`ACCEPTED` / `REJECTED`) back to `Dre` and visible to `COS`.
