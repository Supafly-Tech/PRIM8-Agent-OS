#!/usr/bin/env python3
"""Independent unit & regression tests for Shakir."""
import json
import sys
import time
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

    DATE_ERROR = "unverified release date or availability claim"

    def test_unconfirmed_release_dates_and_availability_are_flagged(self):
        for caption in (
                "Out Friday", "OUT FRIDAY!", "#OutFriday", "out this Friday", "Out next week", "Out 1/15",
                "Out January 15", "out on Jan 15th", "Out 2027-01-15", "Out 15 January", "Out in January", "Out in 3 days",
                "Out at midnight", "Out soon", "Out tomorrow", "Out Q1", "O\u200but Friday", "out\nFriday",
                "The song comes out Friday", "Dropping Friday", "Drops 1/15", "We drop Friday", "Friday we drop",
                "Drop date: January 15", "Releasing January 15", "Release date: 01/15/2027", "Release day is Friday",
                "Released today", "Coming Friday", "Coming soon", "Coming this summer", "Arrives Friday",
                "New single Friday", "Friday: new song", "Tomorrow, the single drops", "Premieres Friday",
                "Mark your calendars, January 15", "Available Friday", "Available for streaming",
                "On all platforms Friday", "On Spotify now", "Now on Spotify", "Streaming everywhere",
                "Stream it Friday", "Listen Friday", "Goes live Friday", "Pre-order today", "Pre-add on Apple Music",
                "Hits streaming Friday", "See you Friday. Song out then", "It's finally out", "It\u2019s out!",
                "3 days until release", "Countdown to Friday", "Midnight. Friday.", "January 15", "Coming to Spotify January 15", "Live Friday"):
            with self.subTest(caption=caption):
                ok, errs = self._check(caption)
                self.assertFalse(ok)
                self.assertTrue(any(self.DATE_ERROR in e for e in errs), errs)

    def test_release_date_next_to_the_song_title_is_flagged(self):
        for caption in ("Glass Harbor. Friday.", "Glass Harbor 1.15.27", "GLASS HARBOR this Friday",
                        "#GlassHarborFriday", "This Friday. Glass Harbor.", "Two days left until Glass Harbor"):
            with self.subTest(caption=caption):
                ok, errs = self._check(caption, {"title": "Glass Harbor"})
                self.assertFalse(ok)
                self.assertIn(self.DATE_ERROR, errs[0])

    def test_release_date_is_found_in_other_fields_and_split_lines(self):
        for fields in ({"hook": "Out Friday"}, {"cta": "Drops January 15"}, {"hashtags": ["#hiphop", "#OutFriday"]},
                       {"on_screen_text": ["Out", "Friday"]}, {"hook": "Coming", "caption": "January 15"}):
            with self.subTest(fields=fields):
                self.assertFalse(self._check(**fields)[0])

    def test_drafts_without_a_release_claim_pass(self):
        for caption in (
                "Leaving a port town at dawn.", "Friday night in the studio", "I left on a Friday",
                "Every Friday I drive past the dock", "I walked out Friday and never looked back",
                "Moving out Friday", "We slipped out at midnight", "They kicked me out Friday", "We hung out Friday",
                "Out on the dock at dawn", "Out in the sun", "Out of town by dawn", "Out here every night",
                "Slip out quietly, or say goodbye first?", "Would you leave before anyone woke up?",
                "Drop a comment", "Drop your city below", "Drops of rain on the dock", "Coming home for the summer",
                "Winter is coming", "The lights come on in March", "May the harbor hold you", "It may rain",
                "Release the rope", "I had to release it all", "Available light only", "Live from the studio",
                "We live by the water", "1/2 of the story", "12s dock walk", "It's out of my hands",
                "I can't get this song out of my head", "That feeling hits at midnight", "Tell me tonight", "Everyone\u2019s out tonight"):
            with self.subTest(caption=caption):
                ok, errs = self._check(caption)
                self.assertTrue(ok, errs)
        ok, errs = self._check("One box left.", target_slot="Friday 6pm, Jacob to decide",
                               notes="No release date is verified.")
        self.assertTrue(ok, errs)

    def test_title_beside_an_everyday_line_passes_and_long_text_stays_fast(self):
        ok, errs = self._check("Three days on the road", {"title": "Glass Harbor"})
        self.assertTrue(ok, errs)
        start = time.monotonic()
        for text in ("out ", "on ", "new ", "in the ", "Friday ", "."):
            campaign_validator.has_release_date_claim(text * (20000 // len(text)), "Glass Harbor")
        self.assertLess(time.monotonic() - start, 10)

    def test_confirmed_release_date_needs_simones_exact_song_and_wording(self):
        posts = [dict(platform=p, caption="Out Friday", aspect_ratio="9:16")
                 for p in campaign_validator.REQUIRED_PLATFORMS]
        batch = dict(posts=posts, song_id="CAT-101", release_status_verified=True, streaming_link_verified=True)
        confirmed = frozenset({("CAT-101", "Out Friday")})
        ok, errs = campaign_validator.validate_batch(batch, verified_claims=confirmed)
        self.assertTrue(ok, errs)
        # Ticking the boxes inside the draft is not a confirmation.
        self.assertFalse(campaign_validator.validate_batch(batch)[0])
        self.assertFalse(campaign_validator.validate_batch({**batch, "song_id": "CAT-102"}, verified_claims=confirmed)[0])
        self.assertFalse(campaign_validator.validate_batch({**batch, "release_status_verified": False},
                                                           verified_claims=confirmed)[0])
        posts[0]["caption"] = "Out Saturday"
        self.assertFalse(campaign_validator.validate_batch(batch, verified_claims=confirmed)[0])

    def test_previously_documented_release_claim_misses(self):
        # Exact examples preserved in the Dec 30 follow-up plan.
        for caption in ("Yours on Friday", "The wait ends Friday",
                        "Set your alarm for midnight Friday",
                        "Friday can't come soon enough. New music.", "Sale el viernes"):
            with self.subTest(caption=caption):
                ok, errs = self._check(caption, {"title": "Glass Harbor"})
                self.assertFalse(ok, caption)
                self.assertTrue(any(self.DATE_ERROR in e for e in errs), errs)

    def test_mixed_case_title_claims_and_disclosures(self):
        for caption in ("glass harbor. Friday.", "#glassharborfriday", "Glass harbor Friday"):
            with self.subTest(caption=caption):
                batch = {"title": "Glass Harbor"}
                ok, errs = self._check(caption, batch)
                decisions = campaign_validator.disclosure_decisions(
                    {**batch, "posts": [{"platform": "TikTok", "caption": caption}]})
                self.assertFalse(ok)
                self.assertIn(self.DATE_ERROR, errs[0])
                self.assertTrue(any("Jacob" in decision for decision in decisions), decisions)

    def test_song_title_is_allowed_and_listed_for_jacob(self):
        batch = {"title": "Glass Harbor"}
        ok, errs = self._check("Nikó in the studio with Glass Harbor", batch)
        self.assertTrue(ok, errs)
        def decisions(caption, **extra):
            return campaign_validator.disclosure_decisions(
                {**batch, **extra, "posts": [{"platform": "TikTok", "caption": caption}]})
        self.assertIn("Post 0 (TikTok)", decisions("Nikó, #GlassHarbor")[0])
        self.assertIn("Jacob", decisions("Glass Harbor")[0])
        self.assertEqual(decisions("Leaving a port town at dawn."), [])
        self.assertIn("not checked", decisions("Glass Harbor", title="")[0])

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
