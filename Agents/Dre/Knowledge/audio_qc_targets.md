# Dre Audio QC Targets
- Integrated loudness: **`-14.0` to `-9.0` LUFS**
- True peak: **`<= -1.0` dBTP**
- Preserve WAV quality (no destructive re-encoding); never overwrite original audio.
- If audio cannot be heard in the active runtime, explicitly log `LISTENING_REVIEW: NOT_HEARD` — never fabricate listening observations.
