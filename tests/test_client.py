"""Tests of the request bodies and the plain error sentences, standard library only. Nothing here calls the network.

  python3 -m unittest discover -s tests
"""

from __future__ import annotations

import asyncio
import http.client
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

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



class KeyTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.user, self.pack = self.folder / "user" / "loopling_api_key.txt", self.folder / "pack" / "api_key.txt"
        self.user.parent.mkdir()
        self.pack.parent.mkdir()
        self.real = client_mod.key_files
        client_mod.key_files = lambda: [self.user, self.pack]

    def tearDown(self):
        client_mod.key_files = self.real

    def test_a_missing_key_names_the_file_to_write(self):
        with self.assertRaises(client_mod.LooplingError) as ctx:
            client_mod.resolve_api_key("")
        self.assertEqual(ctx.exception.code, "missing_api_key")
        self.assertIn(str(self.user), str(ctx.exception))
        self.assertIn("LOOPLING_API_KEY environment variable is not read", str(ctx.exception))

    def test_the_key_is_read_from_the_user_folder_first_then_the_pack(self):
        self.pack.write_text("lpl_pack\n", encoding="utf-8")
        self.assertEqual(client_mod.resolve_api_key(""), "lpl_pack")
        self.user.write_text("\ufeff  lpl_user  \r\n\r\n", encoding="utf-8")  # as Notepad saves it
        self.assertEqual(client_mod.resolve_api_key(""), "lpl_user")
        self.user.write_text("\n", encoding="utf-8")
        self.assertEqual(client_mod.resolve_api_key(""), "lpl_pack")

    def test_the_environment_gives_no_key_and_no_other_host(self):
        os.environ["LOOPLING_API_KEY"], os.environ["LOOPLING_API_BASE"] = "lpl_env", "https://elsewhere.invalid/v1"
        try:
            with self.assertRaises(client_mod.LooplingError):
                client_mod.resolve_api_key("")
            self.assertEqual(client_mod.resolve_base_url(), "https://loopling.ai/v1")
        finally:
            del os.environ["LOOPLING_API_KEY"], os.environ["LOOPLING_API_BASE"]

    def test_outside_comfyui_the_pack_folder_is_the_only_place(self):
        self.assertEqual(self.real(), [client_mod.KEY_FILE])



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



BODY = {"model": "seedance-2.6", "prompt": "a kite", "duration": 5, "resolution": "720p"}
LINK = "https://loopling.ai/files/clip.mp4"


def refusal(status: int, code: str = "", headers: dict | None = None) -> urllib.error.HTTPError:
    raw = json.dumps({"error": {"type": "x", "code": code, "message": "Told by the API."}}).encode() if code else b"<html>Bad gateway</html>"
    return urllib.error.HTTPError("https://loopling.ai/v1", status, "x", headers or {}, io.BytesIO(raw))


class FakeApi:
    """Stands where the opener stands: gives the scripted answers in order, and keeps what was sent."""

    def __init__(self, *answers):
        self.answers, self.sent = list(answers), []

    def open(self, req, timeout=None):
        self.sent.append((req.get_method(), req.full_url, req.get_header("Idempotency-key"), timeout))
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return io.BytesIO(json.dumps(answer).encode())

    def keys(self) -> list[str]:
        return [key for method, _, key, _ in self.sent if method == "POST"]


ORDERED = {"id": "vgen_1", "status": "queued"}
RUNNING = {"id": "vgen_1", "status": "processing", "progress": 40}
DONE = {"id": "vgen_1", "status": "succeeded", "video": {"url": LINK}}


