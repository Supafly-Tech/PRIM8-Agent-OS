# Superseded Material & Conflict Resolution Register

Nothing is silently deleted. Conflicting legacy rules are deactivated here and replaced by the single authoritative rule in `OPERATING_POLICY.md` / `OWNER_APPROVAL_GATES.md`.

| Legacy Item / Source | Conflict Found | Authoritative Replacement |
| --- | --- | --- |
| **Jarvis** (legacy CEO agent, Drive folder `Agents/Jarvis`, Nov 2026) | Referenced as mandatory relay & sole tracker writer | Permanently retired (2026-11-27). Replaced by **COS** for oversight; specialists hand off directly with receipts. |
| **IRV** (possible local Windows name for COS) | Naming mismatch on `D:\Business\PRIM8 AGENCY\Agents` | Standard role name is **COS**. Local rename requires checking `D:\` and preserving backup first. |
| **Grok Bot** runtime references (Nov 2026 role guides) | Platform-specific assumptions embedded in role guides | Decoupled into `Shared/Runtimes/`. Core `AGENTS.md` files are runtime-agnostic. |
| **Nov 24 Dre Role Guide & `DRE_Workflow_CURRENT.pdf`** | Stated *"No Jacob listening approval is required"* | **CRITICAL CORRECTION (D-011):** Jacob's exact-version listening approval is mandatory before official master export (`G2`). |
| **Duplicate Lyrics Ownership** | Older docs split lyrics between Aria (`lyrics .txt`) and COS | **D-010:** Dre creates **ONE** timestamped `Lyrics.md` from authorized source audio; Simone files it; COS verifies it. |
| **Aria Hit Scoring / Weak-Song Cutoff (`18/30`)** | Legacy A&R scoring tied to intake | **D-005:** COS performs **no hit scoring**; Jacob makes release timing and next-single decisions. |
| **Legacy `Song Catalog (Skydive)`** | Historical spreadsheet (`1cxK3F31V...`) still referenced in older docs | Historical reference only. Active Drive sheet: `PRIM8 3.0 — Simplified Song Catalog (Working Copy)`; target authoritative DB: Supabase (pending schema/RLS audit). |
