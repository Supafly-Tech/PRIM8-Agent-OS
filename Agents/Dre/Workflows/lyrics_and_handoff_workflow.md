# Workflow: Single Timestamped `Lyrics.md` & Handoff to Simone
- **Trigger:** Authorized audio analysis begins or final version timing changes.
- **Inputs:** `song_id`, `source_version`, authorized audio path, transcribed lines with timestamps/flags.
- **Tools:** `Agents/Dre/Tools/lyrics_md_generator.py`.
- **Ordered Actions:**
  1. Generate **ONE** `Lyrics.md` with header metadata (`song_id`, `source_version`, `source_sha256`).
  2. Flag any uncertain words (`[UNCERTAIN]`) or timings (`[TIMING_PENDING]`).
  3. If timing shifts on final export, update `Lyrics.md` version and timestamps.
  4. Hand `Lyrics.md` to Simone with validated receipt.
- **Decisions & Approvals:** Uncertain words flagged for Jacob/COS review — never invented.
- **Expected Outputs:** Single `Lyrics.md` + handoff receipt JSON.
- **Completion Criteria:** Simone accepts receipt; COS verifies no duplicate exists.
- **Exception Handling:** Refuse to overwrite an approved `Lyrics.md` without incrementing `source_version`.
- **Handoff Format:** Common handoff JSON to `Simone`.
