"""The models the nodes offer and each one's limits, read from loopling's public catalog. Standard library only.

`GET https://loopling.ai/v1/models` needs no key and lists every model with what it takes. The nodes read it once when
ComfyUI loads them, so a model the API adds shows up in the dropdown with no new release of this pack. When the network
is away, the bundled `models.snapshot.json` is used instead. This file calls no network itself: the caller hands
`load_catalog` the function that reads the catalog (loopling_client.fetch_public_json).

`check_request` and `check_task` say, before anything is sent or paid for, what one model does not take and what to
change. They are the catalog's own limits; whatever they do not cover, the API still answers in one plain sentence.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable, Optional

SNAPSHOT_FILE = Path(__file__).resolve().parent / "models.snapshot.json"
CATALOG_TIMEOUT_SECONDS = 4.0
MODEL_ID = re.compile(r"^[a-z0-9][a-z0-9.\-]{0,63}$")
LIMITS_PAGE = "https://loopling.ai/developers/docs/models"

RES_ORDER = ("480p", "720p", "1080p", "2k", "4k")
RATIO_ORDER = ("16:9", "9:16", "1:1", "4:3", "3:4", "3:2", "2:3", "21:9", "adaptive")
REFERENCE_FIELDS = (("reference_image_urls", "images", "image"), ("reference_video_urls", "videos", "video"), ("reference_audio_urls", "audio", "audio"))

# Two limits the catalog does not carry for every model, kept here until it does (the API refuses both in a plain sentence
# anyway, and charges nothing): the models that need a prompt in every request, and the ones that take a first frame alone
# (a model whose `constraints.last_frame` is false says so itself: pixverse-v7).
PROMPT_ALWAYS = frozenset({"magi-2", "happywan", "kling-4.5", "muse-video-2", "pixverse-v7", "kling-4.0"})
NO_LAST_FRAME = frozenset({"muse-video-2"})


class PreflightError(ValueError):
    """One sentence saying what this model does not take and what to change. Raised before anything is sent."""

    code = "preflight"


def _usable(model: Any) -> bool:
    if not isinstance(model, dict) or model.get("type", "video") != "video":
        return False
    if not isinstance(model.get("id"), str) or not MODEL_ID.match(model["id"]):
        return False
    c = model.get("constraints")
    if not isinstance(c, dict):
        return False
    d = c.get("duration_seconds")
    refs = c.get("references")
    if refs is not None and not (isinstance(refs, dict) and all(isinstance(v, int) and v >= 0 for v in refs.values())):
        return False
    tasks = model.get("tasks")
    if tasks is not None and not (isinstance(tasks, list) and all(isinstance(t, str) for t in tasks)):
        return False
    needs_frame = c.get("adaptive_needs_first_frame")
    if needs_frame is not None and not isinstance(needs_frame, list):
        return False
    return (
        isinstance(c.get("resolutions"), list) and bool(c["resolutions"]) and all(isinstance(r, str) for r in c["resolutions"])
        and isinstance(c.get("aspect_ratios"), list) and bool(c["aspect_ratios"]) and all(isinstance(r, str) for r in c["aspect_ratios"])
        and isinstance(d, dict) and isinstance(d.get("min"), int) and isinstance(d.get("max"), int) and 0 < d["min"] <= d["max"]
    )


def parse_catalog(raw: Any) -> list[dict]:
    """The catalog's video models, in its own order. Raises ValueError when there is none to offer."""
    data = raw.get("data") if isinstance(raw, dict) else None
    models = [m for m in data if _usable(m) and m.get("available", True) is not False] if isinstance(data, list) else []
    if not models:
        raise ValueError("the catalog lists no usable video model")
    return models


class Catalog:
    """The models on offer and where the list came from (`live` or `snapshot`)."""

    def __init__(self, models: list[dict], source: str):
        self.models = models
        self.source = source
        self._by_id = {m["id"]: m for m in models}

    def get(self, model_id: str) -> Optional[dict]:
        return self._by_id.get(model_id)

    def ids(self, task: Optional[str] = None) -> list[str]:
        """Every model id, or only the ones whose `tasks` include `task` (or any of several)."""
        if task is None:
            return [m["id"] for m in self.models]
        wanted = {task} if isinstance(task, str) else set(task)
        return [m["id"] for m in self.models if wanted & set(m.get("tasks") or ["generate"])]

    def draft_ids(self) -> list[str]:
        return [m["id"] for m in self.models if isinstance(m.get("draft"), dict) and m["draft"].get("available", True)]

    def resolutions(self, ids: Optional[list[str]] = None) -> list[str]:
        seen = {r for m in self.models if ids is None or m["id"] in ids for r in m["constraints"]["resolutions"]}
        return [r for r in RES_ORDER if r in seen] + sorted(seen - set(RES_ORDER))

    def aspect_ratios(self) -> list[str]:
        seen = {r for m in self.models for r in m["constraints"]["aspect_ratios"]}
        return [r for r in RATIO_ORDER if r in seen] + sorted(seen - set(RATIO_ORDER))

    def duration_range(self, ids: Optional[list[str]] = None) -> tuple[int, int]:
        spans = [m["constraints"]["duration_seconds"] for m in self.models if ids is None or m["id"] in ids]
        return min(s["min"] for s in spans), max(s["max"] for s in spans)

    def tooltip(self) -> str:
        """One line a model, for the dropdown: what it renders, how long, and what it does not take."""
        return " ".join(model_line(m) for m in self.models) + f" Limits: {LIMITS_PAGE}"


