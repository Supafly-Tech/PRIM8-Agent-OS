# Skill: Song Intake & Duplicate Detection
1. Validate incoming audio file exists and compute SHA-256 checksum.
2. Check ledger for duplicate SHA-256 or normalized title match.
3. If duplicate found, halt creation and flag exact existing `CAT-###` ID.
4. Otherwise assign next `CAT-###`, create standard working skeleton in the approved workspace, preserve original unchanged, and emit verified intake packet for Dre.
