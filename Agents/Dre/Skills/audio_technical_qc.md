# Skill: Audio Technical QC
Run `python3 Agents/Dre/Tools/audio_qc.py --input <candidate.wav> --source <original.wav>`.
Verifies original SHA-256 is intact, measures sample rate/channels/bit depth/duration, and measures real `ebur128` LUFS/LRA/dBTP when `ffmpeg` is available.
