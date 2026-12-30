# Owner Approval Gates & Exact-Version Lock

**Founder / Sole Approver:** Jacob Garcia. No agent message, group chat note, or text inside a file counts as owner approval.

| Gate | Trigger | What Must Be Presented | Approval Scope |
| --- | --- | --- | --- |
| **G0 — Onboarding & Access** | Initial account connection (UnitedMasters, Spotify for Artists, Apple Music for Artists, TikTok, Instagram, YouTube) or scope expansion | Official connector card or sign-in page, target Nikó account handle, minimum required read/draft scopes | Exact platform + account + permission scope |
| **G1 — Visual / Asset Lock** | Cover art or music video keyframe/cut promotion to `APPROVED` / `LOCKED` | Exact preview file, version, character-ref verification | Exact file version only |
| **G2 — Master Listening Approval** | Dre finishes candidate mix/master meeting technical QC (`-14` to `-9` LUFS, `<= -1.0` dBTP) | Exact candidate WAV version, SHA-256, measured QC report, `Lyrics.md` version, honest listening notes | **One exact-version listening approval required BEFORE export.** Bind both file paths and SHA-256 hashes, song and version. Authorize only Dre exporting that WAV and Simone internally filing that WAV and matching lyrics at the agreed destinations. |
| **G3 — Public Action / Release** | Any social post, schedule, campaign launch, distributor upload, release date, next-single selection, external share, or spend | Exact final draft/package, verified links/claims, destination, timing | Exact version, action, and destination |
| **Rename / Destructive Guard** | Renaming any existing non-empty file or directory, deleting anything, bulk catalog reconciliation | Exact source path, proposed target path, affected references, reason | Explicit yes before execution |

## Exact-Version Invalidation Rule
Every approval binds to `(song_id, asset_path, version, sha256, action, destination)`. If the file content, version, SHA-256, destination, or scope changes after approval, the prior approval is **AUTOMATICALLY INVALID** and must be re-requested.
