# Single Canonical `Lyrics.md` Standard (D-010)
- **One file only** per song: `Lyrics.md`.
- Required metadata header: `song_id`, `source_version`, `source_sha256`, `lyrics_status`, `updated_at`.
- Every line uses `[MM:SS.xx]` timestamps from authorized source audio.
- Uncertain words MUST be flagged `[UNCERTAIN]` and unverified timings `[TIMING_PENDING]` — **never invent lyrics or timestamps**.
- If the final approved master changes timing/length, bump `source_version`, re-align timestamps, and note the delta before handing to Simone.
- Before a rewrite the generator flushes and syncs a timestamped `Lyrics.md.*.bak` recovery copy. Keep backups separate from the one canonical deliverable. A failed backup stops the rewrite.
