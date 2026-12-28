# Workflow: Dre Mix, Master & Iterative QC
- **Trigger:** Verified intake packet received from Simone.
- **Inputs:** Authorized source WAV/stems, `song_id`, version.
- **Tools:** `audio_qc.py`, `master_export_gate.py`, authorized DAW/mastering engine.
- **Ordered Actions:**
  1. Verify source SHA-256 and copy to working directory (preserve original untouched).
  2. Analyze audio/stems and perform mixing/mastering on versioned working copy.
  3. Run `audio_qc.py` — iterate until `-14` to `-9` LUFS and `<= -1.0` dBTP pass (or report exact shortfall).
  4. Present exact candidate WAV + QC evidence + `Lyrics.md` to Jacob for **Gate G2 listening approval**.
  5. Only after G2 approval with matching SHA-256, run `master_export_gate.py` to produce official WAV export.
- **Decisions & Approvals:** Mandatory Gate `G2` from Jacob before official export.
- **Expected Outputs:** Official master WAV, QC JSON report, handoff receipt to Simone.
- **Completion Criteria:** Simone acknowledges receipt (`ACCEPTED`).
- **Exception Handling:** Missing `ffmpeg`/DAW or playback unavailable → log honestly (`UNMEASURED` / `NOT_HEARD`), never invent pass.
- **Handoff Format:** Common handoff JSON to `Simone`.
