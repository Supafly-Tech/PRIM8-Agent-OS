# PRIM8 — OpenAI Codex Runtime Adapter
Root `AGENTS.md` is the canonical entrypoint. Follow its startup sequence.
Load `Shared/Governance/OPERATING_POLICY.md` before any action.
Run `python3 Shared/Workflow-Contracts/validate_handoff.py RECEIPT.json` on every handoff artifact created or modified. When checking files, include `--allowed-root` with the test root from your own assignment. Follow the [receiving instructions](../Workflow-Contracts/status_vocabulary.md#receiving-a-handoff).
Run `python3 Agents/<ROLE>/Tests/test_*.py` to verify changes.
