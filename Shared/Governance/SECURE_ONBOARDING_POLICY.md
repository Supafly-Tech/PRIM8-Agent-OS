# Secure First-Run Account Onboarding Policy

Applies to **COS** and **Shakir** during initial setup.

## Required Accounts
| Account | Owner Agents | Minimum Initial Scope | Notes |
| --- | --- | --- | --- |
| UnitedMasters | COS | Read-only (releases, statuses, ISRC/UPC, analytics) | No uploads, edits, or payouts |
| Spotify for Artists | COS | Read-only (streams, saves, listeners, release status) | No profile edits or pitches without G3 |
| Apple Music for Artists | COS | Read-only (plays, listeners, Shazams, trends) | No edits |
| TikTok | COS + Shakir (**shared**) | Read-only analytics + draft prep only | No auto-posting or spend |
| Instagram | COS + Shakir (**shared**) | Read-only analytics + draft prep only | No auto-posting or spend |
| YouTube | COS + Shakir (**shared**) | Read-only analytics + draft prep only | No auto-posting or spend |

## Mandatory Onboarding Rules
1. **Inspect First, Reuse When Valid:** Check `Shared/Governance/connection_registry.json` (or runtime app connections) before requesting any new login. If COS already holds a verified, owner-approved connection for TikTok, Instagram, or YouTube, **Shakir MUST reuse it** — never trigger a duplicate authorization prompt.
2. **Official Connector or Handoff Only:**
   - If the AI runtime offers an official connector authorization card, present it.
   - Otherwise open the official platform sign-in URL and **hand control to Jacob** to authenticate securely.
3. **Zero Secrets:** Never ask for, accept, paste, or store passwords, API keys, OAuth tokens, cookies, or recovery codes in chat or inside any agent folder.
4. **Verify Target Account:** Confirm the connected profile/artist is **Nikó**'s intended official account before marking `VERIFIED`.
5. **Document Honestly:** Record exact status (`NOT_CONNECTED`, `AWAITING_OWNER_AUTH`, `CONNECTED_READ_ONLY`, `PERMISSION_GAP`, `VERIFIED`), verified capabilities, missing permissions, and timestamp. Never claim a connection works before testing a real read-only check.
6. **No Onboarding Side Effects:** Zero posts, releases, spends, messages, or setting changes during onboarding.
