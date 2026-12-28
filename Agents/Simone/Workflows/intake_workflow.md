# Workflow: Simone Song Intake
- **Trigger:** Jacob submits a new song/demo into Inbox or authorized staging.
- **Inputs:** Source audio file, title, optional notes.
- **Tools:** `Agents/Simone/Tools/catalog_manager.py`.
- **Ordered Actions:**
  1. Compute SHA-256 and check duplicates against catalog ledger.
  2. Assign next immutable `CAT-###` ID (idempotent on repeated `task_id` / SHA-256).
  3. Create standard song subfolders (if in approved test/working path).
  4. Record entry with status `QUEUED` / `IN PROGRESS` and preserve original untouched.
- **Decisions & Approvals:** Escalate to Jacob only on ambiguous duplicate or rename conflict.
- **Expected Outputs:** Intake packet JSON + catalog ledger entry.
- **Completion Criteria:** Checksum recorded, zero duplicates, folder structure verified.
- **Exception Handling:** Corrupt/missing file fails safely as `FAILED`; notifies COS and Jacob.
- **Handoff Format:** Common handoff JSON to `Dre`.
