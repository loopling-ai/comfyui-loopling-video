"""Tests of the wait as ComfyUI sees it, its percent and its Cancel, on stand-ins for ComfyUI's own modules. No network, no key.

  python3 -m unittest discover -s tests
"""

from __future__ import annotations

import asyncio
import importlib
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

PACK = Path(__file__).resolve().parents[1]
LINK = "https://loopling.ai/files/clip.mp4"


class Interrupted(BaseException):
    """ComfyUI's own exception for a press that was cancelled."""


def module(name: str, **has) -> types.ModuleType:
    made = types.ModuleType(name)
    vars(made).update(has)
    return made


class WaitInComfyTests(unittest.TestCase):
    def setUp(self):
        self.bar, self.cancelled, self.now = [], False, "press 1"
        io, queue = mock.MagicMock(ComfyNode=object), types.SimpleNamespace()
        bar = types.SimpleNamespace(update_absolute=lambda value, total: self.bar.append(value))
        manager = module("comfy.model_management", processing_interrupted=lambda: self.cancelled, InterruptProcessingException=Interrupted)
        utils = module("comfy.utils", ProgressBar=lambda total: bar)
        stand_ins = {
            "typing_extensions": module("typing_extensions", override=lambda f: f),
            "comfy_api": module("comfy_api"),
            "comfy_api.latest": module("comfy_api.latest", IO=io, ComfyExtension=object, InputImpl=types.SimpleNamespace(VideoFromFile=lambda data: data.read())),
            "comfy": module("comfy", utils=utils, model_management=manager), "comfy.utils": utils, "comfy.model_management": manager,
            "comfy_execution": module("comfy_execution"),
            "comfy_execution.utils": module("comfy_execution.utils", get_executing_context=lambda: types.SimpleNamespace(prompt_id=self.now)),
            "server": module("server", PromptServer=types.SimpleNamespace(instance=types.SimpleNamespace(prompt_queue=queue))),
            "loopling_pack": module("loopling_pack", __path__=[str(PACK)]),
        }
        patch = mock.patch.dict(sys.modules, stand_ins)
        patch.start()
        self.addCleanup(patch.stop)
        self.queue = queue
        self.client = importlib.import_module("loopling_pack.loopling_client")
        self.client.fetch_public_json = mock.Mock(side_effect=OSError("no network here"))  # (the bundled list of models)
        self.nodes = importlib.import_module("loopling_pack.nodes")
        self.reads = []

        class Client(self.client.LooplingClient):
            def __init__(inner, *a):
                super().__init__("lpl_x")
                inner.sleep = lambda seconds: None

            def _request(inner, method, path, body=None, headers=None, timeout=None):
                if method == "POST":
                    self.keys.append(headers["Idempotency-Key"])
                    return {"id": "vgen_1", "status": "queued"}
                return self.reads.pop(0)()

            def download(inner, url):
                return b"mp4"

        self.keys = []
        self.nodes.LooplingClient, self.nodes.resolve_api_key = Client, lambda: "lpl_x"

    def press(self, *reads):
        self.reads[:] = reads
        return asyncio.run(self.nodes._run({"model": "seedance-2.6", "prompt": "a kite"}))

    def running(self, percent=None):
        return lambda: {"id": "vgen_1", "status": "processing", **({"progress": percent} if percent else {})}

    def done(self):
        return {"id": "vgen_1", "status": "succeeded", "video": {"url": LINK}}

    def test_the_percent_is_shown_where_the_model_tells_it(self):
        self.assertEqual(self.press(self.running(), self.running(40), self.done), (b"mp4", "vgen_1", LINK))
        self.assertEqual(self.bar, [40, 100])

    def cancel(self):
        self.cancelled = True
        return self.running()()

    def test_a_cancel_ends_the_wait_at_its_next_read_with_no_percent_told_and_the_clip_waits_for_the_next_press(self):
        with self.assertRaises(Interrupted):
            self.press(self.running(), self.cancel, *[self.running()] * 5)
        self.assertEqual(len(self.reads), 5)
        self.cancelled, self.now = False, "press 2"
        self.queue.get_current_queue = lambda: ([(0, "press 2")], [])
        self.queue.get_history = lambda prompt_id: {"press 1": {"status": {"completed": False}}}
        self.press(self.done)
        self.assertEqual(self.keys, self.keys[:1] * 2)

    def test_a_cancel_is_met_while_every_read_fails(self):
        def away():
            self.cancelled = True
            raise self.client.LooplingError("Could not reach loopling.", code="network_error", again=5.0)

        with self.assertRaises(Interrupted):
            self.press(away, *[self.running()] * 5)
        self.assertEqual(len(self.reads), 5)

    def test_from_comfyui_0_48_only_this_presss_own_cancel_ends_it(self):
        mine, other = types.SimpleNamespace(prompt_id="press 1", interrupted=False), types.SimpleNamespace(prompt_id="press 0", interrupted=True)

        class Runs:
            runs = [other, mine]

            def interrupt(self):
                pass

        self.queue.interrupt_prompt = Runs().interrupt
        self.assertEqual(self.press(self.running(), self.done)[1], "vgen_1")

        def cancel():
            mine.interrupted = True
            return self.running()()

        with self.assertRaises(Interrupted):
            self.press(cancel, *[self.running()] * 5)
        self.assertEqual(len(self.reads), 5)


if __name__ == "__main__":
    unittest.main()
