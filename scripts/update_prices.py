#!/usr/bin/env python3
"""Rewrite the price tables in Markdown files from loopling's public model catalog.

    python3 scripts/update_prices.py README.md [more.md ...]

Reads https://loopling.ai/v1/models (no key needed) and rewrites every block between
`<!-- prices:start KIND key=value ... -->` and `<!-- prices:end -->`. Text outside the
markers is never touched. A file is written only when a figure changed; the date in a
block moves only then, so a second run with the same catalog changes nothing.

Kinds:
  table     models=M [rate=with_video]   Price per second by resolution, with each model's length
                                     (with_video: per billed second of a clip made with a reference video).
  tiers     models=M [rate=with_video]   One row a model and resolution: its price per second at each volume tier.
  ladder    model=id seconds=5,10,... What a clip of each length costs, by resolution, each rounded up to the cent.
  money     models=M usd=N           The whole seconds N dollars buy, one row a model, by resolution, pay as you go.
  volume    model=id                 Volume tiers for one model, by resolution.
  line      model=id [rate=with_video]   One sentence: the model's pay-as-you-go price per second
                                     (with_video: of a clip made with a reference video).
  clip5     model=id                 One sentence: what a 5-second clip costs, by resolution.
  clip      model=id seconds=N       What one N-second clip costs at each resolution, each rounded up to the cent once.
  rate      model=id resolution=R    The model's pay-as-you-go price per second at one resolution.
  sizes     model=id                 The resolutions the model renders, in words: `720p and 1080p`.
  below     model=id [tier=T]        How far below the maker's list a tier is: `23%` (T: standard, volume_5k, volume_20k).
  buys      model=id usd=N           The whole seconds N dollars buy at each resolution, pay as you go.
  cost      model=id resolution=R seconds=N [rate=with_video] [clips=K]
                                     What one clip of N billed seconds costs, rounded up to the cent
                                     (clips=K: K such clips, each rounded up on its own, as they are billed).
  siblings  self=id | prefix-* | none [omit=node,film]
                                     Every other model on the same key, with where its code lives.
  limits    models=M                 What each model takes: resolutions, seconds, frames, references, tasks, sound.
  chars     model=id [with=task]     The longest prompt the model takes, in characters (with=task: beside an
                                     edit or an extend, where the model has those).

M is `all`, or ids and `prefix-*` patterns with commas between them, in the catalog's order for a pattern.

A model the catalog adds appears in every block whose `models` matches it and every `siblings` block on the
next run, with no edit here: it links its model page until REPO_OF names a repository for it.

Standard library only. Exits non-zero, writing nothing, when the catalog cannot be read
or lacks a model a block names.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import json
import math
import re
import sys
import urllib.request

CATALOG_URL = "https://loopling.ai/v1/models"
USER_AGENT = "loopling-price-tables/1.0 (GitHub Actions; +https://github.com/loopling-ai)"
RES_ORDER = ["480p", "720p", "1080p", "2k", "4k"]
BLOCK = re.compile(r"<!-- prices:start ([^>]*?) -->(.*?)<!-- prices:end -->", re.S)
DATE_IN_BLOCK = re.compile(r"read on ([A-Z][a-z]+ \d{1,2}, \d{4})")


class CatalogError(RuntimeError):
    pass


def fetch_catalog(url: str = CATALOG_URL) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def models_by_id(catalog: dict) -> dict:
    data = catalog.get("data") if isinstance(catalog, dict) else None
    if not isinstance(data, list) or not data:
        raise CatalogError("the catalog has no models")
    out = {}
    for m in data:
        if m.get("type", "video") != "video":
            continue  # An image model (nano-banana-3) is priced per image, in its own repository's tables.
        prices = (m.get("pricing") or {}).get("usd_payg_per_second") or {}
        if not prices or not all(isinstance(v, (int, float)) and v > 0 for v in prices.values()):
            raise CatalogError(f"{m.get('id')}: no usable price per second")
        out[m["id"]] = m
    return out


def usd(value: float, places: int = 4) -> str:
    return f"${value:,.{places}f}"


def res_label(res: str) -> str:
    return res.upper() if res in ("2k", "4k") else res


def human_date(day: dt.date) -> str:
    return f"{day.strftime('%B')} {day.day}, {day.year}"


def joined(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def resolutions(model: dict) -> list[str]:
    prices = model["pricing"]["usd_payg_per_second"]
    return [r for r in RES_ORDER if r in prices]


def source_line(day: str) -> str:
    return f"From [`/v1/models`]({CATALOG_URL}), read on {day}."


def rate_key(rate: str) -> str:
    if rate not in ("", "with_video"):
        raise CatalogError(f"unknown rate {rate!r}")
    return "usd_payg_per_second_with_video" if rate else "usd_payg_per_second"


def render_table(models: list[dict], day: str, rate: str = "") -> str:
    key = rate_key(rate)
    models = [m for m in models if m["pricing"].get(key)]
    if not models:
        raise CatalogError(f"no model with a price {rate or 'per second'}")
    cols = [r for r in RES_ORDER if any(r in m["pricing"][key] for m in models)]
    head = "| Model | `model` | " + " | ".join(res_label(r) for r in cols) + " | Length |"
    rule = "| --- | --- | " + " | ".join("---:" for _ in cols) + " | --- |"
    rows = []
    for m in models:
        prices = m["pricing"][key]
        cells = [usd(prices[r]) if r in prices else "–" for r in cols]
        d = (m.get("constraints") or {}).get("duration_seconds") or {}
        length = f"{d['min']}–{d['max']} s" if "min" in d and "max" in d else "–"
        rows.append(f"| {m.get('label', m['id'])} | `{m['id']}` | " + " | ".join(cells) + f" | {length} |")
    what = "US dollars per billed second with a reference video" if rate else "US dollars per second of video"
    note = f"{what}, pay as you go, audio included. " + source_line(day)
    return "\n".join([head, rule, *rows, "", note])


def tier_words(start: float) -> str:
    return "Pay as you go" if not start else f"From ${start:,.0f}"


def render_tiers(models: list[dict], day: str, rate: str = "") -> str:
    """One row a model and resolution, one column a volume tier. Every model must have the same tiers."""
    key = rate_key(rate)
    starts = [t.get("from_usd_topups_30d", 0) for t in models[0]["pricing"].get("volume_tiers") or []]
    if not starts:
        raise CatalogError(f"{models[0]['id']}: no volume tiers")
    rows = []
    for m in models:
        tiers = m["pricing"].get("volume_tiers") or []
        if [t.get("from_usd_topups_30d", 0) for t in tiers] != starts:
            raise CatalogError(f"{m['id']}: its volume tiers are not the others'")
        for r in resolutions(m):
            cells = [usd(t[key][r]) if r in (t.get(key) or {}) else "–" for t in tiers]
            rows.append(f"| {m.get('label', m['id'])} | {res_label(r)} | " + " | ".join(cells) + " |")
    what = "US dollars per billed second with a reference video" if rate else "US dollars per second of video"
    return "\n".join([
        "| Model | Resolution | " + " | ".join(tier_words(s) for s in starts) + " |",
        "| --- | --- | " + " | ".join("---:" for _ in starts) + " |",
        *rows, "",
        f"{what}, by what the account paid in top-ups in the last 30 days. " + source_line(day),
    ])


def render_ladder(model: dict, seconds: str, day: str) -> str:
    """One row a length: what a clip that long costs at each resolution the model renders, pay as you go."""
    lengths = seconds.split(",")
    d = (model.get("constraints") or {}).get("duration_seconds") or {}
    for s in lengths:
        if not s.isdigit() or not d.get("min", 1) <= int(s) <= d.get("max", 10**6):
            raise CatalogError(f"{model['id']}: no clip of {s!r} seconds")
    cols = resolutions(model)
    return "\n".join([
        "| Clip | " + " | ".join(res_label(r) for r in cols) + " |",
        "| --- | " + " | ".join("---:" for _ in cols) + " |",
        *[f"| {s} s | " + " | ".join(render_cost(model, r, s) for r in cols) + " |" for s in lengths], "",
        f"{model.get('label', model['id'])}, pay as you go, audio included. " + source_line(day),
    ])


def render_money(models: list[dict], dollars: str, day: str) -> str:
    cols = [r for r in RES_ORDER if any(r in m["pricing"]["usd_payg_per_second"] for m in models)]
    rows = []
    for m in models:
        prices = m["pricing"]["usd_payg_per_second"]
        cells = [f"{math.floor(round(float(dollars) / prices[r], 6)):,} s" if r in prices else "–" for r in cols]
        rows.append(f"| {m.get('label', m['id'])} | " + " | ".join(cells) + " |")
    return "\n".join([
        "| Model | " + " | ".join(res_label(r) for r in cols) + " |",
        "| --- | " + " | ".join("---:" for _ in cols) + " |",
        *rows, "",
        f"Whole seconds of video ${float(dollars):,.0f} buys, pay as you go. " + source_line(day),
    ])


# What a model's "below" percentage is measured against, where it is not the maker's list price. The catalog's
# `list_multiplier` does not say, so it is kept here: Kling's own API price for Kling 4.5 is a limited-time one
# (https://kling.ai/dev/model-release/kling-4-5-preview, read 2026-12-16). Remove the entry when that offer ends.
BELOW_HEAD = {"kling-4.5": "Below Kling's limited-time price"}


def render_volume(model: dict, day: str) -> str:
    tiers = model["pricing"].get("volume_tiers") or []
    if not tiers:
        raise CatalogError(f"{model['id']}: no volume tiers")
    cols = resolutions(model)
    head = f"| Paid top-ups in the last 30 days | {BELOW_HEAD.get(model['id'], 'Below list')} | " + " | ".join(res_label(r) for r in cols) + " |"
    rule = "| --- | ---: | " + " | ".join("---:" for _ in cols) + " |"
    rows = []
    for t in tiers:
        start = t.get("from_usd_topups_30d", 0)
        who = "Pay as you go" if not start else f"From ${start:,.0f}"
        mult = t.get("list_multiplier")
        below = f"{round((1 - mult) * 100)}%" if isinstance(mult, (int, float)) else "–"
        prices = t.get("usd_payg_per_second") or {}
        rows.append(f"| {who} | {below} | " + " | ".join(usd(prices[r]) if r in prices else "–" for r in cols) + " |")
    note = model["pricing"].get("volume_tiers_note", "").strip()
    tail = f"{model.get('label', model['id'])}, US dollars per second. {note} {source_line(day)}".replace("  ", " ")
    return "\n".join([head, rule, *rows, "", tail])


def render_line(model: dict, rate: str = "") -> str:
    """The pay-as-you-go price in one sentence; `rate=with_video`, the price of a clip made with a reference video."""
    if rate not in ("", "with_video"):
        raise CatalogError(f"unknown rate {rate!r}")
    prices = model["pricing"].get("usd_payg_per_second_with_video" if rate else "usd_payg_per_second") or {}
    if not prices:
        raise CatalogError(f"{model['id']}: no price {rate or 'per second'}")
    parts = [f"{usd(prices[r])} a second at {res_label(r)}" if i == 0 else f"{usd(prices[r])} at {res_label(r)}"
             for i, r in enumerate(r for r in RES_ORDER if r in prices)]
    return joined(parts)


def render_clip5(model: dict) -> str:
    clips = model["pricing"].get("ink_per_5_second_clip") or {}
    if not clips:
        raise CatalogError(f"{model['id']}: no 5-second clip price")
    return joined([f"{usd(clips[r] / 100, 2)} at {res_label(r)}" for r in RES_ORDER if r in clips])


def render_clip(model: dict, seconds: str) -> str:
    """What one clip of `seconds` costs at every resolution the model renders, pay as you go: `$0.98 at 720p and …`."""
    return joined([f"{render_cost(model, r, seconds)} at {res_label(r)}" for r in resolutions(model)])


def render_rate(model: dict, resolution: str) -> str:
    prices = model["pricing"]["usd_payg_per_second"]
    if resolution not in prices:
        raise CatalogError(f"{model['id']}: no price per second at {resolution}")
    return usd(prices[resolution])


def render_sizes(model: dict) -> str:
    return joined([res_label(r) for r in resolutions(model)])


def render_below(model: dict, tier: str = "standard") -> str:
    """How far below the maker's list one tier's price is, as the catalog's `list_multiplier` says it."""
    mult = next((t.get("list_multiplier") for t in model["pricing"].get("volume_tiers") or [] if t.get("tier") == tier), None)
    if not isinstance(mult, (int, float)) or not 0 < mult < 1:
        raise CatalogError(f"{model['id']}: no list_multiplier for tier {tier!r}")
    return f"{round((1 - mult) * 100)}%"


