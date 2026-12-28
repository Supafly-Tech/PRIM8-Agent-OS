#!/usr/bin/env python3
"""Validate Shakir campaign draft batches before Gate G3 owner review."""
import json
import re
import sys
from pathlib import Path

REQUIRED_PLATFORMS = {"TikTok", "Instagram Reels", "YouTube Shorts"}
LINK_RE = re.compile(r"""(?i)(?:https?://|www\.)[^\s<>"']*""")
LIVE_CLAIM_RE = re.compile(r"(?i)\b(out now|out today|stream now|available now|available today|available everywhere|drops today|pre-?save now)\b")

TRAILING_PUNCTUATION = ".,;:!?)]}\u201d\u2019\u2026"

def link_is_approved(url: str, approved_urls: list[str]) -> bool:
    """Exact match, allowing for sentence punctuation or brackets written right after the link."""
    while url not in approved_urls:
        if not url or url[-1] not in TRAILING_PUNCTUATION:
            return False
        url = url[:-1]
    return True

def validate_batch(batch: dict) -> tuple[bool, list[str]]:
    errors = []
    posts = batch.get("posts", [])
    if not posts:
        return False, ["Campaign batch contains no posts"]

    release_verified = bool(batch.get("release_status_verified", False))
    verified_link = batch.get("streaming_link_verified") is True
    approved_urls = batch.get("verified_streaming_urls", [])
    if not isinstance(approved_urls, list) or not all(isinstance(url, str) for url in approved_urls):
        return False, ["verified_streaming_urls must be a list of URLs"]

    for i, p in enumerate(posts):
        if p.get("auto_publish"):
            errors.append(f"Post {i}: auto_publish MUST be False prior to Gate G3 approval")
        if p.get("spend_usd", 0) > 0:
            errors.append(f"Post {i}: ad spend > $0 blocked without owner approval")
        caption = p.get("caption", "")
        if LIVE_CLAIM_RE.search(caption) and not (release_verified and verified_link):
            errors.append(f"Post {i}: contains unverified live/pre-save claim without Simone verification")
        if any(not verified_link or not link_is_approved(url, approved_urls) for url in LINK_RE.findall(caption)):
            errors.append(f"Post {i}: contains a link that has not been verified")
        if p.get("aspect_ratio") not in {"9:16", "vertical"}:
            errors.append(f"Post {i}: short-form draft should be 9:16 vertical (got {p.get('aspect_ratio')})")

    platforms_present = {p.get("platform") for p in posts}
    if not REQUIRED_PLATFORMS.issubset(platforms_present):
        missing = sorted(REQUIRED_PLATFORMS - platforms_present)
        errors.append(f"Missing platform drafts: {missing}")

    return len(errors) == 0, errors

if __name__ == "__main__":
    if len(sys.argv) == 2:
        ok, errs = validate_batch(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
        print(json.dumps({"pass": ok, "errors": errs}, indent=2))
        sys.exit(0 if ok else 1)
    print(json.dumps({"tool": "shakir_campaign_validator", "status": "ready"}))
