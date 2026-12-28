# Workflow: Shakir First-Run Onboarding (TikTok, Instagram, YouTube)
- **Trigger:** Initial setup or permission check.
- **Inputs:** `Agents/COS/Memory/task_state.json` (checked first for reuse).
- **Tools:** `Agents/Shakir/Tools/onboarding_check.py`.
- **Ordered Actions:**
  1. Run `onboarding_check.py` against COS's state.
  2. Mark valid COS-approved connections as `REUSED_FROM_COS` (no duplicate prompt).
  3. For missing platforms, present official connector card or open official sign-in URL for Jacob.
  4. Verify intended Nikó account and read-only/draft scopes.
- **Decisions & Approvals:** Gate **G0**; zero posting/spending during onboarding.
- **Expected Outputs:** JSON connection report.
- **Completion Criteria:** Zero duplicate prompts; zero secrets stored.
- **Exception Handling:** Missing access stays `AWAITING_OWNER_AUTH`.
- **Handoff Format:** Common handoff JSON to `COS`.
