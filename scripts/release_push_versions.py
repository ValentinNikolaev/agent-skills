"""Read committed plugin versions for an exact push range."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ZERO_SHA = "0" * 40


def git(*args: str) -> str:
    result = subprocess.run(["git", *args], capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"Unreadable Git revision or path: {' '.join(args)}")
    return result.stdout.strip()


def manifest(revision: str, platform: str) -> str:
    path = f".{platform}-plugin/plugin.json"
    try:
        data = json.loads(git("show", f"{revision}:{path}"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid manifest at {revision}:{path}") from exc
    version = data.get("version") if isinstance(data, dict) else None
    if not isinstance(version, str) or not version:
        raise ValueError(f"Missing version at {revision}:{path}")
    return version


def versions(before: str, current: str) -> dict[str, str]:
    if git("rev-parse", "HEAD") != current:
        raise ValueError("Checkout does not match triggering commit")
    if not before:
        raise ValueError("Missing push base revision")
    first_push = before == ZERO_SHA
    if not first_push:
        git("cat-file", "-e", f"{before}^{{commit}}")
    result = {}
    for platform in ("claude", "codex"):
        result[f"{platform}_previous"] = "none" if first_push else manifest(before, platform)
        result[f"{platform}_current"] = manifest(current, platform)
    return result


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        raise ValueError("Usage: release_push_versions.py BEFORE CURRENT OUTPUT")
    values = versions(argv[1], argv[2])
    Path(argv[3]).open("a", encoding="utf-8").write(
        "".join(f"{key}={value}\n" for key, value in values.items())
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except ValueError as exc:
        sys.exit(str(exc))
