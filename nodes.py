"""ComfyUI nodes for the loopling video API: Seedance 2.5 / 2.0 (and their Flash, Fast and Mini), HappyWan and MAGI-2.

Three nodes, one key:
  - loopling Video: text, first/last frame or references -> VIDEO
  - loopling Edit or Extend Video: a source clip's URL + what to change, or what happens next -> VIDEO
  - loopling Promote Draft: a Seedance 2.5 480p draft's id -> the same take at 1080p or 4k

Inputs are public http(s) URLs, as the API takes them. The key is read from LOOPLING_API_KEY (or api_key.txt in this
folder), so it never lands in a saved or shared workflow file.
"""

from __future__ import annotations

import asyncio
from io import BytesIO

from typing_extensions import override

from comfy_api.latest import IO, ComfyExtension, InputImpl

from .loopling_client import (
    ASPECT_RATIOS,
    MODELS,
    RESOLUTIONS,
    LooplingClient,
    LooplingError,
    build_generation_body,
    build_promotion_body,
    build_task_body,
    resolve_api_key,
    resolve_base_url,
)

CATEGORY = "loopling/video"
MODEL_TOOLTIP = (
    "seedance-2.5: 480p-4k, 4-30 s. seedance-2.5-flash: 480p/720p, 4-30 s. seedance-2.0: 480p-1080p, 4-15 s. "
    "seedance-2.0-fast / -mini: 480p/720p, 4-15 s. happywan: 480p-1080p, 2-45 s, prompt required. "
    "magi-2: 1080p only, 4-30 s, always with sound, text or references only. Limits: https://loopling.ai/seedance/models"
)


def _progress_bar():
    try:
        import comfy.utils

        return comfy.utils.ProgressBar(100)
    except Exception:  # outside a running ComfyUI (tests)
        return None


async def _run(body: dict, poll_seconds: float = 5.0) -> tuple[InputImpl.VideoFromFile, str, str]:
    client = LooplingClient(resolve_api_key(), resolve_base_url())
    bar = _progress_bar()

    def on_progress(gen: dict) -> None:
        if bar is not None and isinstance(gen.get("progress"), (int, float)):
            bar.update_absolute(int(gen["progress"]), 100)

    created = await asyncio.to_thread(client.submit, body)
    gen = await asyncio.to_thread(client.wait, created["id"], poll_seconds, 1800.0, on_progress)
    video = gen.get("video") or {}
    if not video.get("url"):
        raise LooplingError(f"Generation {created['id']} succeeded without a clip; read it again in a moment.")
    data = await asyncio.to_thread(client.download, video["url"])
    if bar is not None:
        bar.update_absolute(100, 100)
    return InputImpl.VideoFromFile(BytesIO(data)), created["id"], video["url"]


_OUTPUTS = [
    IO.Video.Output(display_name="video"),
    IO.String.Output(display_name="generation_id", tooltip="vgen_… : read it again with GET /v1/video/generations/{id}."),
    IO.String.Output(display_name="video_url", tooltip="A signed link to the MP4, valid for 15 minutes."),
]


