"""Tests of the catalog read and the per-model checks, standard library only. Nothing here calls the network.

  python3 -m unittest discover -s tests

The checks are run against tests/catalog.fixture.json, a copy of GET https://loopling.ai/v1/models frozen on
2026-12-18 (PixVerse V7's and Kling 4.0's cards joined it on 2026-12-22; MAGI-2.5's, and what every card says of a prompt
and of a last frame, on 2026-12-29), so they say what each model took that day and do not move when the catalog does. The snapshot the pack
ships (models.snapshot.json, refreshed daily) is only asked to be a catalog every model of which can be offered.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("loopling_models", PACK / "loopling_models.py")
models = importlib.util.module_from_spec(spec)
sys.modules["loopling_models"] = models
spec.loader.exec_module(models)

FIXTURE = PACK / "tests" / "catalog.fixture.json"
SNAPSHOT = json.loads(FIXTURE.read_text(encoding="utf-8"))
CATALOG = models.load_catalog("https://loopling.ai/v1", snapshot=FIXTURE, offline=True)
IMAGE = "https://example.com/a.png"


def body(model: str, **fields) -> dict:
    card = CATALOG.get(model)
    base = {
        "model": model,
        "prompt": "a kite over a cliff",
        "resolution": card["constraints"]["resolutions"][0],
        "aspect_ratio": "16:9",
        "duration": 5,
        "generate_audio": True,
    }
    base.update(fields)
    return {key: value for key, value in base.items() if value is not None}


class ShippedSnapshotTests(unittest.TestCase):
    """Whatever the daily refresh wrote: it must still be a catalog the nodes can offer."""

    def setUp(self):
        self.catalog = models.load_catalog("https://loopling.ai/v1", offline=True)

    def test_it_is_a_catalog_with_models(self):
        self.assertEqual(self.catalog.source, "snapshot")
        self.assertTrue(self.catalog.ids())
        self.assertTrue(self.catalog.resolutions())
        self.assertTrue(self.catalog.aspect_ratios())
        shortest, longest = self.catalog.duration_range()
        self.assertLessEqual(shortest, longest)

    def test_every_model_takes_a_plain_request_inside_its_own_limits(self):
        for card in self.catalog.models:
            limits = card["constraints"]
            plain = {
                "model": card["id"], "prompt": "a kite over a cliff", "resolution": limits["resolutions"][0],
                "aspect_ratio": limits["aspect_ratios"][0], "duration": limits["duration_seconds"]["min"], "generate_audio": True,
            }
            models.prepare_request(card, plain)
            self.assertIn(card["id"], models.model_line(card))


class CatalogTests(unittest.TestCase):
    def test_the_fixture_lists_every_family(self):
        ids = CATALOG.ids()
        for wanted in ("seedance-2.5", "seedance-2.0", "kling-4.5", "muse-video-2", "happywan", "magi-2"):
            self.assertIn(wanted, ids)
        self.assertEqual(CATALOG.source, "snapshot")

    def test_the_live_catalog_wins_and_a_new_model_needs_no_release(self):
        extra = json.loads(json.dumps(SNAPSHOT))
        newcomer = json.loads(json.dumps(extra["data"][0]))
        newcomer["id"] = "newcomer-1"
        extra["data"].append(newcomer)
        seen = []

        def fetch(url, timeout):
            seen.append(url)
            return extra

        catalog = models.load_catalog("https://loopling.ai/v1/", fetch=fetch, offline=False)
        self.assertEqual(seen, ["https://loopling.ai/v1/models"])
        self.assertEqual(catalog.source, "live")
        self.assertIn("newcomer-1", catalog.ids())

    def test_the_snapshot_stands_in_when_the_network_is_away(self):
        def unreachable(url, timeout):
            raise OSError("no route")

        self.assertEqual(models.load_catalog("https://loopling.ai/v1", fetch=unreachable, offline=False).source, "snapshot")

    def test_an_answer_that_is_not_a_catalog_falls_back_too(self):
        for junk in ({}, {"data": []}, {"data": [{"id": "../x", "constraints": {}}]}, "<html>", None):
            catalog = models.load_catalog("https://loopling.ai/v1", fetch=lambda url, timeout, junk=junk: junk, offline=False)
            self.assertEqual(catalog.source, "snapshot")

    def test_nothing_the_network_does_stops_the_pack_loading(self):
        import http.client

        def cut_short(url, timeout):
            raise http.client.IncompleteRead(b"{")

        self.assertEqual(models.load_catalog("https://loopling.ai/v1", fetch=cut_short, offline=False).source, "snapshot")

    def test_a_catalog_with_a_field_of_the_wrong_shape_falls_back(self):
        for field, value in (("references", ["a"]), ("references", {"images": "many"}), ("adaptive_needs_first_frame", "1080p")):
            bent = json.loads(json.dumps(SNAPSHOT))
            for card in bent["data"]:
                card["constraints"][field] = value
            catalog = models.load_catalog("https://loopling.ai/v1", fetch=lambda url, timeout, bent=bent: bent, offline=False)
            self.assertEqual(catalog.source, "snapshot", field)
        bent = json.loads(json.dumps(SNAPSHOT))
        for card in bent["data"]:
            card["tasks"] = 7
        self.assertEqual(models.load_catalog("https://loopling.ai/v1", fetch=lambda url, timeout: bent, offline=False).source, "snapshot")

    def test_offline_never_calls_the_network(self):
        def boom(url, timeout):
            raise AssertionError("the network was called")

        self.assertEqual(models.load_catalog("https://loopling.ai/v1", fetch=boom, offline=True).source, "snapshot")

    def test_a_model_marked_unavailable_is_not_offered(self):
        off = json.loads(json.dumps(SNAPSHOT))
        off["data"][0]["available"] = False
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
            json.dump(off, f)
        catalog = models.load_catalog("https://loopling.ai/v1", snapshot=Path(f.name), offline=True)
        self.assertNotIn(off["data"][0]["id"], catalog.ids())

    def test_edit_and_extend_offer_only_the_models_whose_tasks_allow_it(self):
        both = CATALOG.ids(("edit", "extend"))
        self.assertIn("seedance-2.5", both)
        self.assertIn("happywan", both)
        for generate_only in ("kling-4.5", "muse-video-2", "magi-2"):
            self.assertNotIn(generate_only, both)
        self.assertNotIn("happywan", CATALOG.ids("extend"))

    def test_the_dropdowns_cover_every_model(self):
        self.assertEqual(CATALOG.resolutions(), ["480p", "720p", "1080p", "2k", "4k"])
        self.assertEqual(CATALOG.aspect_ratios()[-1], "adaptive")
        self.assertEqual(CATALOG.duration_range(), (2, 60))
        self.assertEqual(CATALOG.draft_ids(), ["seedance-2.5"])

    def test_the_tooltip_names_each_model_and_what_it_does_not_take(self):
        tip = CATALOG.tooltip()
        self.assertIn("kling-4.5: 480p/1080p, 3-45 s, always with sound, prompt required, no references.", tip)
        self.assertIn("muse-video-2: 720p only, 4-30 s, always with sound, prompt required, first frame only, up to 20 reference images, no video or audio references.", tip)
        self.assertIn("pixverse-v7: 480p-2k, 4-60 s, prompt required, first frame only.", tip)
        self.assertIn("kling-4.0: 720p/1080p, 4-30 s, prompt required, no audio references.", tip)
        self.assertIn("https://loopling.ai/developers/docs/models", tip)


class CheckTests(unittest.TestCase):
    def refused(self, model: str, *needles: str, **fields) -> str:
        with self.assertRaises(models.PreflightError) as ctx:
            models.prepare_request(CATALOG.get(model), body(model, **fields))
        message = str(ctx.exception)
        for needle in needles:
            self.assertIn(needle, message)
        return message

    def taken(self, model: str, **fields) -> dict:
        return models.prepare_request(CATALOG.get(model), body(model, **fields))

    # Kling 4.5: no references, 480p or 1080p, sound always, prompt required.
    def test_kling_takes_text_and_frames(self):
        self.taken("kling-4.5", resolution="1080p", duration=45)
        self.taken("kling-4.5", resolution="480p", first_frame_url=IMAGE, last_frame_url=IMAGE)

    def test_kling_takes_no_references(self):
        self.refused("kling-4.5", "takes no references", "first_frame_url", reference_image_urls=[IMAGE])

    def test_kling_renders_480p_or_1080p(self):
        self.refused("kling-4.5", "480p or 1080p", "not 720p", resolution="720p")

    def test_kling_always_has_sound(self):
        self.refused("kling-4.5", "sound in every clip", "generate_audio back on", generate_audio=False)
        self.assertNotIn("generate_audio", self.taken("kling-4.5"))

    def test_kling_needs_a_prompt_even_with_a_frame(self):
        self.refused("kling-4.5", "needs a prompt", prompt="", first_frame_url=IMAGE)

    def test_kling_has_no_adaptive_ratio(self):
        self.refused("kling-4.5", "no adaptive ratio", aspect_ratio="adaptive")

    # Muse Video 2: 720p, images only (up to 20), a first frame alone, sound always.
    def test_muse_takes_text_a_first_frame_or_twenty_images(self):
        self.taken("muse-video-2")
        self.taken("muse-video-2", first_frame_url=IMAGE, aspect_ratio=None)
        self.taken("muse-video-2", reference_image_urls=[IMAGE] * 20)

    def test_muse_renders_720p_only(self):
        self.refused("muse-video-2", "renders 720p", "not 1080p", resolution="1080p")

    def test_muse_takes_images_only(self):
        self.refused("muse-video-2", "no video references, only images", "clear reference_video_urls", reference_video_urls=["https://example.com/a.mp4"])
        self.refused("muse-video-2", "no audio references", reference_audio_urls=["https://example.com/a.mp3"])

    def test_muse_takes_up_to_twenty_images(self):
        self.refused("muse-video-2", "up to 20 image references, not 21", reference_image_urls=[IMAGE] * 21)

    def test_muse_takes_a_first_frame_alone(self):
        self.refused("muse-video-2", "first frame alone", "clear last_frame_url", first_frame_url=IMAGE, last_frame_url=IMAGE)

    def test_muse_takes_a_frame_or_images_not_both(self):
        self.refused("muse-video-2", "frames or references, not both", first_frame_url=IMAGE, reference_image_urls=[IMAGE])

    def test_muse_always_has_sound(self):
        self.refused("muse-video-2", "sound in every clip", generate_audio=False)
        self.assertNotIn("generate_audio", self.taken("muse-video-2"))

    def test_muse_runs_4_to_30_seconds(self):
        self.refused("muse-video-2", "4 to 30 seconds, not 31", duration=31)
        self.refused("muse-video-2", "4 to 30 seconds, not 3", duration=3)

    def test_muse_prompt_is_capped(self):
        cap = CATALOG.get("muse-video-2")["constraints"]["max_prompt_chars"]  # the catalog's own, so a raised limit is followed
        self.refused("muse-video-2", f"up to {cap:,} characters", f"{cap + 1:,}", prompt="a" * (cap + 1))

    # Seedance 2.6 and 2.6 Flash: 720p and 1080p, no draft, adaptive only with a first frame.
    def test_seedance_26_renders_720p_and_1080p(self):
        for name in ("seedance-2.6", "seedance-2.6-flash"):
            self.refused(name, "renders 720p or 1080p, not 480p", resolution="480p")
            self.refused(name, "renders 720p or 1080p, not 4k", resolution="4k")
            self.taken(name, resolution="1080p", duration=30)

    def test_seedance_26_has_no_draft(self):
        self.refused("seedance-2.6", "has no draft mode", draft=True)

    def test_seedance_26_adaptive_needs_a_first_frame(self):
        self.refused("seedance-2.6", "adaptive only with a first_frame_url", aspect_ratio="adaptive", resolution="720p")

    def test_seedance_26_flash_takes_fewer_references(self):
        self.refused("seedance-2.6-flash", "up to 10 image references, not 11", reference_image_urls=["https://x/i.png"] * 11)
        self.taken("seedance-2.6", reference_image_urls=["https://x/i.png"] * 11)

    # PixVerse V7: to 60 s and 2K, a first frame alone, up to 40 references, a prompt always, sound on or off.
    def test_pixverse_takes_text_a_first_frame_or_forty_references(self):
        self.taken("pixverse-v7", resolution="2k", duration=60, aspect_ratio="3:2")
        self.taken("pixverse-v7", first_frame_url=IMAGE)
        self.taken("pixverse-v7", reference_image_urls=[IMAGE] * 30, reference_video_urls=["https://x/v.mp4"] * 5, reference_audio_urls=["https://x/a.mp3"] * 5)
        self.assertIs(self.taken("pixverse-v7", generate_audio=False)["generate_audio"], False)

    def test_pixverse_takes_no_last_frame_no_4k_and_no_empty_prompt(self):
        self.refused("pixverse-v7", "first frame alone", "clear last_frame_url", first_frame_url=IMAGE, last_frame_url=IMAGE)
        self.refused("pixverse-v7", "480p, 720p, 1080p or 2k, not 4k", resolution="4k")
        self.refused("pixverse-v7", "4 to 60 seconds, not 61", duration=61)
        self.refused("pixverse-v7", "needs a prompt", prompt="", first_frame_url=IMAGE)
        self.refused("pixverse-v7", "frames or references, not both", first_frame_url=IMAGE, reference_image_urls=[IMAGE])

    # Kling 4.0: 720p or 1080p, to 30 s, a first and a last frame or 15 references with no sound among them, a prompt always.
    def test_kling_40_takes_frames_or_references(self):
        self.taken("kling-4.0", resolution="1080p", duration=30, first_frame_url=IMAGE, last_frame_url=IMAGE)
        self.taken("kling-4.0", reference_image_urls=[IMAGE] * 10, reference_video_urls=["https://x/v.mp4"] * 5)
        self.assertIs(self.taken("kling-4.0", generate_audio=False)["generate_audio"], False)

    def test_kling_40_refuses_what_it_does_not_take(self):
        self.refused("kling-4.0", "no audio references, only images and videos", "clear reference_audio_urls", reference_audio_urls=["https://x/a.mp3"])
        self.refused("kling-4.0", "720p or 1080p, not 480p", resolution="480p")
        self.refused("kling-4.0", "pick one of them", aspect_ratio="4:3")
        self.refused("kling-4.0", "needs a prompt", prompt="", first_frame_url=IMAGE)

    # MAGI-2.5, MAGI-2, HappyWan and Seedance.
    def test_magi_takes_no_frames_and_no_empty_prompt(self):
        for name in ("magi-2.5", "magi-2"):
            self.refused(name, "no first or last frame", "reference_image_urls", first_frame_url=IMAGE)
            self.refused(name, "needs a prompt", prompt="", reference_image_urls=[IMAGE])
            self.taken(name, reference_image_urls=[IMAGE], reference_audio_urls=["https://example.com/a.mp3"])

    def test_magi_25_takes_more_references_than_magi_2(self):
        self.taken("magi-2.5", reference_image_urls=[IMAGE] * 50)
        self.refused("magi-2.5", "up to 50 image references, not 51", reference_image_urls=[IMAGE] * 51)
        self.refused("magi-2", "up to 10 image references, not 50", reference_image_urls=[IMAGE] * 50)

    def test_happywan_keeps_its_sound_switch(self):
        self.assertIs(self.taken("happywan", generate_audio=False)["generate_audio"], False)
        self.refused("happywan", "needs a prompt", prompt="", first_frame_url=IMAGE)

    def test_seedance_takes_a_frame_without_a_prompt(self):
        self.taken("seedance-2.5", prompt="", first_frame_url=IMAGE)
        self.refused("seedance-2.5", "Write a prompt", prompt="")
        self.refused("seedance-2.5", "Write a prompt", prompt="", reference_audio_urls=["https://example.com/a.mp3"])

    def test_seedance_adaptive_at_1080p_needs_a_first_frame(self):
        self.refused("seedance-2.5", "adaptive only with a first_frame_url", resolution="1080p", aspect_ratio="adaptive")
        self.taken("seedance-2.5", resolution="1080p", aspect_ratio="adaptive", first_frame_url=IMAGE)
        self.taken("seedance-2.5", resolution="720p", aspect_ratio="adaptive")

    def test_a_draft_is_seedance_25_alone(self):
        self.taken("seedance-2.5", draft=True, resolution=None)
        self.refused("seedance-2.5-flash", "no draft mode", draft=True, resolution=None)

    def test_a_last_frame_needs_a_first(self):
        self.refused("seedance-2.0", "needs a first_frame_url", last_frame_url=IMAGE)

    def test_a_model_the_catalog_does_not_list_is_left_to_the_api(self):
        sent = {"model": "not-listed", "resolution": "8k", "generate_audio": False}
        self.assertEqual(models.prepare_request(None, sent), sent)


class TaskTests(unittest.TestCase):
    def test_happywan_edits_but_does_not_extend(self):
        models.check_task(CATALOG.get("happywan"), "edit", "720p", 5, "make it night", CATALOG)
        with self.assertRaises(models.PreflightError) as ctx:
            models.check_task(CATALOG.get("happywan"), "extend", "720p", 5, "then it rains", CATALOG)
        self.assertIn("happywan edits but does not extend", str(ctx.exception))
        self.assertIn("seedance-2.5", str(ctx.exception))

    def test_a_model_that_only_makes_new_clips_says_so(self):
        with self.assertRaises(models.PreflightError) as ctx:
            models.check_task(CATALOG.get("kling-4.5"), "edit", "1080p", 5, "make it night", CATALOG)
        self.assertIn("kling-4.5 makes new clips only", str(ctx.exception))

    def test_an_extend_stays_inside_the_model_s_seconds_and_sizes(self):
        models.check_task(CATALOG.get("seedance-2.5"), "extend", "4k", 30, "then it rains", CATALOG)
        with self.assertRaises(models.PreflightError):
            models.check_task(CATALOG.get("seedance-2.0"), "extend", "720p", 16, "then it rains", CATALOG)
        with self.assertRaises(models.PreflightError):
            models.check_task(CATALOG.get("seedance-2.0-fast"), "extend", "1080p", 5, "then it rains", CATALOG)

    def test_a_task_needs_its_prompt(self):
        with self.assertRaises(models.PreflightError) as ctx:
            models.check_task(CATALOG.get("seedance-2.5"), "extend", "720p", 5, "  ", CATALOG)
        self.assertIn("Write a prompt", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