def render_buys(model: dict, dollars: str) -> str:
    """The whole seconds `dollars` buy at every resolution, pay as you go: `366 seconds at 480p, 182 at 720p`."""
    prices = model["pricing"]["usd_payg_per_second"]
    parts = [f"{math.floor(round(float(dollars) / prices[r], 6)):,}" + (" seconds" if i == 0 else "") + f" at {res_label(r)}"
             for i, r in enumerate(resolutions(model))]
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " or " + parts[-1]


def render_cost(model: dict, resolution: str, seconds: str, rate: str = "", clips: str = "1") -> str:
    """What one clip costs: the price per second times its billed seconds, rounded up to the cent once.
    With `clips`, that many clips of the same length: each is a call of its own, so each is rounded up alone."""
    if not clips.isdigit() or int(clips) < 1:
        raise CatalogError(f"clips must be a whole number from 1, got {clips!r}")
    if rate not in ("", "with_video"):
        raise CatalogError(f"unknown rate {rate!r}")
    prices = model["pricing"].get("usd_payg_per_second_with_video" if rate else "usd_payg_per_second") or {}
    if resolution not in prices:
        raise CatalogError(f"{model['id']}: no price {rate or 'per second'} at {resolution}")
    cents = math.ceil(round(prices[resolution] * float(seconds) * 100, 6))
    return usd(int(clips) * cents / 100, 2)


