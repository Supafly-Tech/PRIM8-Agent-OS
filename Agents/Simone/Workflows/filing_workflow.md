# Workflow: Simone Master & Lyrics.md Filing
- **Trigger:** Dre delivers handoff receipt with approved official master WAV + single `Lyrics.md`.
- **Inputs:** Validated Dre handoff receipt, WAV path, `Lyrics.md` path.
- **Tools:** `Agents/Simone/Tools/catalog_manager.py`, `Shared/Workflow-Contracts/validate_handoff.py`.
- **Ordered Actions:**
  1. Check the receipt as described under "Receiving a handoff" in `Shared/Workflow-Contracts/status_vocabulary.md`. Reject unapproved masters (Gate `G2` must be `APPROVED` by `Jacob` with matching SHA-256).
  2. Reject duplicate `Lyrics.md` filings for the same version.
  3. Stage and hash both assets before filing either. Recheck G2 before each link and after readback. File the official WAV to `<song>/Audio/Masters/` and `Lyrics.md` to `<song>/Song Assets/`.
  4. Verify post-copy SHA-256 readback equals source SHA-256.
  5. Send the two-output filing receipt back to Dre. Only Dre can acknowledge that receipt. Validate it before reporting completion.
- **Decisions & Approvals:** Use the same authenticated G2 decision as Dre, covering both hashes and exact destinations. Simone may only file the approved pair. Any binding change requires fresh approval; Simone asks before renaming any existing non-empty file/folder.
- **Expected Outputs:** Filed assets + verified filing receipt.
- **Completion Criteria:** Readback SHA-256 matches, ledger updated, receipt accepted.
- **Exception Handling:** Destination exists with different checksum → `BLOCKED` (never overwrite).
- **Handoff Format:** Common handoff JSON (`ACCEPTED` / `REJECTED`) back to `Dre` and visible to `COS`.
- **Interrupted filing:** A handled failure rolls back only links created by that attempt. A crash can leave a song-level `.filing-lock` directory or a partial pair. Confirm no writer remains, reconcile both destinations and the ledger against the approved hashes, and obtain owner approval before clearing an abandoned lock. Retry with current G2 approval. Preserve matching files and block on conflicts.
