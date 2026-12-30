#!/usr/bin/env python3
"""Build concise COS daily 6:00 p.m. America/Los_Angeles report from verified task state."""
import argparse
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

def build_report(state: dict) -> str:
    now_pt = datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d %H:%M %Z")
    tasks = state.get("tasks", [])
    visibility_gaps = state.get("visibility_gaps", [])
    owner_decisions = state.get("owner_decisions_pending", [])
    blockers = [t for t in tasks if t.get("status") in {"BLOCKED", "FAILED"}]

    lines = [
        f"# PRIM8 Daily Assessment — {now_pt}",
        "",
        "## Agent Progress (Verified Evidence Only)",
    ]
    if not tasks:
        lines.append("- No verified task records logged for this window.")
    for t in tasks:
        lines.append(f"- **{t.get('agent', 'UNKNOWN')}** | `{t.get('task_id')}` | {t.get('status')} | {t.get('summary', '')}")

    lines.extend(["", "## Active Blockers & Alerts"])
    if not blockers:
        lines.append("- None detected in accessible records.")
    for b in blockers:
        lines.append(f"- **{b.get('task_id')}** ({b.get('agent')}): {b.get('blocker_reason', 'Needs investigation')}")

    lines.extend(["", "## Visibility Gaps (Honest Reporting)"])
    if not visibility_gaps:
        lines.append("- None recorded.")
    for g in visibility_gaps:
        lines.append(f"- {g}")

    lines.extend(["", "## Decisions Waiting on Jacob"])
    if not owner_decisions:
        lines.append("- None pending.")
    for d in owner_decisions:
        lines.append(f"- [ ] {d}")

    lines.extend([
        "",
        "## Self-Review & Governance",
        "- Hit scoring performed: **NO** (per D-005).",
        "- Release timing / next single decided by agent: **NO** (Jacob decides).",
        "- External posts/spends/deletions: **NOT CHECKED** by this report.",
    ])
    return "\n".join(lines) + "\n"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", required=True)
    args = ap.parse_args()
    try:
        data = json.loads(Path(args.ledger).read_text(encoding="utf-8"))
        fields = ("tasks", "visibility_gaps", "owner_decisions_pending")
        if not isinstance(data, dict) or any(not isinstance(data.get(k, []), list) for k in fields):
            raise ValueError
        for task in data.get("tasks", []):
            if not isinstance(task, dict) or not isinstance(task.get("status"), str):
                raise ValueError
    except (OSError, ValueError, RecursionError):
        ap.error("Cannot read a valid task ledger")
    print(build_report(data))

if __name__ == "__main__":
    main()
