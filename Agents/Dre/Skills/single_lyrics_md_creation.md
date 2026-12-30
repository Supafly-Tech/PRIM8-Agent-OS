# Skill: Single Timestamped `Lyrics.md` Creation
Run `python3 Agents/Dre/Tools/lyrics_md_generator.py OUTPUT_DIR CAT-001 "Title" SOURCE.wav v01 LINES.json`. Supply a JSON array such as `[{"timestamp":"00:00.20","text":"Synthetic example"}]`. Use the exact source and version. Resolve JACOB_REVIEW_REQUIRED with Jacob before handoff.
Never invent missing words/timings; mark `[UNCERTAIN]` or `[TIMING_PENDING]`. The tool writes `Lyrics.md` and returns generation metadata.
