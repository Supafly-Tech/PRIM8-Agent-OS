# Skill: Rename Protection Gate
Before renaming any file or directory:
1. Check if the target path already exists or contains any files.
2. If non-empty, **STOP** and return `APPROVAL_REQUIRED` with source path, target path, file count, and impact.
3. Only proceed after Jacob's explicit, scope-specific approval.
