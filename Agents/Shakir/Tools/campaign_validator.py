#!/usr/bin/env python3
"""Validate Shakir campaign draft batches before Gate G3 owner review."""
import json
import re
import sys
import unicodedata
from pathlib import Path

REQUIRED_PLATFORMS = {"TikTok", "Instagram Reels", "YouTube Shorts"}
# Links: http(s):// or www., any domain followed by /path, or a bare com/net/org/fm domain.
# Underscores around a link do not hide it. An "@" hides a link only when it is part of an
# email address: a name before it (not just "@handle"), or a domain after it.
LINK_RE = re.compile(r"""(?ix)
    (?: https?:// | (?<![^\W_]@) (?<![^\W_][_+-]@) www\. ) [^\s<>"']*
  | (?<![^\W_]|-) (?<![^\W_]\.) (?<![^\W_]@) (?<![^\W_][_+-]@)
    (?: (?:[^\W_]|-) [\w-]* \. )+
    (?: (?:com|net|org|fm) (?![^\W_]|-|\.[^\W_]|[\w.+-]*@[^\W_]) (?:[/?#:][^\s<>"']*)?
      | [^\W\d_]{2,} / [^\s<>"']* )
""")
LIVE_CLAIM_RE = re.compile(r"""(?ix) \b (?:
    out \s+ (?: right \s+ )? now | out \s+ today | out \s+ everywhere
  | stream \s+ now | streaming \s+ now | now \s+ streaming
  | available \s+ (?: now | today | everywhere ) | drops \s+ today
  | pre (?: - | \s+ )? save \s+ now
) \b""")

TRAILING_PUNCTUATION = ".,;:!?)]}\u201d\u2019\u2026"

def link_is_approved(url: str, approved_urls: list[str]) -> bool:
    """Exact match, allowing for sentence punctuation or brackets written right after the link."""
    while url not in approved_urls:
        if not url or url[-1] not in TRAILING_PUNCTUATION:
            return False
        url = url[:-1]
    return True

def strings_in(node):
    """Every string value at any depth."""
    if isinstance(node, str):
        yield node
    elif isinstance(node, (dict, list)):
        for value in node.values() if isinstance(node, dict) else node:
            yield from strings_in(value)

def texts_to_check(post) -> list[str]:
    """Each string as written and without invisible format characters (Unicode Cf).
    Both are checked: removing a character can join a claim or link to the next word."""
    texts = []
    for text in strings_in(post):
        texts += [text, "".join(c for c in text if unicodedata.category(c) != "Cf")]
    return texts

def validate_batch(batch: dict) -> tuple[bool, list[str]]:
    errors = []
    posts = batch.get("posts", [])
    if not posts:
        return False, ["Campaign batch contains no posts"]

    release_verified = batch.get("release_status_verified") is True
    verified_link = batch.get("streaming_link_verified") is True
    approved_urls = batch.get("verified_streaming_urls", [])
    if not isinstance(approved_urls, list) or not all(isinstance(url, str) for url in approved_urls):
        return False, ["verified_streaming_urls must be a list of URLs"]

    for i, p in enumerate(posts):
        if p.get("auto_publish"):
            errors.append(f"Post {i}: auto_publish MUST be False prior to Gate G3 approval")
        spend = p.get("spend_usd")
        if spend is None:
            spend = 0
        if isinstance(spend, bool) or not isinstance(spend, (int, float)) or spend != spend:  # NaN != NaN
            errors.append(f"Post {i}: spend_usd must be a number")
        elif spend > 0:
            errors.append(f"Post {i}: ad spend > $0 blocked without owner approval")
        texts = texts_to_check(p)
        if any(LIVE_CLAIM_RE.search(text) for text in texts) and not (release_verified and verified_link):
            errors.append(f"Post {i}: contains unverified live/pre-save claim without Simone verification")
        if any(not verified_link or not link_is_approved(url, approved_urls)
               for text in texts for url in LINK_RE.findall(text)):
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
