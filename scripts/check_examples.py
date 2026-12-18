#!/usr/bin/env python3
"""Prove that every example parses: the files in the repository and the code blocks in its Markdown.

    python3 scripts/check_examples.py [README.md ...]

Nothing here calls the API or needs a key. It checks that
  - every tracked *.py compiles, every *.mjs passes `node --check`, every *.sh passes `bash -n`
    (and `shellcheck` at warning level, when it is installed);
  - every fenced block in the Markdown files does too: python, bash / sh, javascript / js and json.

Standard library only. Exits non-zero and names each block or file that does not parse.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

FENCE = re.compile(r"^```([A-Za-z0-9_+-]*)[ \t]*\n(.*?)^```[ \t]*$", re.S | re.M)
SKIP_DIRS = {".git", "node_modules", ".venv", "__pycache__"}


def tracked(suffix: str) -> list[str]:
    found = []
    for root, dirs, files in os.walk("."):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        found += [os.path.join(root, f) for f in files if f.endswith(suffix)]
    return sorted(found)


def run(cmd: list[str]) -> str:
    """'' when the command passes, else what it printed."""
    done = subprocess.run(cmd, capture_output=True, text=True)
    return "" if done.returncode == 0 else (done.stderr or done.stdout).strip()


def check_python(source: str, name: str) -> str:
    try:
        compile(source, name, "exec")
    except SyntaxError as err:
        return f"line {err.lineno}: {err.msg}"
    return ""


def check_with(tool: list[str], source: str, suffix: str) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8") as f:
        f.write(source)
    try:
        return run([*tool, f.name]).replace(f.name, "block")
    finally:
        os.unlink(f.name)


def check_block(lang: str, source: str, name: str) -> str | None:
    """'' when it parses, the reason when it does not, None when the language is not checked."""
    if lang in ("python", "py"):
        return check_python(source, name)
    if lang in ("bash", "sh", "shell"):
        return check_with(["bash", "-n"], source, ".sh")
    if lang in ("javascript", "js", "mjs"):
        return check_with(["node", "--check"], source, ".mjs")
    if lang == "json":
        try:
            json.loads(source)
        except ValueError as err:
            return str(err)
        return ""
    return None


def main(argv: list[str]) -> int:
    failures: list[str] = []
    checked = 0

    for path in tracked(".py"):
        with open(path, encoding="utf-8") as f:
            why = check_python(f.read(), path)
        checked += 1
        if why:
            failures.append(f"{path}: {why}")
    for path in tracked(".mjs"):
        why = run(["node", "--check", path])
        checked += 1
        if why:
            failures.append(f"{path}: {why}")
    for path in tracked(".sh"):
        why = run(["bash", "-n", path])
        if not why and shutil.which("shellcheck"):
            why = run(["shellcheck", "--severity=warning", path])
        checked += 1
        if why:
            failures.append(f"{path}: {why}")
    for path in tracked(".json"):
        with open(path, encoding="utf-8") as f:
            try:
                json.load(f)
            except ValueError as err:
                failures.append(f"{path}: {err}")
        checked += 1

    for path in argv or ["README.md"]:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        for n, match in enumerate(FENCE.finditer(text), 1):
            lang, source = match.group(1).lower(), match.group(2)
            line = text.count("\n", 0, match.start()) + 1
            why = check_block(lang, source, f"{path}:{line}")
            if why is None:
                continue
            checked += 1
            if why:
                failures.append(f"{path}:{line} ({lang} block {n}): {why}")

    for failure in failures:
        print(f"DOES NOT PARSE  {failure}", file=sys.stderr)
    print(f"{checked} files and blocks checked, {len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
