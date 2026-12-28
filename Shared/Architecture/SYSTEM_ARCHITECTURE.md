# PRIM8 Portable System Architecture

## Separation of Concerns
1. **Portable Agent OS (This Folder):** Permanent instructions, shared governance, reusable skills, executable Python adapters/validators, templates, approved memory, and regression tests.
2. **Interchangeable AI Runtime:** ChatGPT, Claude Code, Codex, CUE by Manus, or any capable AI reads `AGENTS.md` + `Shared/` + the target agent folder.
3. **Storage & Infrastructure Layers (per Dec 28, 2026 Blueprint):**
   - **Working Asset Library:** Google Drive (`PRIM8 AGENCY/Catalog` — currently verified empty 24-folder skeleton; existing production songs remain in `/PRIM8/SONGS` until any approved migration).
   - **Authoritative Catalog DB:** Supabase (read-only audit identified schema/RLS gaps; **no live writes authorized** until remediation & owner approval).
   - **Independent Backup & Local Production Access:** Windows `D:\Business\PRIM8 AGENCY`.
   - **Testing / Coordination Runtime:** CUE by Manus (COS, Simone, Dre currently verified in group; live side effects disabled).

## Handoff Transport
- Every cross-agent transfer uses a versioned JSON receipt conforming to `Shared/Workflow-Contracts/handoff_schema.json`.
- Duplicate `task_id` submissions are idempotent (never create duplicate catalog entries or double-file assets).
- Group chat messages alone are **not** proof of completion; verified output + validated receipt + receiver acknowledgment are required.
