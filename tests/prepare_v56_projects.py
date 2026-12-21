"""Prepare two fresh, verified local copies of a v56 starter project."""

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path, PurePosixPath, PureWindowsPath


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tests" / "fixtures" / "v56_projects"
MANIFEST = ROOT / "tests" / "v56_project_manifest.json"
ADMIN = "cross-repo-development-direct"


def load_manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def canonical_bytes(source):
    # All starter files are text. Keep the manifest stable with core.autocrlf.
    return source.read_bytes().replace(b"\r\n", b"\n")


def is_linked(source):
    current = source
    while current != SOURCE.parent:
        if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
            return True
        current = current.parent
    return False


def verified_files(project_id):
    entries = load_manifest()[project_id]
    for name, digest in entries.items():
        parts = PurePosixPath(name).parts
        if (not parts or name.startswith("/") or "\\" in name or PureWindowsPath(name).drive
                or any(part in ("", ".", "..") for part in name.split("/"))):
            raise ValueError(f"unsafe manifest path: {name}")
        source = SOURCE / project_id / name
        if is_linked(source) or not source.is_file():
            raise FileNotFoundError(f"starter file missing or linked: {source}")
        content = canonical_bytes(source)
        if hashlib.sha256(content).hexdigest() != digest:
            raise ValueError(f"starter file changed: {source}")
        yield name, content


def seed_git(directory):
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update({"GIT_CONFIG_GLOBAL": os.devnull,
           "GIT_CONFIG_SYSTEM": os.devnull,
           "GIT_AUTHOR_DATE": "2000-01-01T00:00:00+00:00",
           "GIT_COMMITTER_DATE": "2000-01-01T00:00:00+00:00"})
    with tempfile.TemporaryDirectory() as template:
        subprocess.run(["git", "-c", "init.defaultBranch=main", "init",
                        f"--template={template}", str(directory)], check=True,
                       stdout=subprocess.DEVNULL, env=env)
    for key, value in (("user.name", "Local Fixture"),
                       ("user.email", "fixture@example.invalid"),
                       ("core.hooksPath", os.devnull)):
        subprocess.run(["git", "-C", str(directory), "config", "--local", key, value],
                       check=True, stdout=subprocess.DEVNULL, env=env)
    subprocess.run(["git", "-C", str(directory), "add", "--all"], check=True,
                   stdout=subprocess.DEVNULL, env=env)
    subprocess.run(["git", "-C", str(directory), "commit", "-m", "Seed local starter"],
                   check=True, stdout=subprocess.DEVNULL, env=env)


def prepare(project_id, destinations):
    if len(destinations) != 2 or any(path.is_symlink() for path in destinations):
        raise ValueError("provide two fresh, distinct destinations")
    resolved = [path.resolve() for path in destinations]
    if resolved[0] == resolved[1] or resolved[0] in resolved[1].parents or resolved[1] in resolved[0].parents:
        raise ValueError("destinations overlap")
    if any(path.exists() or path == ROOT or ROOT in path.parents for path in resolved):
        raise FileExistsError("destinations must be absent and outside the repository")
    # Validate every source before reserving either output directory.
    files = list(verified_files(project_id))
    for destination in resolved:
        destination.parent.mkdir(parents=True, exist_ok=True)
        os.mkdir(destination)
    for destination in resolved:
        for name, content in files:
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as output:
                output.write(content)
        if project_id == ADMIN:
            seed_git(destination / "api")
            seed_git(destination / "admin")
    expected = load_manifest()[project_id]
    for destination in resolved:
        for name, digest in expected.items():
            if hashlib.sha256((destination / name).read_bytes()).hexdigest() != digest:
                raise RuntimeError(f"prepared copy differs from manifest: {destination / name}")
    return {"project": project_id, "first": str(resolved[0]), "second": str(resolved[1]),
            "source_sha256": hashlib.sha256(json.dumps(load_manifest()[project_id], sort_keys=True).encode()).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_id", choices=sorted(load_manifest()))
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    args = parser.parse_args()
    print(json.dumps(prepare(args.project_id, [args.first, args.second]), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
