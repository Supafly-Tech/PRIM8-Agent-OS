# PRIM8 Decision Log (Reconciled Baseline — 2026-12-28)

Synced from Google Drive `PRIM8 AGENCY/Development Docs/03-PRIM8-Decision-Log.md` (v1.0) plus current OS refinement decisions.

| ID | Date | Decision | Status |
| --- | --- | --- | --- |
| D-001 | 2026-12-21 | Keep system development separate from operational execution. | Approved |
| D-004 | 2026-12-26 | CUE by Manus selected as testing runtime (portable across runtimes in this OS). | Approved |
| D-005 | 2026-12-27 | Approved roster: COS, Simone, Dre, Shakir, Brandon, Spike; **COS has no hit scoring**. | Approved |
| D-006 | 2026-12-27 | Jacob decides release timing & next single; owner approval before publish/spend/delete; never ask Jacob to spend money. | Approved |
| D-007 | 2026-12-27 | Google Drive working assets, Supabase authoritative catalog (schema/RLS review open), CUE testing, `D:\Business\PRIM8 AGENCY` independent backup. | Approved direction (access/recovery unverified) |
| D-008 | 2026-12-27 | Individual bot development & acceptance take priority over song pipeline / Ocean Eyes. | Approved |
| D-009 | 2026-12-28 | Reconciled baseline; Simone first for cloud infrastructure acceptance; Jan 10 is planning target only. | Reconciled |
| D-010 | 2026-12-28 | Dre generates **ONE** canonical timestamped `Lyrics.md` from authorized source audio and hands it to Simone; COS **verifies** it rather than generating a duplicate. | Approved (current brief) |
| D-011 | 2026-12-28 | **Exact-version listening approval from Jacob is MANDATORY before official master export** (supersedes Nov 24 "no Jacob listening approval required" rule). | Approved (current brief) |
| D-012 | 2026-12-28 | Simone must ask before renaming any file or directory that already contains work. | Approved (current brief) |
| D-013 | 2026-12-28 | COS & Shakir reuse approved TikTok/Instagram/YouTube authorization to avoid duplicate onboarding prompts. | Approved (current brief) |

## Open Items Requiring Owner Action
- **O-001:** Local Windows inspection/merge of `D:\Business\PRIM8 AGENCY\Agents` (including any local `IRV` directory) — not reachable from cloud Linux sandbox.
- **O-002:** Live GitHub draft PR inspection/merge (`simone-catalog-agent#3`, `DRE-Mixing-Mastering#5`, `shakir-marketing-promo-#2`).
- **O-003:** Supabase schema & RLS security remediation prior to live catalog writes.
- **O-004:** Authorized first-run onboarding for Nikó's 6 live accounts (see `SECURE_ONBOARDING_POLICY.md`).
- **O-005:** Hands-on workflow demonstrations for all 4 roles (see `DEMONSTRATION_CHECKLIST.md`).
