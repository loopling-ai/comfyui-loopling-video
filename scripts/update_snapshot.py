#!/usr/bin/env python3
"""Refresh models.snapshot.json from loopling's public model catalog.

    python3 scripts/update_snapshot.py models.snapshot.json

Reads https://loopling.ai/v1/models (no key needed), checks it with the pack's own reader (loopling_models.py), and
writes it only when it lists at least one usable model and differs from the file. Standard library only. Exits
non-zero, writing nothing, when the catalog cannot be read or is not one.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import urllib.request
from pathlib import Path

CATALOG_URL = "https://loopling.ai/v1/models"
USER_AGENT = "loopling-price-tables/1.0 (GitHub Actions; +https://github.com/loopling-ai)"
PACK = Path(__file__).resolve().parents[1]


def reader():
    spec = importlib.util.spec_from_file_location("loopling_models", PACK / "loopling_models.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["loopling_models"] = module
    spec.loader.exec_module(module)
    return module


def main(argv: list[str]) -> int:
    target = Path(argv[0] if argv else PACK / "models.snapshot.json")
    try:
        req = urllib.request.Request(CATALOG_URL, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        models = reader().parse_catalog(raw)
    except (OSError, ValueError) as err:
        print(f"Snapshot left as it was: {err}", file=sys.stderr)
        return 1
    text = json.dumps(raw, indent=1, ensure_ascii=False, sort_keys=False) + "\n"
    if target.is_file() and target.read_text(encoding="utf-8") == text:
        print(f"{target.name}: unchanged, {len(models)} models")
        return 0
    target.write_text(text, encoding="utf-8")
    print(f"{target.name}: written, {len(models)} models")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
