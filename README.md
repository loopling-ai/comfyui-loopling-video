# loopling Video for ComfyUI

Seedance 2.5, Seedance 2.0 (with Flash, Fast and Mini), HappyWan and MAGI-2 in ComfyUI, on one loopling API key.
Same models. Less per second.

![The loopling Video node rendering a Seedance 2.5 clip into Save Video](https://raw.githubusercontent.com/loopling-ai/comfyui-loopling-video/main/docs/text-to-video.png)

## Nodes

| Node | What it does | Outputs |
| --- | --- | --- |
| **loopling Video** | Text, a first and last frame, or reference images, videos and audio to a clip. A `draft` switch makes a 480p Seedance 2.5 draft. | `video`, `generation_id`, `video_url` |
| **loopling Edit or Extend Video** | Change what is in a clip (edit), or continue it (extend). | `video`, `generation_id`, `video_url` |
| **loopling Promote Draft** | Renders a draft again at 1080p or 4k, with the draft's own prompt and seconds, within 14 days. | `video`, `generation_id`, `video_url` |

`video` plugs into the core **Save Video** node. `video_url` is a signed link to the MP4, valid for 15 minutes, so it can feed the edit and extend node.

## Models

| Model | Resolutions | Seconds | Notes |
| --- | --- | --- | --- |
| `seedance-2.5` | 480p, 720p, 1080p, 4k | 4–30 | Drafts at 480p, promotable to 1080p or 4k |
| `seedance-2.5-flash` | 480p, 720p | 4–30 | |
| `seedance-2.0` | 480p, 720p, 1080p | 4–15 | |
| `seedance-2.0-fast` | 480p, 720p | 4–15 | |
| `seedance-2.0-mini` | 480p, 720p | 4–15 | |
| `happywan` | 480p, 720p, 1080p | 2–45 | Prompt always required; edits, does not extend |
| `magi-2` | 1080p | 4–30 | Always with sound; from text or references only |

The live list, with every limit: `GET https://loopling.ai/v1/models`, or [loopling.ai/developers](https://loopling.ai/developers).

## Install

1. ComfyUI Manager: search **loopling Video** and install. Or clone this repository into `ComfyUI/custom_nodes/`.
2. Make a key at [loopling.ai/developers/keys](https://loopling.ai/developers/keys).
3. Give ComfyUI the key, either way:
   - set `LOOPLING_API_KEY=lpl_…` in the environment that starts ComfyUI, or
   - put the key alone in a file named `api_key.txt` in this folder (it is git-ignored).

   The key never goes into a node's fields, so it never lands in a workflow you save or share.
4. Restart ComfyUI. The nodes are under **loopling → video**. Open an example from `example_workflows/`.

No extra Python packages: the nodes use the standard library.

## Inputs are links

The API takes images, videos and audio as public `http(s)` links: `first_frame_url`, `last_frame_url`, and one link per line in `reference_image_urls`, `reference_video_urls` and `reference_audio_urls`. Images may be JPEG, PNG, WebP, BMP, TIFF, GIF or HEIC. Frames and reference lists don't mix in one request.

## Price

You pay per second of video, from a prepaid balance. Through January 5, 2027, pay as you go is 23% below the official per-second price, 26% from $1,000 and 29% from $5,000 of top-ups in the 30 days before a request; after that, 16%, 19% and 22%. A failed or refused generation costs nothing. Every rate: [loopling.ai/developers/pricing](https://loopling.ai/developers/pricing).

## When something goes wrong

The node stops with one sentence saying what to do:

| What you see | Why |
| --- | --- |
| *loopling refused the API key* | The key is missing, mistyped or revoked. |
| *Not enough balance for this clip* | The balance (or the key's own spending limit) can't cover it. The sentence says how much it needs. |
| *The model's content check refused this request* | The model's own check refused the prompt or an input, and names which when it can. Nothing is charged. |
| *The field "duration" needs fixing* | A value is outside what the model takes; the sentence gives the range. |
| *The model is busy or unavailable right now* | Nothing is charged; try again in a few minutes. |

## Developing

```bash
python3 -m unittest discover -s tests   # request bodies and error sentences, no network
```

`LOOPLING_API_BASE` points the nodes at another base URL.

API reference: [loopling.ai/developers/docs](https://loopling.ai/developers/docs/create-video-generation).

MIT licensed.
