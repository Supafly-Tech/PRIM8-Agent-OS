# Workflow: Performance Review & Next-Test Selection
- **Trigger:** Real post data available (e.g., 48h snapshot).
- **Inputs:** Real CSV/JSON metrics file.
- **Tools:** `Agents/Shakir/Tools/perf_analyzer.py`.
- **Ordered Actions:**
  1. Compute exact like/interaction rates only where denominators exist (`> 0`).
  2. Label missing retention/watch/audience fields as `UNAVAILABLE`.
  3. Recommend one single-variable next test.
- **Decisions & Approvals:** Any new post requires Gate **G3**.
- **Expected Outputs:** Honest metrics summary JSON.
- **Completion Criteria:** Zero fabricated figures.
- **Exception Handling:** Empty dataset returns `NO_DATA`.
- **Handoff Format:** Common handoff JSON to `COS`.
