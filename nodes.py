"""ComfyUI nodes for the loopling video API: Wan 3.0, PixVerse V7, Kling 4.0 and 4.5,
Seedance 2.6, 2.5 and 2.0, Muse Video 2, HappyWan, MAGI-2.5 and MAGI-2.

Three nodes, one key:
  - loopling Video: text, first/last frame or references -> VIDEO
  - loopling Edit or Extend Video: a source clip's URL + what to change, or what happens next -> VIDEO
  - loopling Promote Draft: a Seedance 2.5 480p draft's id -> the same take at 1080p or 4k

The model list and every model's limits come from GET https://loopling.ai/v1/models when ComfyUI loads the nodes
(loopling_models.py), with a bundled snapshot when the network is away: a model the API adds needs no new release.
A request a model would refuse stops here, before anything is sent, with a sentence that says what to change.

Inputs are public http(s) URLs, as the API takes them. The key is read from a file (loopling_api_key.txt in ComfyUI's
user folder, or api_key.txt in this folder), so it never lands in a saved or shared workflow file.
"""

from __future__ import annotations

from io import BytesIO

from typing_extensions import override

from comfy_api.latest import IO, ComfyExtension, InputImpl

from .loopling_client import (
    LooplingClient,
    LooplingError,
    build_generation_body,
    build_promotion_body,
    build_task_body,
    fetch_public_json,
    resolve_api_key,
    resolve_base_url,
    this_press,
)
from .loopling_models import PreflightError, check_task, load_catalog, prepare_request

CATEGORY = "loopling/video"

# Read once, when ComfyUI loads this pack: the live catalog, or the bundled snapshot when it does not answer.
CATALOG = load_catalog(resolve_base_url(), fetch=fetch_public_json)


def _first(options: list[str], wanted: str) -> str:
    return wanted if wanted in options else options[0]


def _checked(build):
    """Run a check and turn its sentence into the node's own error (ComfyUI shows it on the node)."""
    try:
        return build()
    except PreflightError as err:
        raise LooplingError(str(err), code=err.code) from None


def _stop_if_cancelled() -> None:
    """ComfyUI's Cancel, met on every turn of the wait: most lanes report no percent, and only a percent takes the
    progress bar to it. From ComfyUI 0.48 the Cancel of a press whose nodes all wait stands on its run alone."""
    import comfy.model_management as mm

    try:
        from server import PromptServer

        runs = PromptServer.instance.prompt_queue.interrupt_prompt.__self__.runs
        cancelled = any(run.interrupted for run in runs if run.prompt_id == this_press())
    except Exception:  # noqa: BLE001 - ComfyUI up to 0.47: one press at a time, one flag
        cancelled = mm.processing_interrupted()
    if cancelled:
        raise mm.InterruptProcessingException()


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
        if bar is not None:
            _stop_if_cancelled()
        if bar is not None and isinstance(gen.get("progress"), (int, float)):
            bar.update_absolute(int(gen["progress"]), 100)

    generation_id, url, data = await client.make(body, poll_seconds, on_progress=on_progress)
    if bar is not None:
        bar.update_absolute(100, 100)
    return InputImpl.VideoFromFile(BytesIO(data)), generation_id, url


_OUTPUTS = [
    IO.Video.Output(display_name="video"),
    IO.String.Output(display_name="generation_id", tooltip="vgen_… : read it again with GET /v1/video/generations/{id}."),
    IO.String.Output(display_name="video_url", tooltip="A signed link to the MP4, valid for 7 days."),
]


