# Workflow: COS First-Run Secure Account Onboarding
- **Trigger:** Initial runtime setup or when Jacob requests account connection check.
- **Inputs:** `Agents/COS/Memory/task_state.json`, official connector states.
- **Tools:** `Agents/COS/Tools/onboarding_check.py`.
- **Ordered Actions:**
  1. Run `onboarding_check.py` to inspect all 6 required Nikó accounts.
  2. Reuse any existing verified Nikó connections.
  3. Present official connector card or open official sign-in page for missing accounts and hand off to Jacob.
  4. Verify artist identity is Nikó and scopes are read-only minimum.
  5. Document capabilities, missing permissions, and connection requirements; zero side effects.
- **Decisions & Approvals:** Gate **G0** — Jacob completes authentication and approves scope.
- **Expected Outputs:** Updated connection status report (no credentials stored).
- **Completion Criteria:** Every account accurately marked (`CONNECTED_READ_ONLY`, `PERMISSION_GAP`, or `AWAITING_OWNER_AUTH`).
- **Exception Handling:** If connector unavailable or login cancelled, leave `AWAITING_OWNER_AUTH`, record reason, never claim connected.
- **Handoff Format:** Common handoff JSON to `Shakir` noting shared TikTok/Instagram/YouTube auth status.