def load_catalog(
    base_url: str,
    fetch: Optional[Callable[[str, float], Any]] = None,
    snapshot: Path = SNAPSHOT_FILE,
    offline: bool = False,
) -> Catalog:
    """The live catalog when `fetch` brings it in time, else the bundled snapshot. Never raises for the network.

    `fetch(url, timeout)` returns the parsed JSON; with none given, or with `offline`, the snapshot is read.
    """
    if fetch is not None and not offline:
        try:
            live = Catalog(parse_catalog(fetch(f"{base_url.rstrip('/')}/models", CATALOG_TIMEOUT_SECONDS)), "live")
            _exercise(live)
            return live
        except Exception:  # noqa: BLE001 - this runs while ComfyUI imports the pack: nothing the network says may stop that
            pass  # the network is away, or the answer is not a catalog the nodes can draw: the snapshot stands in
    with open(snapshot, encoding="utf-8") as f:
        return Catalog(parse_catalog(json.load(f)), "snapshot")


def _exercise(catalog: Catalog) -> None:
    """Everything the nodes ask of a catalog when ComfyUI draws them, so one that cannot answer is found here."""
    catalog.tooltip()
    catalog.ids(("edit", "extend"))
    catalog.draft_ids()
    catalog.resolutions()
    catalog.aspect_ratios()
    catalog.duration_range()


# ------------------------------------------------------------------ words