class LooplingVideo(IO.ComfyNode):
    @classmethod
    def define_schema(cls):
        models = CATALOG.ids()
        resolutions = CATALOG.resolutions()
        ratios = CATALOG.aspect_ratios()
        shortest, longest = CATALOG.duration_range()
        drafts = CATALOG.draft_ids()
        return IO.Schema(
            node_id="LooplingVideo",
            display_name="loopling Video",
            category=CATEGORY,
            description="Text, a first/last frame or reference images, videos and audio to a video clip, through the loopling API.",
            inputs=[
                IO.Combo.Input("model", options=models, default=_first(models, "seedance-2.5"), tooltip=CATALOG.tooltip()),
                IO.String.Input("prompt", multiline=True, default="", tooltip="What happens in the clip. Name reference images in it where the model asks for that (muse-video-2: @Image1, @Image2, …)."),
                IO.Combo.Input("resolution", options=resolutions, default=_first(resolutions, "720p"), tooltip="Each model renders some of these: the model's tooltip says which."),
                IO.Combo.Input("aspect_ratio", options=ratios, default=_first(ratios, "16:9"), tooltip="adaptive follows the first frame or the references, on the models that have it."),
                IO.Int.Input("duration", default=min(max(5, shortest), longest), min=shortest, max=longest, step=1, tooltip="Whole seconds, within the model's range."),
                IO.Boolean.Input("generate_audio", default=True, tooltip="Sound with the clip. Leave it on for the models that have sound in every clip."),
                IO.Int.Input(
                    "seed", default=-1, min=-1, max=2147483647, step=1, control_after_generate=False,
                    tooltip="-1 sends no seed. The same request with the same seed returns the same video.",
                ),
                IO.Boolean.Input("draft", default=False, advanced=True, tooltip=f"{', '.join(drafts) or 'seedance-2.5'} only: a cheap 480p draft you can promote to 1080p or 4k later."),
                IO.String.Input("first_frame_url", default="", optional=True, tooltip="A public image URL the clip starts on."),
                IO.String.Input("last_frame_url", default="", optional=True, tooltip="A public image URL it ends on (needs a first frame)."),
                IO.String.Input("reference_image_urls", multiline=True, default="", optional=True, tooltip="Public image URLs, one per line. Not with frames."),
                IO.String.Input("reference_video_urls", multiline=True, default="", optional=True, advanced=True, tooltip="Public video URLs, one per line. Their seconds bill with the clip's, except on magi-2.5 and magi-2."),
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
        body = _checked(lambda: prepare_request(CATALOG.get(model), body))
        return IO.NodeOutput(*(await _run(body)))


class LooplingEditOrExtend(IO.ComfyNode):
    @classmethod
    def define_schema(cls):
        # Only the models whose `tasks` in the catalog include edit or extend.
        models = CATALOG.ids(("edit", "extend")) or CATALOG.ids()
        resolutions = CATALOG.resolutions(models)
        shortest, longest = CATALOG.duration_range(models)
        edit_only = [m for m in CATALOG.ids("edit") if m not in CATALOG.ids("extend")]
        note = f"{', '.join(edit_only)}: edit only." if edit_only else "Every model here edits and extends."
        return IO.Schema(
            node_id="LooplingEditOrExtend",
            display_name="loopling Edit or Extend Video",
            category=CATEGORY,
            description="Change what is in a clip (edit), or continue it (extend). An edit bills the source's seconds too, an extend its new seconds alone.",
            inputs=[
                IO.Combo.Input("model", options=models, default=_first(models, "seedance-2.5"), tooltip=note),
                IO.Combo.Input("task", options=["edit", "extend"], default="extend"),
                IO.String.Input("video_url", default="", tooltip="The source clip: a public http(s) URL (a video_url output works)."),
                IO.String.Input("prompt", multiline=True, default="", tooltip="Edit: what to change. Extend: what happens next."),
                IO.Combo.Input("resolution", options=resolutions, default=_first(resolutions, "720p")),
                IO.Int.Input("duration", default=min(max(5, shortest), longest), min=shortest, max=longest, step=1, tooltip="Extend only: the new seconds. An edit keeps the source's length."),
            ],
            outputs=_OUTPUTS,
        )

    @classmethod
    async def execute(cls, model: str, task: str, video_url: str, prompt: str, resolution: str, duration: int) -> IO.NodeOutput:
        if not video_url.strip():
            raise LooplingError("Connect a video_url (a public link to the source clip).")
        _checked(lambda: check_task(CATALOG.get(model), task, resolution, duration, prompt, CATALOG))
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
