# Standardized Portable Folder Layout

```text
PRIM8/
  AGENTS.md
  README.md
  Shared/
    Governance/
    Architecture/
    Workflow-Contracts/
    Runtimes/
  Agents/
    COS/
    Simone/
    Dre/
    Shakir/
```

Every agent folder contains strictly these 8 standardized subdirectories plus `AGENTS.md`:
- `AGENTS.md` — role, boundaries, startup, and knowledge-routing rules
- `Knowledge/` — domain reference material
- `Skills/` — reusable task procedures
- `Workflows/` — step-by-step executable processes (trigger, inputs, tools, ordered actions, decisions, approvals, outputs, completion criteria, exception handling, handoff format)
- `Tools/` — executable Python adapters/validators and setup notes
- `Memory/` — approved durable context and JSON task state
- `Templates/` — standard input/output/receipt templates
- `Tests/` — executable fixtures, expected results, and regression tests

## Preserved Song Folder Template (Catalog)
Do not alter existing non-empty song directories without owner approval (`Rename / Destructive Guard`). Standard song subfolders:
`Audio/Stems`, `Audio/Mixes`, `Audio/Masters`, `Song Assets`, `Promos/Clips`, `Promos/Pics`, `Promos/Posts`, `Release Pack`.
