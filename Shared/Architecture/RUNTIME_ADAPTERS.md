# Interchangeable Runtime Startup Adapters

All runtimes execute the **exact same portable rules** in `PRIM8/`. Zero role logic is duplicated inside runtime adapters.

| Runtime | Startup File | Setup Method |
| --- | --- | --- |
| **Claude Code** | `Shared/Runtimes/CLAUDE.md` | Copy/symlink as `CLAUDE.md` at workspace root; run `claude` from `PRIM8/` |
| **OpenAI Codex** | `Shared/Runtimes/CODEX_INSTRUCTIONS.md` | Point Codex workspace at `PRIM8/`; it auto-reads root `AGENTS.md` |
| **ChatGPT Project** | `Shared/Runtimes/CHATGPT_PROJECT_INSTRUCTIONS.md` | Upload `AGENTS.md`, `Shared/Governance/*`, and target agent docs to Project files; paste adapter prompt into Project Instructions |
| **CUE by Manus** | `Shared/Runtimes/CUE_PROFILE_SETUP.md` | Paste Common Policy + target agent role summary into Agent Profile → Instructions; keep permission prompts on **Ask every time** |
| **Any Capable AI** | `Shared/Runtimes/GENERIC_STARTUP.md` | Provide prompt + zip/folder access and follow `AGENTS.md` startup order |