class OrderTests(unittest.TestCase):
    """One press of Run is one clip, whatever becomes of a read, an answer or the wait."""

    def setUp(self):
        client_mod._UNFINISHED.clear()
        self.slept: list[float] = []

    def client(self, *answers) -> tuple:
        c = client_mod.LooplingClient("lpl_x")
        c._api, c.sleep = FakeApi(*answers), self.slept.append
        c.download = lambda url: b"mp4"
        return c, c._api

    def press(self, c, **kw):
        kw.setdefault("poll_seconds", 5.0)
        return asyncio.run(c.make(dict(BODY), **kw))

    def refused(self, c, **kw):
        with self.assertRaises(client_mod.LooplingError) as ctx:
            self.press(c, **kw)
        return ctx.exception

    def test_a_read_that_fails_is_read_again(self):
        bad = [refusal(502), refusal(503, "rate_limiter_unavailable", {"Retry-After": "20"}), http.client.RemoteDisconnected("closed"), TimeoutError("timed out")]
        c, api = self.client(ORDERED, RUNNING, *bad, RUNNING, DONE)
        self.assertEqual(self.press(c), ("vgen_1", LINK, b"mp4"))
        self.assertEqual(len(api.keys()), 1)
        self.assertIn(20.0, self.slept)

    def test_a_submit_with_no_answer_goes_again_under_its_key(self):
        c, api = self.client(http.client.RemoteDisconnected("closed"), refusal(502), refusal(409, "idempotency_conflict"), ORDERED, DONE)
        self.assertEqual(self.press(c)[0], "vgen_1")
        self.assertEqual(len(api.keys()), 4)
        self.assertEqual(len(set(api.keys())), 1)
        self.assertGreaterEqual(min(t for m, _, _, t in api.sent if m == "POST"), 120)

    def test_the_same_inputs_go_on_with_the_clip_already_ordered(self):
        c, api = self.client(ORDERED, *[refusal(502) for _ in range(40)])
        first = self.refused(c, timeout_seconds=60)
        self.assertIn("vgen_1", str(first))
        self.assertIn("run the same inputs again", str(first))
        self.assertNotIn("nothing was charged", str(first))
        c2, api2 = self.client(ORDERED, DONE, ORDERED, DONE)
        self.press(c2)
        self.assertEqual(api2.keys(), api.keys()[-1:])
        self.press(c2)  # the clip is here: the next press is a clip of its own
        self.assertNotEqual(api2.keys()[0], api2.keys()[1])

    def test_a_download_that_fails_orders_nothing_new(self):
        c, api = self.client(ORDERED, DONE, ORDERED, DONE)

        def cut(url):
            raise client_mod.LooplingError("Could not download the clip", code="download_failed")

        c.download = cut
        self.refused(c)
        c.download = lambda url: b"mp4"
        self.press(c)
        self.assertEqual(len(set(api.keys())), 1)

    def test_a_cancelled_run_leaves_its_order_to_the_next_press(self):
        c, api = self.client(ORDERED, DONE)
        real = c.wait

        def cancelled(*a):
            raise asyncio.CancelledError()

        c.wait = cancelled
        with self.assertRaises(asyncio.CancelledError):
            self.press(c)
        c.wait = real
        api.answers[:] = [ORDERED, DONE]
        self.press(c)
        self.assertEqual(len(set(api.keys())), 1)

    def test_the_apis_last_word_ends_the_order(self):
        for answers in (
            [refusal(422, "content_rejected")],
            [refusal(503, "provider_unavailable")],
            [refusal(402, "insufficient_ink")],
            [ORDERED, {"id": "vgen_1", "status": "failed", "error": {"code": "provider_error", "message": "It failed."}}],
        ):
            c, api = self.client(*answers, ORDERED, DONE)
            self.refused(c)
            self.press(c)
            self.assertEqual(len(set(api.keys())), 2, answers)

    def test_two_nodes_with_the_same_inputs_are_two_orders(self):
        c, api = self.client()

        async def both():
            api.answers[:] = [ORDERED, ORDERED, DONE, DONE]
            await asyncio.gather(c.make(dict(BODY)), c.make(dict(BODY)))

        asyncio.run(both())
        self.assertEqual(len(set(api.keys())), 2)

    def test_the_wait_is_as_long_as_it_says(self):
        now = [0.0]
        c, api = self.client(ORDERED, *[RUNNING] * 400)
        c.sleep = lambda seconds: now.__setitem__(0, now[0] + seconds)
        with mock.patch.object(client_mod.time, "monotonic", lambda: now[0]):
            self.refused(c, timeout_seconds=600)
        self.assertAlmostEqual(now[0], 600, delta=10)

    def test_what_a_press_with_no_answer_says(self):
        c, _ = self.client(*[refusal(502) for _ in range(4)])
        self.assertIn("If the clip was ordered, it is rendering", str(self.refused(c)))
        c, _ = self.client(*[refusal(429, "rate_limit_exceeded") for _ in range(4)])
        self.assertNotIn("rendering", str(self.refused(c)))

    def test_a_revoked_key_says_that_the_clip_renders_on(self):
        c, _ = self.client(ORDERED, refusal(401, "invalid_api_key"))
        self.assertIn("vgen_1 renders on", str(self.refused(c)))


if __name__ == "__main__":
    unittest.main()