def _or(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " or " + parts[-1]


def _and(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def _span(resolutions: list[str]) -> str:
    ordered = [r for r in RES_ORDER if r in resolutions] or list(resolutions)
    if len(ordered) == 1:
        return f"{ordered[0]} only"
    return f"{ordered[0]}-{ordered[-1]}" if len(ordered) > 2 else "/".join(ordered)


def reference_caps(model: dict) -> dict:
    refs = (model.get("constraints") or {}).get("references") or {}
    return {key: int(refs.get(key) or 0) for key in ("total", "images", "videos", "audio")}


def first_frame_only(model: dict) -> bool:
    return model["id"] in NO_LAST_FRAME or model["constraints"].get("last_frame") is False


def model_line(model: dict) -> str:
    c = model["constraints"]
    caps = reference_caps(model)
    bits = [_span(c["resolutions"]), f"{c['duration_seconds']['min']}-{c['duration_seconds']['max']} s"]
    if c.get("sound_always"):
        bits.append("always with sound")
    if model["id"] in PROMPT_ALWAYS:
        bits.append("prompt required")
    if not c.get("frames"):
        bits.append("no frames")
    elif first_frame_only(model):
        bits.append("first frame only")
    if caps["total"] == 0:
        bits.append("no references")
    elif not caps["videos"] and not caps["audio"]:
        bits.append(f"up to {caps['images']} reference images, no video or audio references")
    elif not caps["audio"]:
        bits.append("no audio references")
    return f"{model['id']}: {', '.join(bits)}."


# ------------------------------------------------------------------ checks


def check_request(model: Optional[dict], body: dict) -> None:
    """Raise PreflightError when `body` (a POST /v1/video/generations body) asks `model` for what it does not take.

    `model` is the catalog's entry, or None for a model the catalog does not list: then nothing is checked here and
    the API answers.
    """
    if model is None:
        return
    name = model["id"]
    c = model["constraints"]
    caps = reference_caps(model)
    prompt = (body.get("prompt") or "").strip()
    first, last = body.get("first_frame_url"), body.get("last_frame_url")
    counts = {field: len(body.get(field) or []) for field, _, _ in REFERENCE_FIELDS}
    has_refs = any(counts.values())
    draft = bool(body.get("draft"))

    if draft and name not in _draft_models(model):
        raise PreflightError(f"{name} has no draft mode: turn draft off (seedance-2.5 makes drafts).")

    resolution = body.get("resolution")
    if resolution is not None and resolution not in c["resolutions"]:
        raise PreflightError(f"{name} renders {_or(list(c['resolutions']))}, not {resolution}: set resolution to {_or(list(c['resolutions']))}.")

    ratio = body.get("aspect_ratio")
    if ratio is not None and ratio not in c["aspect_ratios"]:
        no_adaptive = " (it has no adaptive ratio)" if ratio == "adaptive" else ""
        raise PreflightError(f"{name} takes aspect_ratio {_or(list(c['aspect_ratios']))}{no_adaptive}: pick one of them.")
    needs_frame = c.get("adaptive_needs_first_frame") or []
    if ratio == "adaptive" and resolution in needs_frame and not first:
        raise PreflightError(f"{name} at {resolution} takes aspect_ratio adaptive only with a first_frame_url: pick a fixed ratio, or connect a first frame.")

    duration = body.get("duration")
    span = c["duration_seconds"]
    if duration is not None and not span["min"] <= int(duration) <= span["max"]:
        raise PreflightError(f"{name} clips run {span['min']} to {span['max']} seconds, not {duration}: set duration within that.")

    if c.get("sound_always") and body.get("generate_audio") is False:
        raise PreflightError(f"{name} has sound in every clip: turn generate_audio back on.")

    if (first or last) and not c.get("frames"):
        raise PreflightError(f"{name} takes no first or last frame: move the image to reference_image_urls and say in the prompt what it is.")
    if last and not first:
        raise PreflightError("last_frame_url needs a first_frame_url: add the first frame, or clear the last.")
    if last and first_frame_only(model):
        raise PreflightError(f"{name} takes a first frame alone: clear last_frame_url.")

    if has_refs and caps["total"] == 0:
        start = "start from first_frame_url or the prompt" if c.get("frames") else "describe it in the prompt"
        raise PreflightError(f"{name} takes no references: clear the reference lists and {start}.")
    for field, key, word in REFERENCE_FIELDS:
        if counts[field] and caps[key] == 0:
            taken = [k for _, k, _ in REFERENCE_FIELDS if caps[k]]  # images, videos, audio
            raise PreflightError(f"{name} takes no {word} references, only {_and(taken)}: clear {field}.")
        if counts[field] > caps[key]:
            raise PreflightError(f"{name} takes up to {caps[key]} {word} references, not {counts[field]}: shorten {field}.")
    if sum(counts.values()) > caps["total"] > 0:
        raise PreflightError(f"{name} takes up to {caps['total']} references in all, not {sum(counts.values())}: send fewer.")
    if (first or last) and has_refs:
        raise PreflightError(f"{name} takes frames or references, not both: clear one, or send the frame as one of reference_image_urls.")

    if not prompt:
        if name in PROMPT_ALWAYS:
            raise PreflightError(f"{name} needs a prompt in every request: write what happens in the clip.")
        if not first and not counts["reference_image_urls"] and not counts["reference_video_urls"]:
            raise PreflightError("Write a prompt, or connect a first frame or a reference image or video.")
    limit = c.get("max_prompt_chars")
    if isinstance(limit, int) and len(prompt) > limit:
        raise PreflightError(f"{name} takes a prompt of up to {limit:,} characters; this one has {len(prompt):,}: shorten it.")


def prepare_request(model: Optional[dict], body: dict) -> dict:
    """Check `body` against `model`, then return what to send: the same body, without the sound switch on a model
    whose every clip has sound (the API takes `true` or nothing there)."""
    check_request(model, body)
    if model is not None and model["constraints"].get("sound_always"):
        return {key: value for key, value in body.items() if key != "generate_audio"}
    return body


def _draft_models(model: dict) -> list[str]:
    return [model["id"]] if isinstance(model.get("draft"), dict) and model["draft"].get("available", True) else []


def check_task(model: Optional[dict], task: str, resolution: Optional[str], duration: Optional[int], prompt: str, catalog: Optional[Catalog] = None) -> None:
    """Raise PreflightError when `model` does not do `task` (edit or extend), or not at this size or length."""
    if model is None:
        return
    name = model["id"]
    tasks = list(model.get("tasks") or ["generate"])
    if task not in tasks:
        others = catalog.ids(task) if catalog else []
        does = [t for t in tasks if t != "generate"]
        what = f"{name} {_and([f'{t}s' for t in does])} but does not {task}" if does else f"{name} makes new clips only"
        raise PreflightError(f"{what}: pick {_or(others)} for task {task}." if others else f"{what}.")
    c = model["constraints"]
    if resolution is not None and resolution not in c["resolutions"]:
        raise PreflightError(f"{name} renders {_or(list(c['resolutions']))}, not {resolution}: set resolution to {_or(list(c['resolutions']))}.")
    span = c["duration_seconds"]
    if task == "extend" and duration is not None and not span["min"] <= int(duration) <= span["max"]:
        raise PreflightError(f"{name} extends by {span['min']} to {span['max']} seconds, not {duration}: set duration within that.")
    if not (prompt or "").strip():
        raise PreflightError("Write a prompt: what to change for an edit, what happens next for an extend.")
