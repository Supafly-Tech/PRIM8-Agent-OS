# Skill: Verify Dre's Single Lyrics.md & Audio Metadata
**Rule:** COS **never** generates a duplicate `Lyrics.md`. COS verifies Dre's file.
1. Run `python3 Agents/COS/Tools/audio_meta_audit.py --audio <wav> --lyrics <Lyrics.md> --song-id CAT-### --source-version v01`.
2. Verify exactly ONE `Lyrics.md` exists for the song version, containing `song_id`, `source_version`, timestamps, and uncertain-word flags where applicable.
3. Confirm WAV file type, sample rate, channels, bit depth, SHA-256 checksum, and (when `ffmpeg` is available) integrated LUFS (`-14` to `-9` LUFS) and true peak (`<= -1.0` dBTP).
4. If `ffmpeg` or playback is unavailable, report `UNMEASURED` / `NOT_HEARD` honestly.
