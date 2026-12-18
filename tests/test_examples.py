"""The example workflows open cheap, and the README says what each first run costs. Standard library only, no network.

  python3 -m unittest discover -s tests

A first run is what one press of Run sends: every loopling node that is not muted or bypassed. Each one's billed
seconds follow the API's public rule (https://loopling.ai/developers/docs/create-video-generation):

  a new clip    its seconds, at the price per second (a draft: at 480p)
  an extension  its new seconds plus the larger of the 2-second tail it reads and two thirds of them, rounded up,
                at the with-reference rate
  an edit       the source's seconds plus the result's, at the with-reference rate

The README carries one `cost` block per clip, which scripts/update_prices.py fills from the catalog. These tests hold
the blocks to the workflow files, so a workflow cannot change without its figure, and hold every first run under a
dollar at the prices frozen in tests/catalog.fixture.json.
"""

from __future__ import annotations

import importlib.util
import json
import math
import re
import sys
import unittest
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]


def _module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


prices = _module("update_prices", PACK / "scripts" / "update_prices.py")
CATALOG = prices.models_by_id(json.loads((PACK / "tests" / "catalog.fixture.json").read_text(encoding="utf-8")))
README = (PACK / "README.md").read_text(encoding="utf-8")
VIDEO = ["model", "prompt", "resolution", "aspect_ratio", "duration", "generate_audio", "seed", "draft",
         "first_frame_url", "last_frame_url", "reference_image_urls", "reference_video_urls", "reference_audio_urls"]
# The clip the edit example changes, measured: 4.000 s, which bills as 4 s read and 4 s made.
EDIT_SOURCE = "https://raw.githubusercontent.com/loopling-ai/muse-video-2-api/main/assets/muse-video-2-balloon-sea-cliff.mp4"
EDIT_BILLED_SECONDS = "8"
FIRST_RUN_CEILING_USD = 1.00
MUTED, BYPASSED = 2, 4


def first_run(path: Path) -> list[str]:
    """The `cost` block of every clip one press of Run makes, in the order the nodes are stored."""
    flow = json.loads(path.read_text(encoding="utf-8"))
    blocks = []
    for node in flow["nodes"]:
        if node.get("mode", 0) in (MUTED, BYPASSED):
            continue
        values = node.get("widgets_values") or []
        if node["type"] == "LooplingVideo":
            w = dict(zip(VIDEO, values))
            if w["reference_video_urls"].strip():
                raise AssertionError(f"{path.name}: a reference video's seconds are not counted here")
            resolution = "480p" if w["draft"] else w["resolution"]
            blocks.append(f"cost model={w['model']} resolution={resolution} seconds={w['duration']}")
        elif node["type"] == "LooplingEditOrExtend":
            model, task, video_url, _prompt, resolution, duration = values
            if task == "extend":
                seconds = str(duration + max(2, math.ceil(2 * duration / 3)))
            else:
                if video_url != EDIT_SOURCE:
                    raise AssertionError(f"{path.name}: measure the new source clip and set EDIT_BILLED_SECONDS")
                seconds = EDIT_BILLED_SECONDS
            blocks.append(f"cost model={model} resolution={resolution} seconds={seconds} rate=with_video")
        elif node["type"] == "LooplingPromoteDraft":
            raise AssertionError(f"{path.name}: a promotion on the first run is a second, larger clip; ship it muted")
    return blocks


def dollars(block: str) -> float:
    return float(prices.render_block(block, CATALOG, "2026-12-18").lstrip("$"))


def same_price(block: str) -> str:
    """HappyWan's with-reference rate is its plain rate, and the README says it the plain way."""
    kind, params = prices.parse_params(block)
    model = CATALOG[params["model"]]["pricing"]
    if params.get("rate") and model["usd_payg_per_second"] == model.get("usd_payg_per_second_with_video"):
        return block.replace(" rate=with_video", "")
    return block


