# COS Connected Accounts Matrix (Nikó)
Required authorized accounts on initial setup (read-only / draft-safe minimum scopes):
1. **UnitedMasters** — release status, ISRC/UPC, analytics (COS only; no uploads/edits)
2. **Spotify for Artists** — streams, saves, listeners, release status (COS only)
3. **Apple Music for Artists** — plays, listeners, trends (COS only)
4. **TikTok** — read-only analytics (**shared with Shakir** to prevent duplicate auth)
5. **Instagram** — read-only analytics (**shared with Shakir** to prevent duplicate auth)
6. **YouTube** — read-only analytics (**shared with Shakir** to prevent duplicate auth)

Status starts at `NOT_CONNECTED` until official connector or owner sign-in handoff succeeds and is confirmed as Nikó's artist account.
