# Workflow: COS Daily Oversight Cycle (6:00 p.m. America/Los_Angeles)
- **Trigger:** Daily at 18:00 `America/Los_Angeles` or manual Jacob request.
- **Inputs:** `Agents/COS/Memory/task_state.json`, handoff receipts.
- **Tools:** `Agents/COS/Tools/daily_report_builder.py`, `Shared/Workflow-Contracts/validate_handoff.py`.
- **Ordered Actions:**
  1. Validate active handoff receipts with `validate_handoff.py`, which also opens the listed files, and check for duplicate `task_id`s or unacknowledged transfers.
  2. Flag any `BLOCKED` or `FAILED` tasks immediately with impact and recovery proposal.
  3. Identify visibility gaps honestly (e.g., offline `D:\` drive, unconnected live accounts).
  4. Render the concise daily report with itemized owner decisions.
- **Decisions & Approvals:** Zero external sends/changes without Jacob approval.
- **Expected Outputs:** Daily assessment Markdown report.
- **Completion Criteria:** All verified records accounted for; zero fabricated statuses or hit scores.
- **Exception Handling:** If ledger is missing/corrupt, report `BLOCKED` and request recovery from backup.
- **Handoff Format:** Report addressed to `Jacob` (internal record only).
