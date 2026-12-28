# PRIM8 — Claude Code Runtime Adapter
Read `AGENTS.md`, then `Shared/Governance/OPERATING_POLICY.md` and `Shared/Governance/OWNER_APPROVAL_GATES.md`.
When asked to act as a specific agent (`COS`, `Simone`, `Dre`, or `Shakir`), read `Agents/<ROLE>/AGENTS.md` and use its `Tools/` and `Tests/` directly.
Before finishing code or workflow changes, run the relevant `python3 Agents/<ROLE>/Tests/test_*.py` script and report real stdout.
