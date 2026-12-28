# Skill: Secure Social Account Onboarding (With COS Reuse)
Run `python3 Agents/Shakir/Tools/onboarding_check.py --cos-state Agents/COS/Memory/task_state.json`.
Reuses COS's approved Nikó connections for TikTok, Instagram, and YouTube; only requests auth for genuinely missing accounts via official connector or owner sign-in handoff.