ORG = "https://github.com/loopling-ai"
MODEL_PAGE = "https://loopling.ai/developers/models"
# Where a model's examples live. The catalog does not say, so it is kept here; the first pattern that matches wins.
# A model with no entry links its model page, so a new one is listed the day the catalog lists it.
REPO_OF = (
    ("seedance-2.6*", "seedance-2.6-api"),
    ("seedance-2.0*", "seedance-2.0-api"),
    ("seedance-*", "seedance-2.5-api"),
    ("kling-4.5", "kling-4.5-api"),
    ("kling-4.0", "kling-4.0-api"),
    ("pixverse-v7", "pixverse-v7-api"),
    ("muse-video-2", "muse-video-2-api"),
    ("happywan", "happywan-api"),
    ("magi-2", "magi-2-api"),
)
NODE_REPO = "comfyui-loopling-video"
FILM_REPO = "ai-film-generator-api"


def code_link(model_id: str) -> str:
    for pattern, repo in REPO_OF:
        if fnmatch.fnmatchcase(model_id, pattern):
            return f"[{repo}]({ORG}/{repo})"
    return f"[Model page]({MODEL_PAGE}/{model_id})"


def length_of(model: dict) -> str:
    d = (model.get("constraints") or {}).get("duration_seconds") or {}
    return f"{d['min']}–{d['max']} s" if "min" in d and "max" in d else "–"


