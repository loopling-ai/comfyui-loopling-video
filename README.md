# loopling Video for ComfyUI

Wan 3.0, PixVerse V7, Kling 4.0 and 4.5, Seedance 2.6, 2.5 and 2.0, Muse Video 2, HappyWan, MAGI-2.5 and MAGI-2 in ComfyUI, on one loopling API key.
Three nodes: text, frames or references to video; edit or extend a clip; promote a draft. Paid by the second.

[Get a key](https://loopling.ai/developers/keys) · [Every price](https://loopling.ai/developers/pricing) · [API docs](https://loopling.ai/developers/docs/create-video-generation) · [Models as JSON](https://loopling.ai/v1/models)

PixVerse V7 costs <!-- prices:start line model=pixverse-v7 -->$0.0270 a second at 480p, $0.0540 at 720p, $0.1080 at 1080p and $0.2025 at 2K<!-- prices:end -->; Kling 4.0, <!-- prices:start line model=kling-4.0 -->$0.0905 a second at 720p and $0.1355 at 1080p<!-- prices:end -->; Seedance 2.6, <!-- prices:start line model=seedance-2.6 -->$0.1690 a second at 720p, $0.4790 at 1080p and $0.7783 at 4K<!-- prices:end -->; Seedance 2.5, <!-- prices:start line model=seedance-2.5 -->$0.0775 a second at 480p, $0.1745 at 720p, $0.4150 at 1080p and $0.7035 at 4K<!-- prices:end -->; Kling 4.5, <!-- prices:start line model=kling-4.5 -->$0.0295 a second at 480p and $0.1398 at 1080p<!-- prices:end -->; Muse Video 2, <!-- prices:start line model=muse-video-2 -->$0.0616 a second at 720p<!-- prices:end -->. [Every model](#price-per-second) is below.

![The loopling Video node rendering a Seedance 2.5 clip into Save Video](docs/text-to-video.png)

## Models

Read from the API when ComfyUI loads the nodes, so the dropdown lists a new model the day the API has it, with no update of this pack. Offline, a bundled snapshot stands in.

<!-- prices:start limits models=all -->
| Model | `model` | Resolutions | Length | Frames | References | Does | Sound |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Wan 3.0 | `wan-3.0` | 720p, 1080p | 4–15 s | yes | 10 images, 5 videos, 5 audio | new clip | on or off |
| MAGI-2.5 | `magi-2.5` | 1080p | 4–30 s | – | 50 images, 10 videos, 10 audio | new clip | always |
| PixVerse V7 | `pixverse-v7` | 480p, 720p, 1080p, 2K | 4–60 s | first only | 30 images, 5 videos, 5 audio | new clip | on or off |
| Gemini Omni 1.2 Flash | `omni-1.2-flash` | 720p, 1080p, 4K | 3–15 s | yes | 6 images | new clip | always |
| Seedance 2.6 | `seedance-2.6` | 720p, 1080p, 4K | 4–30 s | yes | 30 images, 10 videos, 10 audio | new clip, extend, edit | on or off |
| Seedance 2.6 Flash | `seedance-2.6-flash` | 480p, 720p, 1080p | 4–30 s | yes | 10 images, 5 videos, 5 audio | new clip, extend, edit | on or off |
| Muse Video 2 | `muse-video-2` | 720p | 4–30 s | first only | 20 images | new clip | always |
| Kling 4.5 | `kling-4.5` | 480p, 1080p | 3–45 s | yes | – | new clip | always |
| Kling 4.0 | `kling-4.0` | 720p, 1080p | 4–30 s | yes | 10 images, 5 videos | new clip | on or off |
| Seedance 2.0 Mini | `seedance-2.0-mini` | 480p, 720p | 4–15 s | yes | 9 images, 3 videos, 3 audio | new clip, extend, edit | on or off |
| HappyWan | `happywan` | 480p, 720p, 1080p | 2–45 s | yes | 50 images, 10 videos, 10 audio | new clip, edit | on or off |
| MAGI-2 | `magi-2` | 1080p | 4–30 s | – | 10 images, 5 videos, 5 audio | new clip | always |
| Seedance 2.5 Flash | `seedance-2.5-flash` | 480p, 720p | 4–30 s | yes | 10 images, 5 videos, 5 audio | new clip, extend, edit | on or off |
| Seedance 2.5 | `seedance-2.5` | 480p, 720p, 1080p, 4K | 4–30 s | yes | 30 images, 10 videos, 10 audio | new clip, extend, edit | on or off |
| Seedance 2.0 | `seedance-2.0` | 480p, 720p, 1080p, 4K | 4–15 s | yes | 9 images, 3 videos, 3 audio | new clip, extend, edit | on or off |
| Seedance 2.0 Fast | `seedance-2.0-fast` | 480p, 720p | 4–15 s | yes | 9 images, 3 videos, 3 audio | new clip, extend, edit | on or off |
<!-- prices:end -->

A request a model does not take stops in the node, before anything is sent, with a sentence that says what to change:

> kling-4.5 renders 480p or 1080p, not 720p: set resolution to 480p or 1080p.

## Price per second

<!-- prices:start table models=all -->
| Model | `model` | 480p | 720p | 1080p | 2K | 4K | Length |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| Wan 3.0 | `wan-3.0` | – | $0.0770 | $0.1540 | – | – | 4–15 s |
| MAGI-2.5 | `magi-2.5` | – | – | $0.0770 | – | – | 4–30 s |
| PixVerse V7 | `pixverse-v7` | $0.0270 | $0.0540 | $0.1080 | $0.2025 | – | 4–60 s |
| Gemini Omni 1.2 Flash | `omni-1.2-flash` | – | $0.0535 | $0.0802 | – | $0.1605 | 3–15 s |
| Seedance 2.6 | `seedance-2.6` | – | $0.1690 | $0.4790 | – | $0.7783 | 4–30 s |
| Seedance 2.6 Flash | `seedance-2.6-flash` | $0.0384 | $0.0781 | $0.1571 | – | – | 4–30 s |
| Muse Video 2 | `muse-video-2` | – | $0.0616 | – | – | – | 4–30 s |
| Kling 4.5 | `kling-4.5` | $0.0295 | – | $0.1398 | – | – | 3–45 s |
| Kling 4.0 | `kling-4.0` | – | $0.0905 | $0.1355 | – | – | 4–30 s |
| Seedance 2.0 Mini | `seedance-2.0-mini` | $0.0270 | $0.0582 | – | – | – | 4–15 s |
| HappyWan | `happywan` | $0.0385 | $0.0770 | $0.1540 | – | – | 2–45 s |
| MAGI-2 | `magi-2` | – | – | $0.0616 | – | – | 4–30 s |
| Seedance 2.5 Flash | `seedance-2.5-flash` | $0.0517 | $0.1164 | – | – | – | 4–30 s |
| Seedance 2.5 | `seedance-2.5` | $0.0775 | $0.1745 | $0.4150 | – | $0.7035 | 4–30 s |
| Seedance 2.0 | `seedance-2.0` | $0.0541 | $0.1164 | $0.2881 | – | $0.5980 | 4–15 s |
| Seedance 2.0 Fast | `seedance-2.0-fast` | $0.0375 | $0.0810 | – | – | – | 4–15 s |

US dollars per second of video, audio included. From [`/v1/models`](https://loopling.ai/v1/models), read on January 1, 2027.
<!-- prices:end -->

Billed per delivered second from a prepaid balance, rounded up to the cent once per clip. A failed or refused generation costs nothing. With a reference video, see [every price](https://loopling.ai/developers/pricing).

## Nodes

| Node | What it does | Outputs |
| --- | --- | --- |
| **loopling Video** | Text, a first and last frame, or reference images, videos and audio to a clip. A `draft` switch makes a 480p Seedance 2.5 draft. | `video`, `generation_id`, `video_url` |
| **loopling Edit or Extend Video** | Change what is in a clip (edit), or continue it (extend). Lists only the models that do one of them. | `video`, `generation_id`, `video_url` |
| **loopling Promote Draft** | Renders a draft again at 1080p or 4k, with the draft's own prompt and seconds, within 14 days. | `video`, `generation_id`, `video_url` |

`video` plugs into the core **Save Video** node. `video_url` is a signed link to the MP4, valid for 7 days, so it can feed the edit and extend node.

## Install

1. Install the pack, any of three ways. It is in the [Comfy Registry](https://registry.comfy.org/nodes/loopling-video) as `loopling-video`.
   - In ComfyUI Manager, search **loopling** and install **loopling Video**.
   - With the Comfy CLI:

     ```bash
     comfy node install loopling-video
     ```

   - By hand:

     ```bash
     cd ComfyUI/custom_nodes
     git clone https://github.com/loopling-ai/comfyui-loopling-video
     ```

2. Make a key at [loopling.ai/developers/keys](https://loopling.ai/developers/keys). A key needs an account with one completed top-up.
3. Put the key alone in a text file named `loopling_api_key.txt` in ComfyUI's `user` folder (`ComfyUI/user/loopling_api_key.txt`). It stays there when the pack is updated, and it is read on every run, so a new key needs no restart. A file named `api_key.txt` in this pack's own folder works too (it is git-ignored).

   The key never goes into a node's fields, so it never lands in a workflow you save or share. Since 0.2.2 it is read from a file only: the `LOOPLING_API_KEY` environment variable is not read, and a run without a key file says where to put one.
4. Restart ComfyUI. The nodes are under **loopling → video**.

No extra Python packages: the nodes use the standard library.

## Example workflows

One for each family, in `example_workflows/`. Drag a file onto the canvas, or open it from **Workflows → Browse templates**.

| Workflow | What it shows | As it opens | First run |
| --- | --- | --- | ---: |
| [PixVerse V7: text to video](example_workflows/loopling-pixverse-v7-text-to-video.json) | PixVerse V7 from a prompt, at its shortest and smallest; one clip runs up to 60 seconds. | 4 s at 480p | <!-- prices:start cost model=pixverse-v7 resolution=480p seconds=4 -->$0.11<!-- prices:end --> |
| [Kling 4.0: from reference images](example_workflows/loopling-kling-4.0-from-reference-images.json) | Up to 10 images, each named in the prompt by its place in the list. | 4 s at 720p | <!-- prices:start cost model=kling-4.0 resolution=720p seconds=4 -->$0.37<!-- prices:end --> |
| [Kling 4.5: one long take](example_workflows/loopling-kling-one-long-take.json) | One unbroken clip of up to 45 seconds, with sound, from the prompt alone. | 5 s at 480p | <!-- prices:start cost model=kling-4.5 resolution=480p seconds=5 -->$0.15<!-- prices:end --> |
| [Muse Video 2: from reference images](example_workflows/loopling-muse-from-reference-images.json) | Up to 20 images, named `@Image1`, `@Image2`, … in the prompt. | 4 s at 720p | <!-- prices:start cost model=muse-video-2 resolution=720p seconds=4 -->$0.25<!-- prices:end --> |
| [HappyWan: edit a clip in words](example_workflows/loopling-happywan-edit-in-words.json) | A clip's link and a sentence saying what to change. | a 4 s clip, edited at 480p | <!-- prices:start cost model=happywan resolution=480p seconds=8 -->$0.31<!-- prices:end --> |
| [MAGI-2: 1080p with sound](example_workflows/loopling-magi-2-text-to-video.json) | Picture and sound made together, from text. | 5 s at 1080p | <!-- prices:start cost model=magi-2 resolution=1080p seconds=5 -->$0.31<!-- prices:end --> |
| [Seedance 2.6: text to video](example_workflows/loopling-seedance-2.6-text-to-video.json) | Seedance 2.6 from a prompt, at its shortest and smallest. | 4 s at 720p | <!-- prices:start cost model=seedance-2.6 resolution=720p seconds=4 -->$0.68<!-- prices:end --> |
| [Seedance: text to video](example_workflows/loopling-text-to-video.json) | The shortest graph: a prompt in, a clip saved. | 5 s at 480p | <!-- prices:start cost model=seedance-2.5 resolution=480p seconds=5 -->$0.39<!-- prices:end --> |
| [Seedance: first frame to video](example_workflows/loopling-first-frame-to-video.json) | A clip that opens on an image. | 5 s at 480p | <!-- prices:start cost model=seedance-2.0 resolution=480p seconds=5 -->$0.28<!-- prices:end --> |
| [Seedance: extend a clip](example_workflows/loopling-extend-a-clip.json) | Make a clip, then continue it. | 5 s at 480p, then 5 s more | <!-- prices:start cost model=seedance-2.0-fast resolution=480p seconds=5 -->$0.19<!-- prices:end --> + <!-- prices:start cost model=seedance-2.0-fast resolution=480p seconds=5 -->$0.19<!-- prices:end --> |
| [Seedance 2.5: draft, then 1080p](example_workflows/loopling-draft-then-1080p.json) | A cheap 480p draft, promoted when you like the take. | a 5 s draft; the 1080p render starts muted | <!-- prices:start cost model=seedance-2.5 resolution=480p seconds=5 -->$0.39<!-- prices:end --> |

Every workflow opens at a short, small first run. **First run** is what one press of Run costs, worked out from [`/v1/models`](https://loopling.ai/v1/models) by the same daily script as the tables above. An edit bills its source's seconds plus the result's, at the with-reference rate; an extension bills its new seconds alone ([the rule](https://loopling.ai/developers/docs/create-video-generation)).

At full size, the Kling take at 45 s and 1080p costs <!-- prices:start cost model=kling-4.5 resolution=1080p seconds=45 -->$6.30<!-- prices:end -->; unmuting the promote node renders the 5 s draft again at 1080p for <!-- prices:start cost model=seedance-2.5 resolution=1080p seconds=5 -->$2.08<!-- prices:end -->.

<a href="example_workflows/loopling-kling-one-long-take.json"><img src="docs/kling-one-long-take.png" width="49%" alt="The Kling 4.5 one-long-take workflow open in ComfyUI"></a> <a href="example_workflows/loopling-muse-from-reference-images.json"><img src="docs/muse-from-reference-images.png" width="49%" alt="The Muse Video 2 reference-images workflow open in ComfyUI"></a>
<a href="example_workflows/loopling-happywan-edit-in-words.json"><img src="docs/happywan-edit-in-words.png" width="49%" alt="The HappyWan edit workflow open in ComfyUI"></a> <a href="example_workflows/loopling-magi-2-text-to-video.json"><img src="docs/magi-2-text-to-video.png" width="49%" alt="The MAGI-2 text-to-video workflow open in ComfyUI"></a>

## Inputs are links

The API takes images, videos and audio as public `http(s)` links: `first_frame_url`, `last_frame_url`, and one link per line in `reference_image_urls`, `reference_video_urls` and `reference_audio_urls`. Images may be JPEG, PNG, WebP, BMP, TIFF, GIF or HEIC. Frames and reference lists don't mix in one request.

## When something goes wrong

The node stops with one sentence saying what to do:

| What you see | Why |
| --- | --- |
| *kling-4.5 takes no references: clear the reference lists…* | The model does not take what the node was given. Nothing was sent. |
| *loopling refused the API key* | The key is missing, mistyped or revoked. |
| *Not enough balance for this clip* | The balance (or the key's own spending limit) can't cover it. The sentence says how much it needs. |
| *The model's content check refused this request* | The model's own check refused the prompt or an input, and names which when it can. Nothing is charged. |
| *The field "duration" needs fixing* | The API refused a value; the sentence gives what it takes. |
| *The model is busy or unavailable right now* | Nothing is charged; try again in a few minutes. |
| *Could not reach loopling*, *No clip after 1800 s*, *Could not download the clip* | The clip may be rendering. Run the same inputs again, with ComfyUI still open: the node goes on with that clip, and it isn't ordered or charged twice. |

## Developing

The tests need no network. They hold the request bodies, each model's checks and the error sentences:

```bash
python3 -m unittest discover -s tests
```

The nodes read no environment variable. They call the API at `loopling.ai` and download a finished clip from the signed link the API returns; `loopling_client.py` holds every network call. The model list falls back to `models.snapshot.json` when the catalog does not answer in four seconds.

## Clips from Claude Code, Codex and Cursor

With no graph and no API key: add our MCP server, sign in with your browser, and ask for a clip in the chat, from words or from your own picture. It needs one top-up, from $10.

Claude Code: run this in a terminal, then type `/mcp` in Claude Code, pick loopling and sign in.

```bash
claude mcp add --transport http --scope user loopling https://loopling.ai/mcp
```

Codex: run this in a terminal, then sign in on the page it opens.

```bash
codex mcp add loopling --url https://loopling.ai/mcp
```

Which models it has, and how to add it to Cursor, Gemini CLI or Claude's chat: [video generation MCP server](https://github.com/loopling-ai/video-generation-mcp).

## The same models by REST

<!-- prices:start siblings self=none omit=node -->
| Model | `model` | From, per second | Length | Code |
| --- | --- | ---: | --- | --- |
| Wan 3.0 | `wan-3.0` | $0.0770 at 720p | 4–15 s | [Model page](https://loopling.ai/developers/models/wan-3.0) |
| MAGI-2.5 | `magi-2.5` | $0.0770 at 1080p | 4–30 s | [Model page](https://loopling.ai/developers/models/magi-2.5) |
| PixVerse V7 | `pixverse-v7` | $0.0270 at 480p | 4–60 s | [pixverse-v7-api](https://github.com/loopling-ai/pixverse-v7-api) |
| Gemini Omni 1.2 Flash | `omni-1.2-flash` | $0.0535 at 720p | 3–15 s | [Model page](https://loopling.ai/developers/models/omni-1.2-flash) |
| Seedance 2.6 | `seedance-2.6` | $0.1690 at 720p | 4–30 s | [seedance-2.6-api](https://github.com/loopling-ai/seedance-2.6-api) |
| Seedance 2.6 Flash | `seedance-2.6-flash` | $0.0384 at 480p | 4–30 s | [seedance-2.6-api](https://github.com/loopling-ai/seedance-2.6-api) |
| Muse Video 2 | `muse-video-2` | $0.0616 at 720p | 4–30 s | [muse-video-2-api](https://github.com/loopling-ai/muse-video-2-api) |
| Kling 4.5 | `kling-4.5` | $0.0295 at 480p | 3–45 s | [kling-4.5-api](https://github.com/loopling-ai/kling-4.5-api) |
| Kling 4.0 | `kling-4.0` | $0.0905 at 720p | 4–30 s | [kling-4.0-api](https://github.com/loopling-ai/kling-4.0-api) |
| Seedance 2.0 Mini | `seedance-2.0-mini` | $0.0270 at 480p | 4–15 s | [seedance-2.0-api](https://github.com/loopling-ai/seedance-2.0-api) |
| HappyWan | `happywan` | $0.0385 at 480p | 2–45 s | [happywan-api](https://github.com/loopling-ai/happywan-api) |
| MAGI-2 | `magi-2` | $0.0616 at 1080p | 4–30 s | [magi-2-api](https://github.com/loopling-ai/magi-2-api) |
| Seedance 2.5 Flash | `seedance-2.5-flash` | $0.0517 at 480p | 4–30 s | [seedance-2.5-api](https://github.com/loopling-ai/seedance-2.5-api) |
| Seedance 2.5 | `seedance-2.5` | $0.0775 at 480p | 4–30 s | [seedance-2.5-api](https://github.com/loopling-ai/seedance-2.5-api) |
| Seedance 2.0 | `seedance-2.0` | $0.0541 at 480p | 4–15 s | [seedance-2.0-api](https://github.com/loopling-ai/seedance-2.0-api) |
| Seedance 2.0 Fast | `seedance-2.0-fast` | $0.0375 at 480p | 4–15 s | [seedance-2.0-api](https://github.com/loopling-ai/seedance-2.0-api) |

The finished film from your script or a brief, on the same key: [loopling 1.1](https://github.com/loopling-ai/ai-film-generator-api). From [`/v1/models`](https://loopling.ai/v1/models), read on January 1, 2027.
<!-- prices:end -->

Images on the same key, by REST: Google's Nano Banana 3, from a prompt or up to 14 images of yours, at 1K, 2K or 4K: [nano-banana-3-api](https://github.com/loopling-ai/nano-banana-3-api).

MIT licensed. loopling is an independent API provider, not affiliated with the models' makers.
