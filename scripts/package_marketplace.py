"""Package a checked-out release for installation from an extracted directory."""

import argparse
import hashlib
import json
import tarfile
from pathlib import Path

from generate_skill_wrappers import combined_release_version


def package(repo: Path, output: Path, version: str) -> None:
    versions = [json.loads((repo / f".{client}-plugin/plugin.json").read_text(
        encoding="utf-8"))["version"] for client in ("claude", "codex")]
    if combined_release_version(*versions) != version:
        raise ValueError(f"{version} disagrees with the checked-out manifests")
    thematic = (repo / "agent-plugins/marketplace-layout.json").is_file()
    output.mkdir(exist_ok=True, parents=True)
    for client, index in (("claude", ".claude-plugin/marketplace.json"),
                          ("codex", ".agents/plugins/marketplace.json")):
        inputs = {name: name for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", index)
                  if thematic or (repo / name).is_file()}
        if thematic:
            inputs.update({"docs/marketplace-migration.md": "README.md", "plugins": "plugins",
                           "docs/github-pages-family-update.md": "docs/github-pages-family-update.md"})
        else:
            inputs.update({"README.md": "README.md", client: client,
                           f".{client}-plugin/plugin.json": f".{client}-plugin/plugin.json"})
        files = {}
        for source, dest in inputs.items():
            root = repo / source
            if root.is_dir():
                for path in root.rglob("*"):
                    if path.is_file():
                        files[(Path(dest) / path.relative_to(root)).as_posix()] = path
            else:
                files[dest] = root
        archive = output / f"agent-plugins-{client}-{version}.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            for name, file in sorted(files.items()):
                tar.add(file, arcname=name, recursive=False)
        with tarfile.open(archive) as tar:
            if set(tar.getnames()) != set(files):
                raise ValueError(f"Incomplete archive: {archive}")
            for name, file in files.items():
                with tar.extractfile(name) as packaged:
                    if hashlib.sha256(packaged.read()).digest() != hashlib.sha256(file.read_bytes()).digest():
                        raise ValueError(f"Archive content differs: {name}")
        print(f"{archive.name}: verified {len(files)} files")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    parser.add_argument("--output", type=Path, default=Path.cwd())
    args = parser.parse_args()
    package(Path.cwd(), args.output, args.version)
