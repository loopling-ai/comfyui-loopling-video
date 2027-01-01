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
import threading
import types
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

    def test_a_key_pasted_with_a_curly_quote_or_a_hidden_space_is_told_before_anything_is_sent(self):
        for pasted in ("\u201clpl_user\u201d", "lpl_\u200buser"):
            self.user.write_text(pasted, encoding="utf-8")
            with self.assertRaises(client_mod.LooplingError) as ctx:
                client_mod.resolve_api_key("")
            self.assertEqual(ctx.exception.code, "invalid_api_key")
            self.assertIn(str(self.user), str(ctx.exception))
            self.assertNotIn("lpl_", str(ctx.exception))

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
        self.always: dict[str, dict] = {}  # method -> its one answer, for nodes that run side by side

    def open(self, req, timeout=None):
        self.sent.append((req.get_method(), req.full_url, req.get_header("Idempotency-key"), timeout))
        answer = self.always.get(req.get_method()) or self.answers.pop(0)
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
        bad = [refusal(502), refusal(503, "rate_limiter_unavailable", {"Retry-After": "25"}), http.client.RemoteDisconnected("closed"), TimeoutError("timed out")]
        c, api = self.client(ORDERED, RUNNING, *bad, RUNNING, DONE)
        self.assertEqual(self.press(c), ("vgen_1", LINK, b"mp4"))
        self.assertEqual(len(api.keys()), 1)
        self.assertIn(25.0, self.slept)

    def test_reads_that_fail_are_further_apart_and_their_time_counts(self):
        c, api = self.client(ORDERED, *[TimeoutError("timed out") for _ in range(40)])
        clock = [0.0]

        def slow_open(req, timeout=None, real=api.open):
            clock[0] += 60.0 if req.get_method() == "GET" else 0.0
            return real(req, timeout)

        api.open = slow_open
        with mock.patch.object(client_mod.time, "monotonic", lambda: clock[0]):
            err = self.refused(c, timeout_seconds=300)
        self.assertEqual(err.code, "poll_timeout")
        # (a read's own 60 s count as time waited, or there would be a dozen of these)
        self.assertEqual(self.slept, [5.0, 10.0, 15.0, 20.0, 25.0])

    def test_a_download_cut_short_is_told_in_words_and_goes_on_with_its_clip(self):
        class Cut(io.BytesIO):
            def read(self, *a):
                raise http.client.IncompleteRead(b"half")

        for answer in (Cut(), io.BytesIO(b""), ConnectionResetError("reset")):
            c, api = self.client(ORDERED, DONE, ORDERED, DONE)
            opener = mock.Mock(open=mock.Mock(side_effect=[answer]))
            real, c.download = c.download, client_mod.LooplingClient("lpl_x").download
            with mock.patch.object(client_mod.urllib.request, "build_opener", return_value=opener):
                err = self.refused(c)
            self.assertEqual(err.code, "download_failed")
            self.assertIn("run the same inputs again", str(err))
            c.download = real
            self.press(c)
            self.assertEqual(len(set(api.keys())), 1)

    def test_an_answer_that_is_no_generation_is_no_answer(self):
        for nothing in (b"", b"[]", b'"ok"'):
            c, api = self.client(ORDERED, DONE)
            real, first = api.open, [nothing]

            def open_(req, timeout=None):
                if first:
                    api.sent.append((req.get_method(), req.full_url, req.get_header("Idempotency-key"), timeout))
                    return io.BytesIO(first.pop())
                return real(req, timeout)

            api.open = open_
            self.press(c)
            self.assertEqual(len(api.keys()), 2)
            self.assertEqual(len(set(api.keys())), 1)

    def test_a_clip_with_no_link_yet_keeps_its_order_and_one_that_is_gone_ends_it(self):
        for gone, orders in ({}, 1), ({"result_expired": True}, 2):
            c, api = self.client(ORDERED, {"id": "vgen_1", "status": "succeeded", **gone}, ORDERED, DONE)
            self.refused(c)
            self.press(c)
            self.assertEqual(len(set(api.keys())), orders, gone)

    def test_another_key_or_another_address_is_another_order(self):
        c, api = self.client(ORDERED, *[refusal(502) for _ in range(40)])
        self.refused(c, timeout_seconds=60)
        for other in (client_mod.LooplingClient("lpl_y"), client_mod.LooplingClient("lpl_x", "https://example.test/v1")):
            other._api, other.sleep, other.download = FakeApi(ORDERED, DONE), self.slept.append, lambda url: b"mp4"
            self.press(other)
            self.assertNotEqual(other._api.keys()[0], api.keys()[0])

    def test_a_pause_of_the_content_check_is_told_at_once_and_orders_nothing(self):
        c, api = self.client(refusal(429, "content_check_limit", {"Retry-After": "2400"}), ORDERED, DONE)
        self.refused(c)
        self.assertEqual(self.slept, [])
        self.press(c)
        self.assertEqual(len(set(api.keys())), 2)

    def test_a_cancel_is_met_between_two_tries_and_between_two_reads(self):
        class Cancelled(Exception):
            pass

        def cancelled(gen):
            raise Cancelled()

        for answers, sent in (([refusal(502), ORDERED, DONE], 1), ([ORDERED, refusal(502), ORDERED, DONE], 2)):
            c, api = self.client(*answers)
            with self.assertRaises(Cancelled):
                self.press(c, on_progress=cancelled)
            self.assertEqual(len(api.sent), sent)
            self.press(c)
            self.assertEqual(len(set(api.keys())), 1)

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
            [ORDERED, {"id": "vgen_1", "status": "failed", "error": {"code": "content_rejected", "message": "Refused."}}],
        ):
            c, api = self.client(*answers, ORDERED, DONE)
            self.refused(c)
            self.press(c)
            self.assertEqual(len(set(api.keys())), 2, answers)

    def test_a_refusal_ends_no_order_that_an_earlier_press_sent(self):
        unfinished = {
            "no answer": [refusal(502) for _ in range(4)],
            "still rendering": [ORDERED, *[RUNNING for _ in range(40)]],
        }
        for name, first in unfinished.items():
            for no in (refusal(401, "invalid_api_key"), refusal(402, "insufficient_ink"), refusal(503, "provider_unavailable")):
                client_mod._UNFINISHED.clear()
                c, api = self.client(*first, no, ORDERED, DONE)
                self.refused(c, timeout_seconds=60)
                while api.answers[0] is not no:  # (reads the first press had no time for)
                    api.answers.pop(0)
                self.assertIn("if it was taken, its clip is rendering", str(self.refused(c)))
                self.assertEqual(self.press(c)[0], "vgen_1")
                self.assertEqual(len(set(api.keys())), 1, (name, no.code))

    def test_two_nodes_with_the_same_inputs_are_two_orders(self):
        c, api = self.client()

        api.always = {"POST": ORDERED, "GET": DONE}

        async def both():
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
        client_mod._UNFINISHED.clear()
        c, _ = self.client(*[refusal(429, "rate_limit_exceeded") for _ in range(4)])
        self.assertNotIn("rendering", str(self.refused(c)))
        c, _ = self.client(ORDERED, *[refusal(503, "rate_limiter_unavailable") for _ in range(40)])
        self.assertNotIn("nothing was charged", str(self.refused(c, timeout_seconds=60)))

    def test_a_revoked_key_says_that_the_clip_renders_on(self):
        c, _ = self.client(ORDERED, refusal(401, "invalid_api_key"))
        self.assertIn("vgen_1 renders on", str(self.refused(c)))


