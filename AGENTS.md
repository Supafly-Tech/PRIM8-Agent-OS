# PRIM8 Productions — Portable Agent Operating System (v1.0)

> **Single Source of Truth:** This repository is a portable, folder-based operating system for PRIM8 Productions (artist: **Nikó**; founder & final decision-maker: **Jacob Garcia**). The AI runtime (ChatGPT, Claude Code, OpenAI Codex, CUE by Manus, or another capable AI) is interchangeable.

## Startup Sequence (Every Runtime)
1. Read `Shared/Governance/OPERATING_POLICY.md` and `Shared/Governance/OWNER_APPROVAL_GATES.md`.
2. Identify which agent role you are running (`COS`, `Simone`, `Dre`, or `Shakir`).
3. Load ONLY that agent's `AGENTS.md` and follow its knowledge-routing table.
4. Before executing any handoff or writing receipts, validate against `Shared/Workflow-Contracts/handoff_schema.json` using `python3 Shared/Workflow-Contracts/validate_handoff.py`. Follow its [receiving instructions](Shared/Workflow-Contracts/status_vocabulary.md#receiving-a-handoff): times come from the computer clock, and check records from the checker's `--report`, never typed.
5. Never claim an external tool, live account, database write, listening review, or test succeeded without verified runtime evidence.

## Active Four-Agent Core (This Package)
| Agent | Folder | Primary Ownership |
| --- | --- | --- |
| **COS** | `Agents/COS/` | Chief of Staff — safety, security, productivity, oversight, vibe files, research, audio/metadata verification, single `Lyrics.md` verification, 6:00 p.m. PT report, account onboarding |
| **Simone** | `Agents/Simone/` | Catalog Manager — intake, metadata, duplicate detection, file organization, catalog records, work orders, filing Dre's approved master WAV & `Lyrics.md`, rename protection |
| **Dre** | `Agents/Dre/` | Mixing & Mastering Engineer — authorized audio/stems analysis, mixing/mastering, iterative QC, **ONE** canonical timestamped `Lyrics.md`, exact-version listening approval gate, official WAV export |
| **Shakir** | `Agents/Shakir/` | Music Promotion — release campaigns, social drafts, platform edits, performance analysis, audience growth, TikTok/Instagram/YouTube onboarding (reusing COS auth) |

*Note:* Per `01-PRIM8-Business-Charter.md` (2026-12-28), **Brandon** (brand/cover art) and **Spike** (music video production) remain in the approved six-role roster but are outside this four-agent core refinement package. **Jarvis** (legacy CEO agent) is permanently retired and recorded in `Shared/Governance/SUPERSEDED_REGISTER.md`.

## Runtime Adapters
- **Claude Code:** `Shared/Runtimes/CLAUDE.md`
- **OpenAI Codex:** `Shared/Runtimes/CODEX_INSTRUCTIONS.md`
- **ChatGPT Project:** `Shared/Runtimes/CHATGPT_PROJECT_INSTRUCTIONS.md`
- **CUE by Manus:** `Shared/Runtimes/CUE_PROFILE_SETUP.md`
- **Any other capable AI:** `Shared/Runtimes/GENERIC_STARTUP.md`
