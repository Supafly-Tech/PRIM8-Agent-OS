#!/usr/bin/env python3
"""Validate Shakir campaign draft batches before Gate G3 owner review."""
import json
import re
import sys
import unicodedata
from pathlib import Path

REQUIRED_PLATFORMS = {"TikTok", "Instagram Reels", "YouTube Shorts"}
# Remove ordinary email addresses only when no URL path/query follows.
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[a-zA-Z]{2,}(?=[_\s,;!)]|\.(?:\s|$)|$)")
LINK_RE = re.compile(r"""(?ix)
    (?: https?:// | www\. ) [^\s<>"']*
  | (?<![^\W_]|-) (?<![^\W_]\.)
    (?: (?:[^\W_]|-) [\w-]* \. )+
    (?: com|net|org|music|link|app|live|studio|audio|stream|online|site|xyz|social|bio|info|art|club|store|cloud
      # Short endings that are also words (it, me, so, no) need a path to count as a link.
      | (?:ca|co|ee|fi|fm|gg|io|ly|tv|uk)
      | (?!md\b|js\b|py\b)[a-z]{2}(?=/|\#|\?\w|:\d)
      | (?!and/|wav/|mp3/|flac/|txt/|json/|md/|pdf/|png/|jpg/)[a-z]{3,}(?=/) )
    (?![^\W_]|-|\.[^\W_]) (?:[/?\#:][^\s<>"']*)?
  | (?:[\w-]+\.)+(?:com|net|org|link|ee|fi|be|fm|io|co|to)(?:(?-i:[A-Z])[a-z]+|listen|stream|now|today|click|follow|go)
""")
LIVE_CLAIM_RE = re.compile(r"""(?ix) \b (?:
    out\W*(?:right\W*)?(?:now|today|everywhere) | (?:listen|stream|streaming)\W*now
  | now\W*(?:streaming|available|live) | available\W*(?:now|today|everywhere|on)
  | drops\W*(?:today|tonight|tomorrow) 
  # "just dropped my phone" is not a release; "just dropped my new single" is.
  | just\W*dropped(?!\W+(?:my|a|an|the)\b
      (?!(?:\W+\w+){0,2}?\W+(?:single|song|album|track|ep|mixtape|video|record|music|joint)\b)) | pre\W*save(?:\W*(?:now|today))?
  | (?:single|song|album|track)\W*is\W*(?:live|out)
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

def contains_controls(node):
    if isinstance(node, dict):
        return any(k in ("auto_publish", "spend_usd") or contains_controls(v) for k, v in node.items())
    if isinstance(node, list):
        return any(contains_controls(v) for v in node)
    return False


def validate_batch(batch: dict, *, verified_claims: frozenset[tuple[str, str]] = frozenset()) -> tuple[bool, list[str]]:
    errors = []
    if not isinstance(batch, dict):
        return False, ["Expected an object"]
    posts = batch.get("posts", [])
    if not isinstance(posts, list) or not posts or not all(isinstance(p, dict) for p in posts):
        return False, ["Campaign batch contains no posts"]

    if contains_controls({k: v for k, v in batch.items() if k != "posts"}):
        errors.append("Campaign-level spend and publishing controls are unsupported")
    release_verified = batch.get("release_status_verified") is True
    verified_link = batch.get("streaming_link_verified") is True
    approved_urls = batch.get("verified_streaming_urls", [])
    if not isinstance(approved_urls, list) or not all(isinstance(url, str) for url in approved_urls):
        return False, ["verified_streaming_urls must be a list of URLs"]

    rendered = {k: v for k, v in batch.items() if k not in ("verified_streaming_urls", "posts", "song_id")}
    for i, p in enumerate(posts):
        if not isinstance(p.get("platform"), str) or p["platform"] not in REQUIRED_PLATFORMS:
            errors.append(f"Post {i}: invalid platform")
        if p.get("caption") is not None and not isinstance(p["caption"], str):
            errors.append(f"Post {i}: invalid caption")
        if p.get("auto_publish", False) is not False:
            errors.append(f"Post {i}: auto_publish MUST be False prior to Gate G3 approval")
        spend = p.get("spend_usd")
        if spend is None:
            spend = 0
        if isinstance(spend, bool) or not isinstance(spend, (int, float)) or spend != spend:  # NaN != NaN
            errors.append(f"Post {i}: spend_usd must be a number")
        elif spend != 0:
            errors.append(f"Post {i}: nonzero spend blocked without owner approval")
        if any(contains_controls(v) for v in p.values()):
            errors.append(f"Post {i}: nested spending or publishing controls are unsupported")
        body = {k: v for k, v in p.items() if k not in ("platform", "aspect_ratio")}
        fields = [rendered, body]
        texts = texts_to_check(fields)
        rendered_text = " ".join(strings_in(fields))
        texts.extend(texts_to_check(rendered_text))
        # JSON key order can differ from the order in the rendered draft.
        order = ("title", "hook", "on_screen_text", "caption", "cta", "hashtags", "link")
        ordered = [body[k] for k in order if k in body]
        texts.extend(texts_to_check(" ".join(strings_in(ordered))))
        song_id = batch.get("song_id")
        confirmed = (release_verified and verified_link and isinstance(song_id, str)
                     and bool(song_id.strip()) and (song_id, rendered_text) in verified_claims)
        if any(LIVE_CLAIM_RE.search(unicodedata.normalize("NFKC", text).replace("_", " ")) for text in texts) and not confirmed:
            errors.append(f"Post {i}: contains unverified live/pre-save claim without Simone verification")
        if any(not verified_link or not link_is_approved(url, approved_urls)
               for text in texts for url in LINK_RE.findall(EMAIL_RE.sub(" ", unicodedata.normalize("NFKC", text)))):
            errors.append(f"Post {i}: contains a link that has not been verified")
        if p.get("aspect_ratio") not in ("9:16", "vertical"):
            errors.append(f"Post {i}: short-form draft should be 9:16 vertical")

    platforms_present = {p["platform"] for p in posts if isinstance(p.get("platform"), str)}
    if not REQUIRED_PLATFORMS.issubset(platforms_present):
        missing = sorted(REQUIRED_PLATFORMS - platforms_present)
        errors.append(f"Missing platform drafts: {missing}")

    return len(errors) == 0, errors

if __name__ == "__main__":
    if len(sys.argv) == 2:
        try:
            ok, errs = validate_batch(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
        except (OSError, ValueError, RecursionError):
            ok, errs = False, ["Invalid or inaccessible batch"]
        print(json.dumps({"pass": ok, "errors": errs, "local_checks_only": True, "authorized": False}, indent=2))
        sys.exit(0 if ok else 1)
    print(json.dumps({"tool": "shakir_campaign_validator", "status": "ready"}))
