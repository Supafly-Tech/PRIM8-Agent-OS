#!/usr/bin/env python3
"""Independent unit & regression tests for Shakir."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Tools"))
import onboarding_check
import campaign_validator
import perf_analyzer

class TestShakir(unittest.TestCase):
    def test_reuses_cos_authorized_connections(self):
        cos_state = {
            "connections": {
                "TikTok": {"status": "CONNECTED_READ_ONLY", "artist_account_confirmed": "Nikó"},
                "Instagram": {"status": "NOT_CONNECTED"},
            }
        }
        res = onboarding_check.check_with_reuse(cos_state)
        by_p = {p["platform"]: p for p in res["platforms"]}
        self.assertEqual(by_p["TikTok"]["status"], "REUSED_FROM_COS")
        self.assertFalse(by_p["TikTok"]["duplicate_auth_requested"])
        self.assertEqual(by_p["Instagram"]["status"], "NOT_CONNECTED")
        self.assertEqual(by_p["YouTube"]["status"], "NOT_CONNECTED")

    def test_campaign_validator_blocks_unverified_claims_and_autopublish(self):
        bad_batch = {
            "release_status_verified": False,
            "streaming_link_verified": False,
            "posts": [
                {"platform": "TikTok", "aspect_ratio": "9:16", "caption": "OUT NOW! Stream now!", "auto_publish": True, "spend_usd": 20},
            ],
        }
        ok, errs = campaign_validator.validate_batch(bad_batch)
        self.assertFalse(ok)
        self.assertTrue(len(errs) >= 3)

    def test_campaign_validator_passes_clean_draft_batch(self):
        good_batch = {
            "release_status_verified": False,
            "streaming_link_verified": False,
            "posts": [
                {"platform": "TikTok", "aspect_ratio": "9:16", "caption": "Some nights make the whole room feel quieter.", "auto_publish": False, "spend_usd": 0},
                {"platform": "Instagram Reels", "aspect_ratio": "9:16", "caption": "Follow Nikó for the next chapter.", "auto_publish": False, "spend_usd": 0},
                {"platform": "YouTube Shorts", "aspect_ratio": "9:16", "caption": "New story loading.", "auto_publish": False, "spend_usd": 0},
            ],
        }
        ok, errs = campaign_validator.validate_batch(good_batch)
        self.assertTrue(ok, errs)

    def test_perf_analyzer_handles_missing_retention(self):
        res = perf_analyzer.analyze_posts([
            {"title": "Wake Up", "platform": "TikTok", "views": 1000, "likes": 78, "avg_watch_sec": None, "completion_rate": None},
        ])
        self.assertEqual(res["overall_like_rate_pct"], 7.8)
        self.assertEqual(res["posts_missing_retention"], 1)
        self.assertEqual(res["items"][0]["retention_status"], "UNAVAILABLE")

    def test_campaign_validator_blocks_more_claims_and_unchecked_links(self):
        for caption in ("Available now", "New single out today", "Listen https://example.com/x"):
            posts = [{"platform": p, "aspect_ratio": "9:16", "caption": caption, "auto_publish": False, "spend_usd": 0}
                     for p in campaign_validator.REQUIRED_PLATFORMS]
            ok, _ = campaign_validator.validate_batch({"posts": posts})
            self.assertFalse(ok, caption)

    def test_every_caption_url_needs_release_specific_verification(self):
        approved = "https://example.com/release"
        posts = [{"platform": platform, "aspect_ratio": "9:16", "caption": approved}
                 for platform in campaign_validator.REQUIRED_PLATFORMS]
        batch = {"posts": posts, "streaming_link_verified": True}
        self.assertFalse(campaign_validator.validate_batch(batch)[0])
        batch["verified_streaming_urls"] = [approved]
        self.assertTrue(campaign_validator.validate_batch(batch)[0])
        posts[0]["caption"] += " https://example.com/other"
        self.assertFalse(campaign_validator.validate_batch(batch)[0])

    def test_verified_link_inside_brackets_or_before_punctuation(self):
        approved = "https://example.com/release"
        def check(caption):
            posts = [{"platform": p, "aspect_ratio": "9:16", "caption": caption}
                     for p in campaign_validator.REQUIRED_PLATFORMS]
            return campaign_validator.validate_batch({"posts": posts, "streaming_link_verified": True,
                                                      "verified_streaming_urls": [approved]})[0]
        for caption in (f"Listen ({approved}).", f"Listen: {approved}, then follow.", f"Hear it [{approved}]!"):
            self.assertTrue(check(caption), caption)
        for caption in (f"Listen ({approved}/other).", f"Listen {approved}2", "Listen (https://example.com/other)."):
            self.assertFalse(check(caption), caption)

    @staticmethod
    def _check(caption="", batch=None, **post_fields):
        posts = [{"platform": p, "aspect_ratio": "9:16", "caption": caption, **post_fields}
                 for p in campaign_validator.REQUIRED_PLATFORMS]
        return campaign_validator.validate_batch({**(batch or {}), "posts": posts})

    def test_links_without_http_or_www_must_be_verified(self):
        links = ("open.spotify.com/track/abc", "linktr.ee/niko", "youtu.be/abc", "unitedmasters.com")
        for link in links:
            for caption in (link, f"Listen: {link}.", f"Listen...{link}"):
                ok, errs = self._check(caption)
                self.assertFalse(ok, caption)
                self.assertIn("contains a link that has not been verified", errs[0])
        for caption in ("niko.net", "niko.ORG", "niko.fm", "Nikó.com", "youtube.com/@niko"):
            self.assertFalse(self._check(caption)[0], caption)

    def test_file_like_domains_with_paths_need_exact_verification(self):
        for url in ("listen.md/track", "music.py/album", "site.js/play"):
            with self.subTest(url=url):
                batch = {"streaming_link_verified": True, "verified_streaming_urls": [url]}
                self.assertFalse(self._check(url)[0])
                self.assertFalse(self._check(url + "2", batch)[0])
                self.assertTrue(self._check(f"Listen ({url}).", batch)[0])
        self.assertTrue(self._check("See Lyrics.md, main.js and script.py")[0])

    def test_bare_domain_link_passes_only_on_exact_verified_match(self):
        approved = "open.spotify.com/track/abc"
        batch = {"streaming_link_verified": True, "verified_streaming_urls": [approved, "unitedmasters.com"]}
        for caption in (f"Listen {approved}.", "Find it on unitedmasters.com."):
            ok, errs = self._check(caption, batch)
            self.assertTrue(ok, errs)
        for caption in (f"{approved}d", "unitedmasters.com/other", "unitedmasters.com?ref=x"):
            self.assertFalse(self._check(caption, batch)[0], caption)
        self.assertFalse(self._check(approved, {**batch, "streaming_link_verified": False})[0])

    def test_emails_and_dotted_words_are_not_links(self):
        for caption in ("Vol.2 is in my head. Nikó.Forever", "Book: niko@unitedmasters.com.",
                        "niko.music@example.co.uk", "niko.com@example.org", "team@www.example.com"):
            ok, errs = self._check(caption)
            self.assertTrue(ok, f"{caption}: {errs}")

    def test_at_sign_does_not_hide_a_link(self):
        for caption in ("@linktr.ee/niko", "@open.spotify.com/track/abc", "@www.evil.com/x", "New: @niko.fm",
                        ".@linktr.ee/niko", "_@linktr.ee/niko_", "unitedmasters.com@ midnight"):
            ok, errs = self._check(caption)
            self.assertFalse(ok, caption)
            self.assertIn("contains a link that has not been verified", errs[0])

    def test_links_glued_to_underscores_are_detected(self):
        for caption in ("_unitedmasters.com_", "__unitedmasters.com__", "unitedmasters.com_new",
                        "_youtu.be/abc_", "_open.spotify.com/track/abc", "_.linktr.ee/niko"):
            ok, errs = self._check(caption)
            self.assertFalse(ok, caption)
            self.assertIn("contains a link that has not been verified", errs[0])
        batch = {"streaming_link_verified": True,
                 "verified_streaming_urls": ["unitedmasters.com", "my_page.example.com/x"]}
        for caption in ("_unitedmasters.com_", "my_page.example.com/x"):
            ok, errs = self._check(caption, batch)
            self.assertTrue(ok, f"{caption}: {errs}")

    def test_emails_with_underscores_and_tags_are_not_links(self):
        for caption in ("niko_@unitedmasters.com", "team_@www.example.com", "niko_music.com@example.org",
                        "niko.com_@example.org", "niko.com+news@example.org", "_niko@unitedmasters.com_"):
            ok, errs = self._check(caption)
            self.assertTrue(ok, f"{caption}: {errs}")

    def test_live_claims_are_caught_across_any_whitespace(self):
        for caption in ("OUT\nNOW", "out  now", "out\tnow", "Out\u00a0now", "New song\nAVAILABLE\r\nTODAY",
                        "pre-save\nnow", "Streaming now", "streaming\nnow"):
            ok, errs = self._check(caption)
            self.assertFalse(ok, repr(caption))
            self.assertIn("unverified live/pre-save claim", errs[0])

    def test_every_string_field_is_checked_at_any_depth(self):
        for field in ("hook", "cta", "title", "link", "hashtags", "on_screen_text", "anything_else"):
            for wrap in (lambda t: t, lambda t: ["#niko", t], lambda t: {"scenes": [{"text": t}]}):
                ok, errs = self._check(**{field: wrap("OUT NOW")})
                self.assertFalse(ok, field)
                self.assertIn("unverified live/pre-save claim", errs[0])
                ok, errs = self._check(**{field: wrap("linktr.ee/niko")})
                self.assertFalse(ok, field)
                self.assertIn("contains a link that has not been verified", errs[0])
        approved = "https://example.com/release"
        ok, errs = self._check(batch={"streaming_link_verified": True, "verified_streaming_urls": [approved]},
                               link=approved, cta=None, duration_sec=15)
        self.assertTrue(ok, errs)

    def test_more_live_claim_wordings_are_caught(self):
        for caption in ("pre save now", "PRE\nSAVE NOW", "Pre  Save\tnow", "out right now", "Now streaming",
                        "now\nstreaming", "Out everywhere"):
            ok, errs = self._check(caption)
            self.assertFalse(ok, repr(caption))
            self.assertIn("unverified live/pre-save claim", errs[0])

    def test_invisible_format_characters_do_not_hide_claims_or_links(self):
        for caption in ("O\u200bUT NOW", "out\u200b now", "stream n\u00adow", "pre\u2060save now",
                        "available now\u200bhere"):
            ok, errs = self._check(caption)
            self.assertFalse(ok, repr(caption))
            self.assertIn("unverified live/pre-save claim", errs[0])
        for caption in ("linktr\u200b.ee/niko", "unitedmasters.c\u200dom", "unitedmasters.com\u200bnew"):
            ok, errs = self._check(caption)
            self.assertFalse(ok, repr(caption))
            self.assertIn("contains a link that has not been verified", errs[0])

    def test_everyday_wording_is_not_a_link_or_release_claim(self):
        for caption in ("New track soon.No rush", "Stay tuned.so close", "Working on it.me and the crew",
                        "mixed in audacity 4.0.it slaps", "Watch now", "I just dropped my phone"):
            ok, errs = self._check(caption)
            self.assertTrue(ok, f"{caption}: {errs}")
        for caption in ("Just dropped!", "just dropped my new single", "just dropped the video",
                        "bit.ly", "distrokid.co", "site.so/niko"):
            self.assertFalse(self._check(caption)[0], caption)

    def test_campaign_batch_template_passes(self):
        template = Path(__file__).resolve().parents[1] / "Templates/campaign_batch_template.json"
        ok, errs = campaign_validator.validate_batch(json.loads(template.read_text(encoding="utf-8")))
        self.assertTrue(ok, errs)

    def test_release_status_verified_must_be_boolean_true(self):
        for value in ("false", "true", 1, None):
            batch = {"release_status_verified": value, "streaming_link_verified": True}
            self.assertFalse(self._check("Out now", batch)[0], repr(value))
        posts = [dict(platform=p, caption="Out now", aspect_ratio="vertical")
                 for p in campaign_validator.REQUIRED_PLATFORMS]
        batch = dict(posts=posts, song_id="CAT-001", release_status_verified=True, streaming_link_verified=True)
        ok, errs = campaign_validator.validate_batch(batch, verified_claims=frozenset({("CAT-001", "Out now")}))
        self.assertTrue(ok, errs)

    def test_null_caption_and_spend_are_empty_and_zero(self):
        ok, errs = self._check(caption=None, spend_usd=None)
        self.assertTrue(ok, errs)

    def test_non_number_spend_is_an_error(self):
        for value in ("20", "0", "", True, False, [], {}, float("nan")):
            ok, errs = self._check(spend_usd=value)
            self.assertFalse(ok, repr(value))
            self.assertIn("spend_usd must be a number", errs[0])

    def test_perf_analyzer_blank_totals_are_not_zero(self):
        res = perf_analyzer.analyze_posts([{"title": "A"}, {"title": "B", "views": None, "likes": None}])
        self.assertIsNone(res["total_views"])
        self.assertIsNone(res["total_likes"])
        self.assertIsNone(res["overall_like_rate_pct"])
        res = perf_analyzer.analyze_posts([{"views": 0, "likes": 0}])
        self.assertEqual((res["total_views"], res["total_likes"]), (0, 0))
        self.assertIsNone(res["overall_like_rate_pct"])

    def test_perf_analyzer_like_rate_uses_only_posts_with_both_numbers(self):
        res = perf_analyzer.analyze_posts([
            {"views": 1000, "likes": 50},
            {"views": 9000, "likes": None},
            {"views": None, "likes": 400},
        ])
        self.assertEqual((res["total_views"], res["total_likes"]), (10000, 450))
        self.assertEqual(res["overall_like_rate_pct"], 5.0)
        res = perf_analyzer.analyze_posts([{"views": 100}, {"likes": 7}])
        self.assertEqual((res["total_views"], res["total_likes"]), (100, 7))
        self.assertIsNone(res["overall_like_rate_pct"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
