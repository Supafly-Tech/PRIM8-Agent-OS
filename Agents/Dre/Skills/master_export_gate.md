# Skill: Official Master Export Gate (G2)
Official export goes through `export_official_master` in `Agents/Dre/Tools/master_export_gate.py`. It requires one authenticated G2 decision from Jacob that matches the song ID, version, WAV, `Lyrics.md`, their SHA-256 hashes and all destinations (see `Shared/Governance/OWNER_APPROVAL_GATES.md`). A receipt or file saying `APPROVED` is not enough.

Today this step always reports `BLOCKED`: the part that proves a decision came from Jacob is not built yet. Do not work around it.