class LooplingVideo(IO.ComfyNode):
    @classmethod
    def define_schema(cls):
        return IO.Schema(
            node_id="LooplingVideo",
            display_name="loopling Video",
            category=CATEGORY,
            description="Text, a first/last frame or reference images, videos and audio to a video clip, through the loopling API.",
            inputs=[
                IO.Combo.Input("model", options=list(MODELS), default="seedance-2.5", tooltip=MODEL_TOOLTIP),
                IO.String.Input("prompt", multiline=True, default="", tooltip="What happens in the clip. Required for happywan and magi-2."),
                IO.Combo.Input("resolution", options=list(RESOLUTIONS), default="720p", tooltip="magi-2 takes 1080p only."),
                IO.Combo.Input("aspect_ratio", options=list(ASPECT_RATIOS), default="16:9", tooltip="magi-2 takes no adaptive."),
                IO.Int.Input("duration", default=5, min=2, max=45, step=1, tooltip="Whole seconds, within the model's range."),
                IO.Boolean.Input("generate_audio", default=True, tooltip="Sound with the clip (magi-2 always has sound)."),
                IO.Int.Input(
                    "seed", default=-1, min=-1, max=2147483647, step=1, control_after_generate=False,
                    tooltip="-1 sends no seed. Some models and tiers take none: leave it at -1 there.",
                ),
                IO.Boolean.Input("draft", default=False, advanced=True, tooltip="seedance-2.5 only: a cheap 480p draft you can promote to 1080p or 4k later."),
                IO.String.Input("first_frame_url", default="", optional=True, tooltip="A public image URL the clip starts on."),
                IO.String.Input("last_frame_url", default="", optional=True, tooltip="A public image URL it ends on (needs a first frame)."),
                IO.String.Input("reference_image_urls", multiline=True, default="", optional=True, tooltip="Public image URLs, one per line. Not with frames."),
                IO.String.Input("reference_video_urls", multiline=True, default="", optional=True, advanced=True, tooltip="Public video URLs, one per line. Their seconds bill too."),
                IO.String.Input("reference_audio_urls", multiline=True, default="", optional=True, advanced=True, tooltip="Public audio URLs, one per line."),
            ],
            outputs=_OUTPUTS,
        )

    @classmethod
    async def execute(
        cls,
        model: str,
        prompt: str,
        resolution: str,
        aspect_ratio: str,
        duration: int,
        generate_audio: bool,
        seed: int,
        draft: bool = False,
        first_frame_url: str = "",
        last_frame_url: str = "",
        reference_image_urls: str = "",
        reference_video_urls: str = "",
        reference_audio_urls: str = "",
    ) -> IO.NodeOutput:
        body = build_generation_body(
            model, prompt, resolution, aspect_ratio, duration, generate_audio, seed,
            first_frame_url or "", last_frame_url or "", reference_image_urls or "", reference_video_urls or "",
            reference_audio_urls or "", draft,
        )
        return IO.NodeOutput(*(await _run(body)))


class LooplingEditOrExtend(IO.ComfyNode):
    @classmethod
    def define_schema(cls):
        return IO.Schema(
            node_id="LooplingEditOrExtend",
            display_name="loopling Edit or Extend Video",
            category=CATEGORY,
            description="Change what is in a clip (edit), or continue it (extend). The source's seconds bill too.",
            inputs=[
                IO.Combo.Input("model", options=[m for m in MODELS if m != "magi-2"], default="seedance-2.5", tooltip="happywan edits but does not extend."),
                IO.Combo.Input("task", options=["edit", "extend"], default="extend"),
                IO.String.Input("video_url", default="", tooltip="The source clip: a public http(s) URL (a video_url output works)."),
                IO.String.Input("prompt", multiline=True, default="", tooltip="Edit: what to change. Extend: what happens next."),
                IO.Combo.Input("resolution", options=["720p", "480p", "1080p"], default="720p"),
                IO.Int.Input("duration", default=5, min=2, max=30, step=1, tooltip="Extend only: the new seconds. An edit keeps the source's length."),
            ],
            outputs=_OUTPUTS,
        )

    @classmethod
    async def execute(cls, model: str, task: str, video_url: str, prompt: str, resolution: str, duration: int) -> IO.NodeOutput:
        if not video_url.strip():
            raise LooplingError("Connect a video_url (a public link to the source clip).")
        return IO.NodeOutput(*(await _run(build_task_body(model, task, video_url, prompt, resolution, duration))))


class LooplingPromoteDraft(IO.ComfyNode):
    @classmethod
    def define_schema(cls):
        return IO.Schema(
            node_id="LooplingPromoteDraft",
            display_name="loopling Promote Draft",
            category=CATEGORY,
            description="Render a succeeded Seedance 2.5 draft again at 1080p or 4k, within 14 days, with the draft's own prompt and seconds.",
            inputs=[
                IO.String.Input("draft_id", default="", tooltip="The generation_id of a draft made with draft on."),
                IO.Combo.Input("resolution", options=["1080p", "4k"], default="1080p"),
            ],
            outputs=_OUTPUTS,
        )

    @classmethod
    async def execute(cls, draft_id: str, resolution: str) -> IO.NodeOutput:
        if not draft_id.strip():
            raise LooplingError("Connect the generation_id of a seedance-2.5 draft.")
        return IO.NodeOutput(*(await _run(build_promotion_body("seedance-2.5", draft_id, resolution))))


class LooplingExtension(ComfyExtension):
    @override
    async def get_node_list(self) -> list[type[IO.ComfyNode]]:
        return [LooplingVideo, LooplingEditOrExtend, LooplingPromoteDraft]


async def comfy_entrypoint() -> LooplingExtension:
    return LooplingExtension()
