# Skill: Secure First-Run Account Onboarding (COS)
**Trigger:** Initial setup or account permission audit.
**Inputs:** Runtime app connector status, target account list (`Knowledge/connected_accounts_matrix.md`).
**Procedure:**
1. Run `python3 Agents/COS/Tools/onboarding_check.py`.
2. Reuse any already-authorized valid connection for Nikó.
3. For each `NOT_CONNECTED` account:
   - Present an official connector authorization card if supported by the runtime.
   - Otherwise open the official sign-in page and hand control to Jacob.
4. Never ask for passwords, tokens, cookies, or recovery codes in chat or store credentials in folders.
5. Confirm connected profile is **Nikó**'s intended official artist account.
6. Record verified capabilities, missing permissions, and exact status (`CONNECTED_READ_ONLY` / `PERMISSION_GAP` / `AWAITING_OWNER_AUTH`).
7. Mark TikTok/Instagram/YouTube authorization state so **Shakir** reuses it without duplicate prompts.