WORKFLOWS = sorted((PACK / "example_workflows").glob("*.json"))


class FirstRunTests(unittest.TestCase):
    def test_there_are_workflows(self):
        self.assertGreaterEqual(len(WORKFLOWS), 8)

    def test_every_first_run_makes_a_clip_and_stays_under_the_ceiling(self):
        for path in WORKFLOWS:
            with self.subTest(path.name):
                blocks = first_run(path)
                self.assertTrue(blocks, "the first run makes nothing")
                total = sum(dollars(b) for b in blocks)
                self.assertLessEqual(total, FIRST_RUN_CEILING_USD, f"a first run of ${total:.2f}")

    def test_the_readme_prices_every_first_run_from_the_catalog(self):
        for path in WORKFLOWS:
            row = next((line for line in README.splitlines() if f"(example_workflows/{path.name})" in line and line.startswith("|")), "")
            with self.subTest(path.name):
                self.assertTrue(row, "no row in the README's table")
                in_row = re.findall(r"<!-- prices:start (cost [^>]*?) -->", row)
                self.assertEqual(in_row, [same_price(b) for b in first_run(path)])

    def test_a_workflow_says_each_value_the_same_way_twice(self):
        """A workflow file carries a node's values by place and by name; the two must agree."""
        for path in WORKFLOWS:
            for node in json.loads(path.read_text(encoding="utf-8"))["nodes"]:
                named = node.get("widgets_values_named")
                if named is not None:
                    with self.subTest(f"{path.name} #{node['id']}"):
                        self.assertEqual(list(named.values()), node["widgets_values"])

    def test_a_first_run_names_real_inputs(self):
        for path in WORKFLOWS:
            with self.subTest(path.name):
                self.assertNotIn("example.com", path.read_text(encoding="utf-8"))


class VersionTests(unittest.TestCase):
    def test_the_nodes_name_the_version_they_ship_as(self):
        version = re.search(r'^version = "([^"]+)"', (PACK / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)
        self.assertIn(f'"loopling-comfyui/{version}"', (PACK / "loopling_client.py").read_text(encoding="utf-8"))


# What the Comfy Registry's automated check matched in 0.2.1, and its neighbours in the same two rules. One match at any
# severity leaves a version «flagged», and ComfyUI Manager installs a flagged version only on a ComfyUI that listens on
# this machine alone. So the shipped files read no environment and open the network in one place: loopling_client.py,
# through an opener that follows no redirect.
REGISTRY_SCAN_MATCHES = (
    "os.environ", "os.getenv(", "urllib.request.urlopen(", "requests.get(", "requests.post(", "aiohttp.ClientSession",
    ".connect(", ".bind(", "importlib.import_module(", "__import__(", "tempfile.gettempdir(", "subprocess", "eval(", "exec(",
)


class RegistryScanTests(unittest.TestCase):
    def shipped(self) -> list[Path]:
        """The Python files in the archive the Registry serves: everything .comfyignore does not leave out."""
        left_out = [line.strip().rstrip("/") for line in (PACK / ".comfyignore").read_text(encoding="utf-8").splitlines()
                    if line.strip() and not line.startswith("#")]
        files = [p for p in PACK.rglob("*.py") if "__pycache__" not in p.parts and p.relative_to(PACK).parts[0] not in left_out]
        self.assertIn(PACK / "loopling_client.py", files)
        self.assertNotIn(PACK / "tests" / "test_examples.py", files)
        return files

    def test_the_shipped_files_hold_nothing_the_registry_check_matched(self):
        for path in self.shipped():
            text = path.read_text(encoding="utf-8")
            for needle in REGISTRY_SCAN_MATCHES:
                with self.subTest(f"{path.name}: {needle}"):
                    self.assertNotIn(needle, text)

    def test_only_the_client_opens_the_network(self):
        for path in self.shipped():
            if path.name != "loopling_client.py":
                with self.subTest(path.name):
                    self.assertNotIn("urllib.request", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