class PressTests(unittest.TestCase):
    """Whose an order is once ComfyUI has ended its press: stand-ins for ComfyUI's queue, history and running node."""

    def setUp(self):
        client_mod._UNFINISHED.clear()
        self.running, self.history, self.now = [], {}, ""
        queue = types.SimpleNamespace(
            get_current_queue=lambda: ([(0, press) for press in self.running], []),
            get_history=lambda prompt_id: {k: v for k, v in self.history.items() if k == prompt_id},
        )
        utils, server = types.ModuleType("comfy_execution.utils"), types.ModuleType("server")
        utils.get_executing_context = lambda: types.SimpleNamespace(prompt_id=self.now)
        server.PromptServer = types.SimpleNamespace(instance=types.SimpleNamespace(prompt_queue=queue))
        patch = mock.patch.dict(sys.modules, {"comfy_execution": types.ModuleType("comfy_execution"), "comfy_execution.utils": utils, "server": server})
        patch.start()
        self.addCleanup(patch.stop)

    def client(self) -> tuple:
        c = client_mod.LooplingClient("lpl_x")
        c._api, c.sleep, c.download = FakeApi(), lambda seconds: None, lambda url: b"mp4"
        c._api.always = {"POST": ORDERED, "GET": DONE}
        return c, c._api

    def start(self, press: str):
        self.now = press
        self.running.append(press)

    def end(self, press: str, well: bool):
        self.running.remove(press)
        self.history[press] = {"status": {"status_str": "success" if well else "error", "completed": well, "messages": []}}

    def key_of(self, press: str, well: bool) -> str:
        c, api = self.client()
        self.start(press)
        asyncio.run(c.make(dict(BODY)))
        self.end(press, well)
        return api.keys()[0]

    def test_a_finished_clip_that_comfyui_dropped_is_not_ordered_again(self):
        cut = self.key_of("press 1", well=False)  # Cancel after the download, another node or another prompt of a list refused
        self.assertEqual(self.key_of("press 2", well=True), cut)
        self.assertNotEqual(self.key_of("press 3", well=True), cut)

    def test_a_press_that_ended_while_its_clip_renders_leaves_it_to_the_next(self):
        gate, (c, api), (c2, api2) = threading.Event(), self.client(), self.client()
        real = c.wait
        c.wait = lambda *a: gate.wait(20) and real(*a)

        async def both():  # ComfyUI from 0.48: one loop for all presses, and nobody cancels the node that still waits
            self.start("press 1")
            left_behind = asyncio.create_task(c.make(dict(BODY)))
            while not api.keys():
                await asyncio.sleep(0.01)
            self.end("press 1", well=False)
            self.start("press 2")
            await c2.make(dict(BODY))
            self.end("press 2", well=True)
            gate.set()
            await left_behind

        asyncio.run(both())
        self.assertEqual(api2.keys(), api.keys())
        self.assertNotEqual(self.key_of("press 3", well=True), api.keys()[0])

    def test_two_nodes_of_one_press_are_two_orders_and_stay_two(self):
        def both(press, well):
            (c, api), (c2, api2) = self.client(), self.client()

            async def side_by_side():
                await asyncio.gather(c.make(dict(BODY)), c2.make(dict(BODY)))

            self.start(press)
            asyncio.run(side_by_side())
            self.end(press, well)
            return {*api.keys(), *api2.keys()}

        cut = both("press 1", well=False)
        self.assertEqual(len(cut), 2)
        self.assertEqual(both("press 2", well=True), cut)
        self.assertFalse(both("press 3", well=True) & cut)

    def test_two_presses_at_work_at_once_are_two_orders(self):
        gate, (c, api), (c2, api2) = threading.Event(), self.client(), self.client()
        real = c.wait
        c.wait = lambda *a: gate.wait(20) and real(*a)

        async def both():
            self.start("press 1")
            first = asyncio.create_task(c.make(dict(BODY)))
            while not api.keys():
                await asyncio.sleep(0.01)
            self.start("press 2")
            await c2.make(dict(BODY))
            gate.set()
            await first

        asyncio.run(both())
        self.assertNotEqual(api2.keys(), api.keys())

    def test_two_nodes_of_one_press_are_two_orders_where_comfyui_runs_with_no_server(self):
        (c, api), (c2, api2) = self.client(), self.client()
        self.start("press 1")

        async def side_by_side():
            await asyncio.gather(c.make(dict(BODY)), c2.make(dict(BODY)))

        with mock.patch.dict(sys.modules, {"server": None}):
            asyncio.run(side_by_side())
        self.assertNotEqual(api2.keys(), api.keys())

    def test_a_refusal_after_a_try_with_no_answer_ends_nothing(self):
        c, api = self.client()
        c._api.always, c._api.answers = {}, [http.client.RemoteDisconnected("closed"), refusal(503, "provider_unavailable")]
        self.start("press 1")
        with self.assertRaises(client_mod.LooplingError) as ctx:
            asyncio.run(c.make(dict(BODY)))
        self.end("press 1", well=False)
        self.assertIn("if it was taken, its clip is rendering", str(ctx.exception))
        self.assertEqual(self.key_of("press 2", well=True), api.keys()[0])


if __name__ == "__main__":
    unittest.main()