def render_siblings(models: list[dict], own: str, day: str, omit: str = "") -> str:
    """Every model the key also reaches, but the repository's own (`own`: an id, a `prefix-*`, or `none`).

    `omit=node`, `omit=film` or both drop the closing line that points at this repository itself."""
    left_out = set(filter(None, omit.split(",")))
    if left_out - {"node", "film"}:
        raise CatalogError(f"unknown omit {omit!r}")
    others = [m for m in models if own == "none" or not fnmatch.fnmatchcase(m["id"], own)]
    if not others:
        raise CatalogError(f"no model beside {own!r}")
    rows = []
    for m in others:
        prices = m["pricing"]["usd_payg_per_second"]
        lowest = resolutions(m)[0]
        rows.append(f"| {m.get('label', m['id'])} | `{m['id']}` | {usd(prices[lowest])} at {res_label(lowest)} | {length_of(m)} | {code_link(m['id'])} |")
    tail = []
    if "node" not in left_out:
        tail.append(f"All of them as ComfyUI nodes: [{NODE_REPO}]({ORG}/{NODE_REPO}).")
    if "film" not in left_out:
        tail.append(f"The finished film from your script or a brief, on the same key: [loopling 1.1]({ORG}/{FILM_REPO}).")
    tail.append(source_line(day))
    return "\n".join([
        "| Model | `model` | From, per second | Length | Code |",
        "| --- | --- | ---: | --- | --- |",
        *rows,
        "",
        " ".join(tail),
    ])


