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
      | [a-z]{2}(?=/|\#|\?\w|:\d)
      | (?!and/|wav/|mp3/|flac/|txt/|json/|pdf/|png/|jpg/)[a-z]{3,}(?=/) )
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

# A day, date or time a release could be tied to. "may", "march", "sat" and "sun" are also
# ordinary words, so they need a day number or a lead-in such as "in" or "this".
_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|apr(?:il)?|june?|july?|aug(?:ust)?|sept?(?:ember)?"
          r"|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_ANY_MONTH = rf"(?:{_MONTH}|mar(?:ch)?|may)"
_DAY = r"(?:0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?"
_WHEN = rf"""(?:(?:on|this|next|in|at|by|from|starting|coming)\W{{0,9}}){{0,3}}(?:
    (?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|satur|sun)day s? | (?:mon|tues?|wed|thu(?:rs?)?|fri)
  | {_ANY_MONTH}\W{{0,9}}{_DAY} | {_DAY}\W{{0,9}}(?:of\W{{0,9}})?{_ANY_MONTH} | {_MONTH}
  | (?<=in\ )(?:march|may) | (?<=this\ )(?:march|may) | (?<=next\ )(?:march|may)
  | \d{{1,4}}[./-]\d{{1,2}}(?:[./-]\d{{2,4}})? | the\W{{0,9}}\d{{1,2}}(?:st|nd|rd|th) | 20\d\d | q[1-4]
  | today | tonight | tomorrow | midnight | noon | soon | (?:the\W{{0,9}})?weekend | week | month | year
  | spring | summer | autumn | fall | winter
  | (?:\d+|a\ few|two|three|four|five|six|seven)\W{{0,9}}(?:hour|day|week|month)s?
)\b"""
_NOUN = r"(?:single|song|album|track|ep|mixtape|video|record|music|joint|project)"
_STORES = (r"(?:all\W{0,9}(?:streaming\W{0,9})?platforms|spotify|apple\W{0,9}music|youtube\W{0,9}music|amazon\W{0,9}music"
           r"|tidal|deezer|soundcloud|streaming)")
RELEASE_DATE_RE = re.compile(rf"""(?ix) \b (?:
    (?:drops?|dropping|releas(?:es?|ed|ing)|premier(?:es?|ing)|debuts?|launch(?:es|ing)?|arriv(?:es|ing)
      |lands|landing|coming)\W{{0,9}}{_WHEN}
  | (?:release|drop|launch)\W{{0,9}}(?:date|day)\W{{0,9}}(?:(?:is|set|for|on)\W{{0,9}}){{0,3}}{_WHEN}
  | new\W{{0,9}}(?:\w+\W+)?{_NOUN}\W{{0,9}}(?!soon){_WHEN} | {_WHEN}\W{{0,9}}new\W{{0,9}}{_NOUN}\b
  | {_WHEN}\W{{0,9}}(?:(?:the|my|our|this)\W{{0,9}}{_NOUN}|we|it)\W{{0,9}}(?:drops?|releases?|arrives|lands)\b
  | {_NOUN}\W{{0,9}}(?:arrives|lands|hits|comes)\W{{0,9}}{_WHEN}
  | (?:single|song|album|track|ep|mixtape)\W{{0,9}}(?:'s\W{{0,9}})?out\b(?!\W{{0,9}}(?:of|loud|there|here)\b)
  | it\W?s\W{{0,9}}(?:finally|officially)?\W{{0,9}}out(?=\s*(?:[.!,]|$))
  | available\W{{0,9}}(?:{_WHEN}|for\W{{0,9}}(?:streaming|download|purchase|pre\W{{0,9}}(?:order|save|add)))
  | go(?:es|ing)?\W{{0,9}}live\W{{0,9}}{_WHEN} | (?:listen|stream(?:ing)?|(?:stream|hear|get)\W{{0,9}}it)\W{{0,9}}{_WHEN}
  | (?:streaming\W{{0,9}})?everywhere\W{{0,9}}{_WHEN} | streaming\W{{0,9}}everywhere
  | (?:now|available|out|live|up)\W{{0,9}}on\W{{0,9}}{_STORES} | on\W{{0,9}}{_STORES}\W{{0,9}}(?:now|{_WHEN})\b
  | (?:hits|coming\W{{0,9}}to)\W{{0,9}}{_STORES} | ^\W{{0,9}}live\W{{0,9}}{_WHEN} | pre\W{{0,9}}(?:order|add)\b
  | (?:mark\W{{0,9}}your\W{{0,9}}calendars?|save\W{{0,9}}the\W{{0,9}}date)\b | countdown\W{{0,9}}to\W{{0,9}}(?:release|{_WHEN})
  | (?:\d+|one|two|three|four|five|six|seven|few)\W{{0,9}}(?:hour|day|week)s?\W{{0,9}}(?:left\W{{0,9}})?(?:until|till?)\W{{0,9}}
      (?:the\W{{0,9}})?(?:release|drop|launch|{_NOUN})
) \b""")
# Previously observed missed promotional phrasings, not a general language detector.
PROMO_DATE_RE = re.compile(rf"""(?ix) \b(?:
    yours\W{{0,9}}(?:on\W{{0,9}})?{_WHEN}
  | (?:the\W{{0,9}})?wait\W{{0,9}}ends\W{{0,9}}{_WHEN}
  | set\W{{0,9}}your\W{{0,9}}alarm\W{{0,9}}for\W{{0,9}}{_WHEN}
  | {_WHEN}\W{{0,9}}can['’]?t\W{{0,9}}come\W{{0,9}}soon\W{{0,9}}enough\W{{0,9}}new\W{{0,9}}{_NOUN}
  | sale\W{{0,9}}el\W{{0,9}}(?:lunes|martes|miércoles|miercoles|jueves|viernes|sábado|sabado|domingo)
)\b""")
OUT_WHEN_RE = re.compile(rf"(?ix) (?:\b([^\W\d_]+(?:['\u2019][a-z]+)?)[\ \t]{{1,9}}(?:right\ )?)? \b out\W{{0,9}}{_WHEN}")
STANDALONE_DATE_RE = re.compile(rf"(?ix) \W{{0,9}} (?:{_WHEN}\W{{0,9}}){{1,4}}")
# "I walked out Friday" and "kicked me out Friday" are not releases. "Dropping" and "coming" out are.
EVERYDAY_OUT_RE = re.compile(r"""(?ix) (?!dropping|coming) (?: \w+(?:ed|ing) | me|him|her|us|them|you|everyone(?:\W?s)?|everybody(?:\W?s)?
  | go|goes|went|gone|get|got|run|ran|walk|move|step|slip|snuck|sneak|hang|hung|head|pull|pass|set|stay|stood|stand
  | break|broke|ride|rode|take|took|sold|gave|let|lights|way|night )""")
