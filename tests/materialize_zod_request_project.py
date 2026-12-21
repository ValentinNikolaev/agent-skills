"""Copy the pinned Zod exercise into two fresh, identical trial directories."""

import argparse
import hashlib
import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tests" / "fixtures" / "zod_request_project"
FILES = ("README.md", "package.json", "package-lock.json", "src/api.js", "test/api.test.js")


def manifest(directory: Path) -> dict[str, str]:
    return {name: hashlib.sha256((directory / name).read_bytes()).hexdigest()
            for name in FILES}


def materialize(destinations: list[Path]) -> dict[str, str]:
    if len(destinations) != 2:
        raise ValueError("provide two distinct destinations")
    if any(path.is_symlink() for path in destinations):
        raise FileExistsError("trial destination is a symlink")
    resolved = [path.resolve() for path in destinations]
    if resolved[0] == resolved[1]:
        raise ValueError("provide two distinct destinations")
    if any(path.exists() for path in resolved):
        raise FileExistsError("both trial destinations must be absent")
    if any(path == SOURCE or SOURCE in path.parents or path == ROOT or ROOT in path.parents
           for path in resolved):
        raise ValueError("trial destinations must be outside the repository")
    if resolved[0] in resolved[1].parents or resolved[1] in resolved[0].parents:
        raise ValueError("trial destinations must not contain each other")

    # Reserve both roots before copying. mkdir fails if a competing process
    # created a directory, file, or symlink after the preflight checks.
    for destination in resolved:
        destination.parent.mkdir(parents=True, exist_ok=True)
        os.mkdir(destination)
    for destination in resolved:
        for name in FILES:
            target = destination / name
            target.parent.mkdir(exist_ok=True)
            with (SOURCE / name).open("rb") as source, target.open("xb") as output:
                while chunk := source.read(1024 * 1024):
                    output.write(chunk)
    first, second = map(manifest, resolved)
    if first != second or first != manifest(SOURCE):
        raise RuntimeError("trial copies differ from the source")
    return first


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial_a", type=Path)
    parser.add_argument("trial_b", type=Path)
    args = parser.parse_args()
    hashes = materialize([args.trial_a, args.trial_b])
    print(json.dumps({"trial_a": str(args.trial_a.resolve()),
                      "trial_b": str(args.trial_b.resolve()), "sha256": hashes},
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
