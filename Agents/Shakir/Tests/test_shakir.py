#!/usr/bin/env python3
"""Independent unit & regression tests for Shakir."""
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

if __name__ == "__main__":
    unittest.main(verbosity=2)