PUBLIC_FIELDS = ("title", "hook", "on_screen_text", "caption", "cta")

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

def title_pattern(title):
    """Match the song title regardless of case, including forms like #GlassHarbor."""
    words = re.findall(r"\w+", title) if isinstance(title, str) else []
    if not words:
        return None
    return "(?i:" + r"\W{0,9}".join(map(re.escape, words)) + ")"

def has_release_date_claim(text: str, title=None) -> bool:
    text = unicodedata.normalize("NFKC", text).replace("_", " ")
    if RELEASE_DATE_RE.search(text) or PROMO_DATE_RE.search(text):
        return True
    if any(not (m[1] and EVERYDAY_OUT_RE.fullmatch(m[1])) for m in OUT_WHEN_RE.finditer(text)):
        return True
    name = title_pattern(title)
    return bool(name and re.search(
        rf"(?x) {name}\W{{0,9}}(?i:{_WHEN}) | (?i:\b{_WHEN})\W{{0,9}}{name} | (?i:until|till?|countdown\W{{0,9}}to)\W{{0,9}}{name}", text))

def disclosure_decisions(batch: dict) -> list[str]:
    """Not errors: a draft may name the song. Jacob decides at G3 whether the public sees it."""
    if not isinstance(batch, dict) or not isinstance(batch.get("posts"), list):
        return []
    name = title_pattern(batch.get("title"))
    if not name:
        return ["Song title not checked: add the song title to the batch"]
    return [f"Post {i} ({p.get('platform')}): names the song. Jacob decides at G3 whether to make that public"
            for i, p in enumerate(batch["posts"]) if isinstance(p, dict)
            and any(re.search(name, unicodedata.normalize("NFKC", t))
                    for t in texts_to_check([p.get(k) for k in (*PUBLIC_FIELDS, "hashtags")]))]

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
        public = texts_to_check([body.get(k) for k in PUBLIC_FIELDS])
        # The title check stays within one line, so a title beside an unrelated "Friday night" is fine.
        if (any(has_release_date_claim(text) for text in texts)
                or any(has_release_date_claim(text, batch.get("title")) for text in texts_to_check(body))
                or any(STANDALONE_DATE_RE.fullmatch(unicodedata.normalize("NFKC", text)) for text in public)) and not confirmed:
            errors.append(f"Post {i}: contains an unverified release date or availability claim without Simone verification")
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
            batch = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
            ok, errs = validate_batch(batch)
            decisions = disclosure_decisions(batch)
        except (OSError, ValueError, RecursionError):
            ok, errs, decisions = False, ["Invalid or inaccessible batch"], []
        print(json.dumps({"pass": ok, "errors": errs, "decisions_for_jacob": decisions,
                          "local_checks_only": True, "authorized": False}, indent=2))
        sys.exit(0 if ok else 1)
    sys.exit("Usage: python3 campaign_validator.py BATCH.json")
