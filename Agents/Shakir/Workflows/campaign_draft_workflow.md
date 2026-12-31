# Workflow: Campaign Draft Batch (Pre-Approval)
- **Trigger:** Approved assignment with verified `song_id` and assets.
- **Inputs:** Verified release facts, approved clips/covers, optional historical metrics.
- **Tools:** `Agents/Shakir/Tools/campaign_validator.py`.
- **Ordered Actions:**
  1. Check Simone's receipt as described under "Receiving a handoff" in `Shared/Workflow-Contracts/status_vocabulary.md`. Draft TikTok, Reels, and Shorts items (`MESSAGE` / `SONG` / `STORY`).
  2. Run `campaign_validator.py` to block unverified release dates, availability claims and links, fake metrics, or non-approved auto-publish flags.
  3. Deliver draft batch to Jacob for Gate **G3** approval. Save in the receipt's `public_disclosures` everything that would become public, including each `decisions_for_jacob` line.
- **Decisions & Approvals:** Gate **G3** mandatory before any public action.
- **Expected Outputs:** Validated `campaign_batch.json`.
- **Completion Criteria:** Zero validator errors; status `READY FOR REVIEW`.
- **Exception Handling:** Unverified release links/dates trigger `BLOCKED` until Simone confirms.
- **Handoff Format:** Common handoff JSON to `Jacob` (and `COS` visibility copy).
