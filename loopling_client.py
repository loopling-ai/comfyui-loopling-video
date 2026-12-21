"""A small client for the loopling video API (https://loopling.ai/v1), standard library only.

Submit, poll, download: the three calls of https://loopling.ai/developers/docs/create-video-generation.
Every error a person can act on is turned into one plain sentence (`LooplingError`), never a stack trace.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
import urllib.parse
import uuid
from pathlib import Path
from typing import Any, Callable, Optional

DEFAULT_BASE_URL = "https://loopling.ai/v1"
# The key lives in a file, never in a node's field and never in the environment: `loopling_api_key.txt` in ComfyUI's
# user folder (it stays there when the pack is updated), or `api_key.txt` in this pack's own folder.
USER_KEY_FILE_NAME = "loopling_api_key.txt"
KEY_FILE = Path(__file__).resolve().parent / "api_key.txt"
KEYS_PAGE = "https://loopling.ai/developers/keys"
USER_AGENT = "loopling-comfyui/0.2.4"

FINAL_STATUSES = ("succeeded", "failed", "cancelled")

# A finished clip's `video.url` is a short-lived signed link on the API's file storage. Downloads go only there, or to
# the origin of the API base itself, over https (the base's own scheme when a test passes another base),
# and every redirect is checked again. The key is never sent with a download.
SIGNED_LINK_HOST_SUFFIX = ".r2.cloudflarestorage.com"
GENERATION_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")

# The models and their limits are not typed here: loopling_models.py reads them from GET /v1/models.


class LooplingError(RuntimeError):
    """One sentence a person can act on, plus the API's own code when there is one."""

    def __init__(self, message: str, code: Optional[str] = None, status: Optional[int] = None):
        super().__init__(message)
        self.code = code
        self.status = status


def key_files() -> list[Path]:
    """Where the key is looked for, in order: ComfyUI's user folder, then this pack's own folder."""
    files = []
    try:
        import folder_paths  # ComfyUI's own module; not there when this file is used outside ComfyUI

        files.append(Path(folder_paths.get_user_directory()) / USER_KEY_FILE_NAME)
    except Exception:  # noqa: BLE001 - outside ComfyUI, or a ComfyUI too old to name its user folder
        pass
    files.append(KEY_FILE)
    return files


def resolve_api_key(explicit: str = "") -> str:
    """The key a caller passes, else the first key file that holds one. Read on every run: no restart after writing it."""
    if explicit and explicit.strip():
        return explicit.strip()
    files = key_files()
    for path in files:
        try:
            text = path.read_text(encoding="utf-8-sig").strip() if path.is_file() else ""
        except (OSError, UnicodeDecodeError):
            text = ""
        if text:
            return text.splitlines()[0].strip()
    raise LooplingError(
        f"No loopling API key. Put the key alone in a text file at {files[0]} and run again. "
        f"Since 0.2.2 the key is read from a file; the LOOPLING_API_KEY environment variable is not read. "
        f"Keys: {KEYS_PAGE}",
        code="missing_api_key",
    )


def resolve_base_url(explicit: str = "") -> str:
    """The API's address: always loopling.ai, unless a test passes another."""
    return (explicit or DEFAULT_BASE_URL).strip().rstrip("/")


