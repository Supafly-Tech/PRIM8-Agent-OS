# PRIM8 Safety Fixes Plan (2026-12-28)

Source: code review of all tool scripts against `Shared/Governance/OPERATING_POLICY.md`
and `OWNER_APPROVAL_GATES.md`. Each problem below was reproduced before being listed.

## Global Constraints

- Python 3.10+, standard library only. No new dependencies.
- TDD: add the failing test first, see it fail, then write the smallest fix.
- Never delete, skip, or weaken an existing test.
- Never overwrite, rename, or delete original audio or existing work files (Policy rule 1).
- Never print or echo a credential value (Policy rule 2). Name the key only.
- Never claim something was checked or done when it was not (Policy rule 5).
- Change only the files the task lists. No unrelated cleanup.
- Full suite (run all five, all must pass):
  `export PYTHONDONTWRITEBYTECODE=1; for f in Agents/*/Tests/test_*.py Shared/Workflow-Contracts/integration_test.py; do python3 "$f" || echo FAILED $f; done`
- Build check: `PYTHONPYCACHEPREFIX=$(mktemp -d) python3 -W error -m py_compile Agents/*/Tools/*.py Agents/*/Tests/*.py Shared/Workflow-Contracts/*.py`
- One commit per task. End each commit message with exactly these two lines:
  `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`
  `Claude-Session: https://claude.ai/code/session_01Qxyc4ByGWhymBJsPtwTRSN`
- Do not push. The controller pushes.

### Task 1: Handoff receipt validator

Files: `Shared/Workflow-Contracts/validate_handoff.py`; tests in `Shared/Workflow-Contracts/integration_test.py`.

Acceptance criteria (each needs a test):
1. A secret stored as a JSON field, at any depth, is rejected. Example: `checks_performed=[{"password": "hunter2abcdef"}]`.
   Key names, case-insensitive: `password`, `api_key`, `access_token`, `refresh_token`, `secret`, `secret_key`, `client_secret`, `token`, `recovery_code`, `cookie`. Only non-empty string values count.
   The error message contains the word "secret" and never contains the value. Existing pattern checks stay.
2. Match `handoff_schema.json` basics: `task_id` and `song_id` are strings of length 3 or more; `source_refs`, `output_refs`, `checks_performed`, `missing_inputs`, `blockers` are lists; `timestamp`, `timezone`, `next_step`, `deliverable` are strings; `approval.required` exists and is a boolean.
3. A list or object in `sender`, `receiver`, `status`, `approval.status`, or `acknowledgment.state` returns an error instead of raising `TypeError`.
4. `handoff_receipt_template.json` still passes.

### Task 2: Shakir post checker and stats

Files: `Agents/Shakir/Tools/campaign_validator.py`, `Agents/Shakir/Tools/perf_analyzer.py`; tests in `Agents/Shakir/Tests/test_shakir.py`.

Acceptance criteria (each needs a test):
1. Links without `http` or `www` are treated as links and must be verified: `open.spotify.com/track/abc`, `linktr.ee/niko`, `youtu.be/abc`, `unitedmasters.com`.
   A bare domain with no `/path` only counts for `com`, `net`, `org`, `fm`. Email addresses do not count. `Vol.2 is in my head. Nikó.Forever` must still pass.
   A link that exactly matches `verified_streaming_urls` (with `streaming_link_verified: true`) still passes.
2. Live claims are caught across any whitespace, including line breaks (`OUT\nNOW`, `out  now`), and `streaming now` is also a live claim.
3. `release_status_verified` counts only when it is the boolean `true`. The text `"false"` must not count.
4. `caption: null` is treated as empty and `spend_usd: null` as 0, with no crash. A non-number `spend_usd` is an error.
5. `analyze_posts`: a blank is not zero. `total_views` / `total_likes` are `None` when no post has that number. `overall_like_rate_pct` uses only posts that have both views and likes, and is `None` if there are none.

### Task 3: Simone song intake

Files: `Agents/Simone/Tools/catalog_manager.py`; tests in `Agents/Simone/Tests/test_simone.py`.

Acceptance criteria (each needs a test):
1. Intake never assigns the retired IDs `CAT-007` or `CAT-012` (`Knowledge/catalog_standards.md`). It skips to the next number.
2. Titles made only of symbols (`???`, `$$$`) are not duplicates of each other.
3. Titles in non-Latin scripts that differ are not duplicates of each other.
4. The same title with different case, spacing, or punctuation is still a duplicate, including accented titles (`Nikó Flow` and `nikó-flow`).

### Task 4: COS checks

Files: `Agents/COS/Tools/audio_meta_audit.py`, `Agents/COS/Tools/onboarding_check.py`, `Agents/COS/Tools/daily_report_builder.py`; tests in `Agents/COS/Tests/test_cos.py`.

Acceptance criteria (each needs a test):
1. The audit command exits 1 when the `.wav` file is not a readable WAV (random bytes, or another format renamed to `.wav`), and the output has `audio.wav_error`. A valid integer or 32-bit float WAV still exits 0 when the lyrics verify.
   Reuse `read_wav_properties` from `Agents/Dre/Tools/audio_qc.py`; do not copy it.
2. The onboarding check finds forbidden credential keys at any depth, case-insensitive, including under platforms not in the required list. It reports the key path (for example `auth.token`) and never the value. `credentials_stored` is true for that platform.
3. The daily report must not state that no posts, spends, or deletions happened, because it does not check. Replace that line with:
   `- External posts/spends/deletions: **NOT CHECKED** by this report.`

### Task 5: Keep a backup before Lyrics.md is rewritten

Files: `Agents/Dre/Tools/lyrics_md_generator.py`; tests in `Agents/Dre/Tests/test_dre.py`.

Why: Jacob writes their own lyrics, and the generator currently replaces an existing `Lyrics.md` with no copy (Policy rule 1).

Acceptance criteria (each needs a test):
1. When `Lyrics.md` already exists, its exact bytes are saved to `Lyrics.md.<YYYYMMDD-HHMMSS-ffffff>.bak` in the same folder before the new file is written.
2. A backup is never overwritten; two rewrites leave two backups.
3. The first write creates no backup.
4. The return value has `backup`: the backup path as a string, or `None`. `duplicate_created` stays `False`.
5. COS `verify_single_lyrics` on that folder still reports one lyrics file.
