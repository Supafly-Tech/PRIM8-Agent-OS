# PRIM8 Productions — Portable Agent Operating System (v1.0)

This directory contains the standardized, portable, runtime-independent instructions, workflows, knowledge, tools, memory state, templates, and automated tests for PRIM8 Productions' four-agent core (**COS**, **Simone**, **Dre**, **Shakir**).

## Quick Start
1. **Verify Python & FFmpeg:** Python 3.10+ (stdlib only for core scripts). FFmpeg is optional for WAV metadata, required for real LUFS/LRA/dBTP loudness QC in Dre/COS.
2. **Run Individual Tests:**
   ```bash
   python3 Agents/COS/Tests/test_cos.py
   python3 Agents/Simone/Tests/test_simone.py
   python3 Agents/Dre/Tests/test_dre.py
   python3 Agents/Shakir/Tests/test_shakir.py
   ```
3. **Run Cross-Agent Integration Test (after individual pass):**
   ```bash
   python3 Shared/Workflow-Contracts/integration_test.py
   ```
4. **Windows Deployment Path:** Mirror or extract this folder to `D:\Business\PRIM8 AGENCY\` **after** backing up any existing local `IRV`/`COS`, `Simone`, `Dre`, and `Shakir` folders. Do **not** overwrite conflicting local files without reviewing diffs.

## Governance Reminder
- Development mode is **TEST / READ-ONLY** by default.
- Zero spending, public posting, music releases, deletion, external sharing, credential storage, or permission expansion without Jacob Garcia's explicit approval.
- Live accounts (UnitedMasters, Spotify for Artists, Apple Music for Artists, TikTok, Instagram, YouTube) require secure first-run onboarding via official connectors or sign-in handoff.