def plain_error(status: int, body: Any) -> LooplingError:
    """The API's error envelope ({"error": {type, code, message, param}}) as one plain sentence."""
    err = body.get("error") if isinstance(body, dict) else None
    code = err.get("code") if isinstance(err, dict) else None
    message = (err.get("message") if isinstance(err, dict) else None) or f"HTTP {status}"
    param = err.get("param") if isinstance(err, dict) else None
    if status == 401:
        text = f"loopling refused the API key: {message} Check the key in your key file (it starts with lpl_). Keys: {KEYS_PAGE}"
    elif status == 402:
        text = f"Not enough balance for this clip. {message}"
    elif code == "content_rejected":
        where = f" (it flagged: {param})" if param else ""
        text = f"The model's content check refused this request{where}. {message} Change it and run again."
    elif status == 429:
        text = f"Too many requests right now. {message}"
    elif status in (502, 503):
        text = f"The model is busy or unavailable right now; nothing was charged. {message} Try again in a few minutes."
    elif status == 400 and param:
        text = f"The field \"{param}\" needs fixing: {message}"
    else:
        text = message
    return LooplingError(text, code=code, status=status)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """API calls carry the key, so they never follow a redirect anywhere."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


class _CheckedRedirect(urllib.request.HTTPRedirectHandler):
    """A download follows a redirect only to a place `allowed` accepts."""

    def __init__(self, allowed: Callable[[str], bool]):
        super().__init__()
        self.allowed = allowed

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not self.allowed(newurl):
            raise LooplingError("The clip's link redirected somewhere unexpected, so it was not downloaded.", code="download_refused")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_public_json(url: str, timeout: float) -> Any:
    """A public JSON document (the model catalog): no key is sent and no redirect is followed."""
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT})
    with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as resp:
        return json.loads(resp.read(2_000_000).decode("utf-8"))


class LooplingClient:
    def __init__(self, api_key: str, base_url: str = DEFAULT_BASE_URL, timeout: float = 60.0):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._api = urllib.request.build_opener(_NoRedirect)

    def download_allowed(self, url: str) -> bool:
        """https on the signed-link storage, or the API base's own origin."""
        target = urllib.parse.urlsplit(url)
        base = urllib.parse.urlsplit(self.base_url)
        host = (target.hostname or "").lower()
        if (target.scheme, target.netloc.lower()) == (base.scheme, base.netloc.lower()) and target.scheme in ("https", "http"):
            return True
        return target.scheme == "https" and host.endswith(SIGNED_LINK_HOST_SUFFIX)

    def _request(self, method: str, path: str, body: Optional[dict] = None, headers: Optional[dict] = None) -> Any:
        url = f"{self.base_url}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", f"Bearer {self.api_key}")
        req.add_header("Accept", "application/json")
        req.add_header("User-Agent", USER_AGENT)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        for name, value in (headers or {}).items():
            req.add_header(name, value)
        try:
            with self._api.open(req, timeout=self.timeout) as resp:
                raw = resp.read()
                return json.loads(raw.decode("utf-8")) if raw else None
        except urllib.error.HTTPError as http_err:
            raw = http_err.read()
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                parsed = None
            raise plain_error(http_err.code, parsed) from None
        except urllib.error.URLError as url_err:
            raise LooplingError(f"Could not reach {self.base_url}: {url_err.reason}", code="network_error") from None

    def submit(self, body: dict, idempotency_key: Optional[str] = None) -> dict:
        key = idempotency_key or f"comfyui-{uuid.uuid4()}"
        return self._request("POST", "/video/generations", body, {"Idempotency-Key": key})

    def get(self, generation_id: str) -> dict:
        if not GENERATION_ID.match(generation_id or ""):
            raise LooplingError("That is not a generation id (it looks like vgen_…).", code="invalid_generation_id")
        return self._request("GET", f"/video/generations/{generation_id}")

    def wait(
        self,
        generation_id: str,
        poll_seconds: float = 5.0,
        timeout_seconds: float = 1800.0,
        on_progress: Optional[Callable[[dict], None]] = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> dict:
        """Poll until the generation ends; return it when it succeeded, raise a plain sentence otherwise."""
        waited = 0.0
        while True:
            gen = self.get(generation_id)
            if on_progress:
                on_progress(gen)
            status = gen.get("status")
            if status == "succeeded":
                return gen
            if status in ("failed", "cancelled"):
                err = gen.get("error") or {}
                if err.get("code") == "content_rejected":
                    where = f" (it flagged: {err['param']})" if err.get("param") else ""
                    message = err.get("message", "")
                    tail = "" if "nothing was charged" in message.lower() else " Nothing was charged."
                    raise LooplingError(f"The model's content check refused this clip{where}. {message}{tail}".strip(), code="content_rejected")
                reason = err.get("message") or f"The generation ended {status}."
                tail = "" if "nothing was charged" in reason.lower() else "; nothing was charged"
                raise LooplingError(f"{reason} Generation {generation_id}{tail}.", code=err.get("code") or status)
            if waited >= timeout_seconds:
                raise LooplingError(
                    f"Still rendering after {int(timeout_seconds)} s. It keeps going: read generation {generation_id} later.",
                    code="poll_timeout",
                )
            sleep(poll_seconds)
            waited += poll_seconds

    def download(self, url: str) -> bytes:
        """The clip's bytes. `video.url` is a signed link valid for 15 minutes: no key is sent to it."""
        if not self.download_allowed(url):
            raise LooplingError("The clip's link is not on loopling's file storage, so it was not downloaded.", code="download_refused")
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        opener = urllib.request.build_opener(_CheckedRedirect(self.download_allowed))
        try:
            with opener.open(req, timeout=max(self.timeout, 300)) as resp:
                return resp.read()
        except urllib.error.URLError as url_err:
            raise LooplingError(f"Could not download the clip: {url_err}", code="download_failed") from None


def url_list(text: str) -> list[str]:
    """One URL per line (or comma-separated), blanks dropped."""
    parts = [p.strip() for line in (text or "").splitlines() for p in line.split(",")]
    return [p for p in parts if p]


def build_generation_body(
    model: str,
    prompt: str,
    resolution: str,
    aspect_ratio: str,
    duration: int,
    generate_audio: bool = True,
    seed: int = -1,
    first_frame_url: str = "",
    last_frame_url: str = "",
    reference_image_urls: str = "",
    reference_video_urls: str = "",
    reference_audio_urls: str = "",
    draft: bool = False,
) -> dict:
    """The JSON body of POST /v1/video/generations, sending only what was set (the server fills its defaults)."""
    body: dict = {"model": model, "duration": int(duration)}
    if prompt and prompt.strip():
        body["prompt"] = prompt.strip()
    if draft:
        body["draft"] = True  # seedance-2.5 only: a 480p draft, promotable later
    else:
        body["resolution"] = resolution
    if aspect_ratio:
        body["aspect_ratio"] = aspect_ratio
    # Sent as set. Where a model has sound in every clip, loopling_models.prepare_request takes it out again.
    body["generate_audio"] = bool(generate_audio)
    if seed is not None and int(seed) >= 0:
        body["seed"] = int(seed)
    if first_frame_url.strip():
        body["first_frame_url"] = first_frame_url.strip()
    if last_frame_url.strip():
        body["last_frame_url"] = last_frame_url.strip()
    for field, raw in (
        ("reference_image_urls", reference_image_urls),
        ("reference_video_urls", reference_video_urls),
        ("reference_audio_urls", reference_audio_urls),
    ):
        urls = url_list(raw)
        if urls:
            body[field] = urls
    return body


def build_task_body(model: str, task: str, video_url: str, prompt: str, resolution: str, duration: int) -> dict:
    """An edit (renders the source's length: no duration) or an extend (duration = the new seconds)."""
    body: dict = {"model": model, "task": task, "video_url": video_url.strip(), "prompt": prompt.strip(), "resolution": resolution}
    if task == "extend":
        body["duration"] = int(duration)
    return body


def build_promotion_body(model: str, draft_id: str, resolution: str) -> dict:
    return {"model": model, "draft_id": draft_id.strip(), "resolution": resolution}
