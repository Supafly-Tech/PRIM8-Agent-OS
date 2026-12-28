# Skill: File Dre's Approved Master WAV & Single Lyrics.md
1. Validate Dre's handoff receipt using `validate_handoff.py`.
2. Confirm Gate `G2` approval (`approved_by == "Jacob"`, exact `approved_sha256` matches master WAV).
3. Verify single `Lyrics.md` contains matching `song_id` and `source_version`.
4. Copy (never move/overwrite) official WAV to `Audio/Masters/` and `Lyrics.md` to `Song Assets/`.
5. Read back checksums after copy and emit `ACCEPTED` filing receipt.
