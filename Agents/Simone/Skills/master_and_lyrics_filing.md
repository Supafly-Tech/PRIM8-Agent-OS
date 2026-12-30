# Skill: File Dre's Approved Master WAV & Single Lyrics.md
1. Validate Dre's handoff receipt using `validate_handoff.py`.
2. Require the same authenticated Gate `G2` decision Dre used, matching both files, their SHA-256 hashes and exact destinations. A receipt saying `APPROVED` is not enough. Today this step always reports `BLOCKED`: the part that proves a decision came from Jacob is not built yet. Do not work around it.
3. Verify single `Lyrics.md` contains matching `song_id` and `source_version`.
4. Copy (never move/overwrite) official WAV to `Audio/Masters/` and `Lyrics.md` to `Song Assets/`.
5. Read back checksums after copy and send the filing receipt back to Dre. Only Dre can acknowledge it.
