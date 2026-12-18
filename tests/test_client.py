"""Tests of the request bodies and the plain error sentences, standard library only. Nothing here calls the network.

  python3 -m unittest discover -s tests
"""

from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("loopling_client", PACK / "loopling_client.py")
client_mod = importlib.util.module_from_spec(spec)
sys.modules["loopling_client"] = client_mod
spec.loader.exec_module(client_mod)

class BodyTests(unittest.TestCase):
    def test_generation_body_sends_only_what_is_set(self):
        body = client_mod.build_generation_body("seedance-2.5", " a kite ", "720p", "16:9", 5)
        self.assertEqual(body, {"model": "seedance-2.5", "duration": 5, "prompt": "a kite", "resolution": "720p", "aspect_ratio": "16:9", "generate_audio": True})

    def test_the_sound_switch_is_sent_as_set(self):
        # Where a model has sound in every clip, loopling_models.prepare_request refuses `false` and drops `true`.
        body = client_mod.build_generation_body("happywan", "x", "1080p", "16:9", 5, generate_audio=False)
        self.assertIs(body["generate_audio"], False)

    def test_draft_sends_no_resolution(self):
        body = client_mod.build_generation_body("seedance-2.5", "x", "1080p", "16:9", 5, draft=True)
        self.assertTrue(body["draft"])
        self.assertNotIn("resolution", body)

    def test_reference_lists_split_on_lines_and_commas(self):
        body = client_mod.build_generation_body("seedance-2.0", "x", "720p", "9:16", 5, reference_image_urls="https://a/1.png\n\nhttps://a/2.png, https://a/3.png")
        self.assertEqual(body["reference_image_urls"], ["https://a/1.png", "https://a/2.png", "https://a/3.png"])

    def test_seed_minus_one_sends_none(self):
        self.assertNotIn("seed", client_mod.build_generation_body("seedance-2.0", "x", "720p", "16:9", 5, seed=-1))
        self.assertEqual(client_mod.build_generation_body("seedance-2.0", "x", "720p", "16:9", 5, seed=7)["seed"], 7)

    def test_edit_keeps_the_source_length(self):
        self.assertNotIn("duration", client_mod.build_task_body("seedance-2.5", "edit", "https://a/v.mp4", "make it night", "720p", 5))
        self.assertEqual(client_mod.build_task_body("seedance-2.5", "extend", "https://a/v.mp4", "then it rains", "720p", 6)["duration"], 6)

    def test_plain_error_sentences(self):
        e401 = client_mod.plain_error(401, {"error": {"code": "invalid_api_key", "message": "The API key is invalid, revoked or expired."}})
        self.assertIn("refused the API key", str(e401))
        e402 = client_mod.plain_error(402, {"error": {"code": "insufficient_ink", "message": "This request needs $0.98 but only $0.00 is available."}})
        self.assertTrue(str(e402).startswith("Not enough balance for this clip."))
        e422 = client_mod.plain_error(422, {"error": {"code": "content_rejected", "message": "Refused.", "param": "prompt"}})
        self.assertIn("(it flagged: prompt)", str(e422))
        e400 = client_mod.plain_error(400, {"error": {"code": "invalid_duration", "message": "duration must be…", "param": "duration"}})
        self.assertIn('"duration"', str(e400))

    def test_missing_key_names_the_env(self):
        old = os.environ.pop("LOOPLING_API_KEY", None)
        try:
            if not client_mod.KEY_FILE.is_file():
                with self.assertRaises(client_mod.LooplingError) as ctx:
                    client_mod.resolve_api_key("")
                self.assertIn("LOOPLING_API_KEY", str(ctx.exception))
        finally:
            if old is not None:
                os.environ["LOOPLING_API_KEY"] = old



class SafetyTests(unittest.TestCase):
    def test_downloads_go_only_to_signed_storage_or_the_api_origin(self):
        c = client_mod.LooplingClient("lpl_x")
        self.assertTrue(c.download_allowed("https://abc123.r2.cloudflarestorage.com/bucket/clip.mp4?X-Amz-Signature=1"))
        self.assertTrue(c.download_allowed("https://loopling.ai/files/clip.mp4"))
        for bad in (
            "http://abc123.r2.cloudflarestorage.com/clip.mp4",
            "https://r2.cloudflarestorage.com.evil.example/clip.mp4",
            "https://evil.example/clip.mp4",
            "http://127.0.0.1:8188/view",
            "file:///etc/passwd",
            "http://loopling.ai/files/clip.mp4",
        ):
            self.assertFalse(c.download_allowed(bad), bad)

    def test_a_refused_link_is_never_fetched(self):
        c = client_mod.LooplingClient("lpl_x")
        with self.assertRaises(client_mod.LooplingError) as ctx:
            c.download("http://169.254.169.254/latest/meta-data")
        self.assertEqual(ctx.exception.code, "download_refused")

    def test_generation_ids_are_plain_tokens(self):
        c = client_mod.LooplingClient("lpl_x")
        for bad in ("../me", "vgen_1/../../me", "", "vgen 1"):
            with self.assertRaises(client_mod.LooplingError):
                c.get(bad)


if __name__ == "__main__":
    unittest.main()