TASK_WORDS = {"generate": "new clip", "extend": "extend", "edit": "edit"}


def render_limits(models: list[dict]) -> str:
    """What each model takes, from the catalog's `constraints` and `tasks`. No price, so no date."""
    rows = []
    for m in models:
        c = m.get("constraints") or {}
        refs = c.get("references") or {}
        kinds = [f"{refs[k]} {word}" for k, word in (("images", "images"), ("videos", "videos"), ("audio", "audio")) if refs.get(k)]
        rows.append(
            f"| {m.get('label', m['id'])} | `{m['id']}` | "
            + ", ".join(res_label(r) for r in RES_ORDER if r in (c.get("resolutions") or [])) + " | "
            + length_of(m) + " | "
            + ("–" if not c.get("frames") else "first only" if c.get("last_frame") is False else "yes") + " | "
            + (", ".join(kinds) if kinds else "–") + " | "
            + ", ".join(TASK_WORDS.get(t, t) for t in (m.get("tasks") or [])) + " | "
            + ("always" if c.get("sound_always") else "on or off") + " |"
        )
    return "\n".join([
        "| Model | `model` | Resolutions | Length | Frames | References | Does | Sound |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
        *rows,
    ])


def render_chars(model: dict, beside: str = "") -> str:
    """The longest prompt a model takes, as the catalog's `constraints` say it. No price, so no date."""
    if beside not in ("", "task"):
        raise CatalogError(f"unknown with {beside!r}")
    key = "max_prompt_chars_with_task" if beside else "max_prompt_chars"
    limit = (model.get("constraints") or {}).get(key)
    if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
        raise CatalogError(f"{model['id']}: no {key}")
    return f"{limit:,}"


def parse_params(spec: str) -> tuple[str, dict]:
    kind, *rest = spec.split()
    return kind, dict(p.split("=", 1) for p in rest)


