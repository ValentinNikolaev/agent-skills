"""Regenerate an immutable commit in scratch and reject any changed output."""

from __future__ import annotations

import io
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path


def check(revision: str) -> None:
    if subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() != revision:
        raise ValueError("Checkout does not match triggering commit")
    archive = subprocess.check_output(["git", "archive", "--format=tar", revision])
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
            bundle.extractall(root, filter="data")
        original = {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}
        subprocess.run(
            [sys.executable, "-B", "scripts/generate_skill_wrappers.py", "--clean", "--no-version-bump"],
            cwd=root, check=True,
        )
        subprocess.run(
            [sys.executable, "-B", "scripts/generate_skill_wrappers.py", "--check", "--clean", "--strict-links"],
            cwd=root, check=True,
        )
        regenerated = {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}
        if regenerated != original:
            changed = sorted(set(original) ^ set(regenerated) | {
                path for path in original.keys() & regenerated.keys()
                if original[path] != regenerated[path]
            })
            raise ValueError(f"Generation changes committed content: {changed[:10]}")


if __name__ == "__main__":
    try:
        check(sys.argv[1])
    except (ValueError, IndexError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