def render_block(spec: str, catalog: dict, day: str) -> str:
    kind, params = parse_params(spec)

    def one(model_id: str) -> dict:
        if model_id not in catalog:
            raise CatalogError(f"the catalog has no model {model_id!r}")
        return catalog[model_id]

    def many(spec_models: str) -> list[dict]:
        """`all`, ids, and `prefix-*` patterns; a pattern nothing matches is a mistake in the block."""
        if spec_models == "all":
            return list(catalog.values())
        found: dict[str, dict] = {}
        for part in spec_models.split(","):
            ids = fnmatch.filter(catalog, part) if "*" in part else [part]
            if not ids:
                raise CatalogError(f"the catalog has no model like {part!r}")
            for i in ids:
                found[i] = one(i)
        return list(found.values())

    if kind == "table":
        return render_table(many(params["models"]), day, params.get("rate", ""))
    if kind == "tiers":
        return render_tiers(many(params["models"]), day, params.get("rate", ""))
    if kind == "ladder":
        return render_ladder(one(params["model"]), params["seconds"], day)
    if kind == "money":
        return render_money(many(params["models"]), params["usd"], day)
    if kind == "volume":
        return render_volume(one(params["model"]), day)
    if kind == "line":
        return render_line(one(params["model"]), params.get("rate", ""))
    if kind == "clip5":
        return render_clip5(one(params["model"]))
    if kind == "clip":
        return render_clip(one(params["model"]), params["seconds"])
    if kind == "rate":
        return render_rate(one(params["model"]), params["resolution"])
    if kind == "sizes":
        return render_sizes(one(params["model"]))
    if kind == "below":
        return render_below(one(params["model"]), params.get("tier", "standard"))
    if kind == "buys":
        return render_buys(one(params["model"]), params["usd"])
    if kind == "cost":
        return render_cost(one(params["model"]), params["resolution"], params["seconds"], params.get("rate", ""), params.get("clips", "1"))
    if kind == "siblings":
        return render_siblings(list(catalog.values()), params["self"], day, params.get("omit", ""))
    if kind == "limits":
        return render_limits(many(params["models"]))
    if kind == "chars":
        return render_chars(one(params["model"]), params.get("with", ""))
    raise CatalogError(f"unknown block kind {kind!r}")


def rewrite(text: str, catalog: dict, day: str, keep_dates: bool) -> str:
    def sub(match: re.Match) -> str:
        spec, inner = match.group(1), match.group(2)
        when = day
        if keep_dates:
            found = DATE_IN_BLOCK.search(inner)
            when = found.group(1) if found else day
        body = render_block(spec, catalog, when)
        if inner.startswith("\n"):  # a block on its own lines
            body = f"\n{body}\n"
        return f"<!-- prices:start {spec} -->{body}<!-- prices:end -->"

    return BLOCK.sub(sub, text)


def update_file(path: str, catalog: dict, today: str) -> bool:
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if not BLOCK.search(text):
        print(f"{path}: no price blocks")
        return False
    # Same figures, old dates: nothing to write.
    if rewrite(text, catalog, today, keep_dates=True) == text:
        print(f"{path}: no figure changed")
        return False
    with open(path, "w", encoding="utf-8") as f:
        f.write(rewrite(text, catalog, today, keep_dates=False))
    print(f"{path}: prices rewritten, dated {today}")
    return True


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--catalog", help="read the catalog from this JSON file instead of the live URL")
    ap.add_argument("--date", help="the date to stamp, YYYY-MM-DD (default: today, UTC)")
    args = ap.parse_args(argv)
    try:
        if args.catalog:
            with open(args.catalog, encoding="utf-8") as f:
                raw = json.load(f)
        else:
            raw = fetch_catalog()
        catalog = models_by_id(raw)
        day = dt.date.fromisoformat(args.date) if args.date else dt.datetime.now(dt.timezone.utc).date()
        today = human_date(day)
        # Render every file before writing any, so a bad catalog leaves all of them as they were.
        for path in args.files:
            with open(path, encoding="utf-8") as f:
                rewrite(f.read(), catalog, today, keep_dates=False)
    except (OSError, ValueError, KeyError, CatalogError) as err:
        print(f"Price tables left as they were: {err}", file=sys.stderr)
        return 1
    for path in args.files:
        update_file(path, catalog, today)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
