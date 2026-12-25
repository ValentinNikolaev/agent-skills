"""Verify a prepared combined release and publish it from trusted workflow code.

The publisher never runs programs from the candidate revision. GitHub Actions
passes a downloaded artifact directory and the immutable source commit here.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import subprocess
import tarfile
import tempfile
from pathlib import Path

from build_release_notes import render_notes
from generate_skill_wrappers import combined_release_version
from package_marketplace import package


def command(*args: str, data: bytes | None = None) -> bytes:
    result = subprocess.run(args, input=data, capture_output=True)
    if result.returncode:
        raise ValueError(f"Command failed: {' '.join(args)}: {result.stderr.decode(errors='replace')}")
    return result.stdout


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def archive_members(path: Path) -> dict[str, str]:
    with tarfile.open(path) as bundle:
        result = {}
        for member in bundle:
            if not member.isfile() or member.name in result:
                raise ValueError(f"Invalid archive member: {member.name}")
            result[member.name] = hashlib.sha256(bundle.extractfile(member).read()).hexdigest()
        return result


def git(*args: str) -> str:
    return command("git", *args).decode().strip()


def gh(*args: str) -> dict:
    return json.loads(command("gh", "api", *args))


def gh_release(tag: str) -> dict | None:
    result = subprocess.run(["gh", "release", "view", tag, "--json",
                             "databaseId,name,body,isDraft,targetCommitish,assets"], capture_output=True)
    if result.returncode:
        if b"not found" in result.stderr.lower():
            return None
        raise ValueError(result.stderr.decode(errors="replace"))
    data = json.loads(result.stdout)
    return {"id": data["databaseId"], "title": data["name"], "body": data["body"],
            "draft": data["isDraft"], "target_commitish": data["targetCommitish"],
            "assets": data["assets"]}


def unpack_source(target: str, root: Path) -> None:
    archive = command("git", "archive", "--format=tar", target)
    with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
        bundle.extractall(root, filter="data")


def prepare(repo: Path, output: Path, target: str, run: str, attempt: str,
            workflow: str, before: str = "") -> None:
    if git("rev-parse", "HEAD") != target:
        raise ValueError("Candidate checkout differs from resolved target")
    versions = [json.loads((repo / f".{client}-plugin/plugin.json").read_text())["version"]
                for client in ("claude", "codex")]
    version = combined_release_version(*versions)
    output.mkdir(parents=True, exist_ok=True)
    package(repo, output, version)
    title, body = render_notes(version, target)
    notes = output / "release-notes.md"
    notes.write_text(body, encoding="utf-8", newline="\n")
    assets = {p.name: digest(p) for p in output.glob("*.tar.gz")}
    manifest = {"target": target, "version": version, "title": title, "workflow": workflow,
                "run": run, "attempt": attempt, "assets": assets,
                "notes_sha256": digest(notes)}
    if workflow == "automatic":
        manifest["before"] = before
    (output / "release-manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def verify(repo: Path, prepared: Path, target: str, run: str, attempt: str,
           workflow: str, before: str = "") -> dict:
    manifest = json.loads((prepared / "release-manifest.json").read_text(encoding="utf-8"))
    if any(manifest.get(key) != value for key, value in
           {"target": target, "run": run, "attempt": attempt, "workflow": workflow}.items()):
        raise ValueError("Release manifest provenance mismatch")
    if workflow == "automatic" and manifest.get("before") != before:
        raise ValueError("Push base provenance mismatch")
    if not re.fullmatch(r"[0-9a-f]{40}", target):
        raise ValueError("Target must be a full commit SHA")
    if git("rev-parse", f"{target}^{{commit}}") != target:
        raise ValueError("Target is not a commit")
    if command("git", "merge-base", "--is-ancestor", target, "origin/master") != b"":
        raise ValueError("Unexpected merge-base output")
    with tempfile.TemporaryDirectory() as name:
        source = Path(name) / "source"
        expected = Path(name) / "expected"
        source.mkdir()
        unpack_source(target, source)
        versions = [json.loads((source / f".{client}-plugin/plugin.json").read_text())["version"]
                    for client in ("claude", "codex")]
        version = combined_release_version(*versions)
        if version != manifest.get("version"):
            raise ValueError("Release version disagrees with source")
        package(source, expected, version)
        names = {f"agent-plugins-{client}-{version}.tar.gz" for client in ("claude", "codex")}
        if set(manifest.get("assets", {})) != names:
            raise ValueError("Unexpected release inventory")
        for asset in names:
            if digest(prepared / asset) != manifest["assets"][asset]:
                raise ValueError(f"Artifact changed in transit: {asset}")
            if archive_members(prepared / asset) != archive_members(expected / asset):
                raise ValueError(f"Archive inventory differs from source: {asset}")
        notes = prepared / "release-notes.md"
        if digest(notes) != manifest.get("notes_sha256"):
            raise ValueError("Release notes changed in transit")
        if (manifest.get("title"), notes.read_text(encoding="utf-8")) != render_notes(version, target):
            raise ValueError("Release notes differ from trusted generation")
    return manifest


def eligible(manifest: dict) -> None:
    """Re-evaluate the release decision without using candidate job outputs."""
    version = manifest["version"]
    current = tuple(map(int, version.split(".")))
    tag = f"v{version}"
    if gh_release(tag) is not None:
        return  # Idempotence is checked in publish, including assets and source.
    if manifest["workflow"] == "automatic":
        before = manifest.get("before")
        if not before or not re.fullmatch(r"[0-9a-f]{40}", before):
            raise ValueError("Missing immutable push base")
        if before == "0" * 40:
            return
        previous = json.loads(git("show", f"{before}:.claude-plugin/plugin.json"))["version"]
        previous_codex = json.loads(git("show", f"{before}:.codex-plugin/plugin.json"))["version"]
        old = tuple(map(int, combined_release_version(previous, previous_codex).split(".")))
        if current < old:
            raise ValueError("Push version regresses")
        if current[:2] == old[:2]:
            raise ValueError("Push changes only the patch component")
    else:
        existing = subprocess.run(["git", "rev-parse", f"refs/tags/{tag}^{{commit}}"], capture_output=True)
        if existing.returncode == 0:
            if existing.stdout.decode().strip() != manifest["target"]:
                raise ValueError("Tag points to another revision")
            return  # Matching orphan tag may be recovered after interruption.
        tags = git("tag", "--merged", manifest["target"], "--list", "v*", "agent-plugins-v*").splitlines()
        versions = []
        for name in tags:
            match = re.fullmatch(r"(?:agent-plugins-)?v(\d+)\.(\d+)\.(\d+)", name)
            if match:
                versions.append(tuple(map(int, match.groups())))
        if versions and current < max(versions):
            raise ValueError("Manual target version regresses")
        if versions and current[:2] == max(versions)[:2]:
            raise ValueError("Manual target changes only the patch component")


def publish(prepared: Path, manifest: dict) -> None:
    version = manifest["version"]
    tag = f"v{version}"
    target = manifest["target"]
    title = manifest["title"]
    # A release for a newer major/minor blocks delayed work, even after a
    # workflow run has been superseded. Both entry paths use this guard.
    releases = gh("repos/{owner}/{repo}/releases?per_page=100")
    current = tuple(map(int, version.split(".")))
    for release in releases:
        match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", release["tag_name"])
        if match and tuple(map(int, match.groups())) > current:
            raise ValueError(f"Newer release exists: {release['tag_name']}")
    eligible(manifest)
    existing_tag = subprocess.run(["git", "rev-parse", f"refs/tags/{tag}^{{commit}}"], capture_output=True)
    if existing_tag.returncode == 0 and existing_tag.stdout.decode().strip() != target:
        raise ValueError("Tag points to another revision")
    release = gh_release(tag)
    notes = (prepared / "release-notes.md").read_text(encoding="utf-8")
    prefix = notes + "\n<!-- release-provenance "

    def inspect(value: dict) -> dict:
        release_body = value.get("body") or ""
        try:
            recorded = json.loads(release_body.removeprefix(prefix).removesuffix(" -->\n"))
        except json.JSONDecodeError:
            recorded = None
        if not release_body.startswith(prefix) or not isinstance(recorded, dict) or any(
            recorded.get(key) != manifest[key] for key in ("target", "version", "notes_sha256")
        ):
            raise ValueError("Existing release provenance or notes conflict")
        if value.get("title") != title:
            raise ValueError("Release title conflicts with source")
        if value.get("target_commitish") != target:
            raise ValueError("Release target conflicts with source")
        if set(recorded.get("assets", {})) != set(manifest["assets"]):
            raise ValueError("Release asset inventory conflicts with source")
        if {a["name"] for a in value.get("assets", [])} - set(manifest["assets"]):
            raise ValueError("Release has unexpected assets")
        return recorded

    old_manifest = inspect(release) if release is not None else None
    if release is not None and not release["draft"] and existing_tag.returncode != 0:
        raise ValueError("Published release is missing its tag")
    if existing_tag.returncode != 0:
        try:
            command("gh", "api", "--method", "POST", "repos/{owner}/{repo}/git/refs",
                    "-f", f"ref=refs/tags/{tag}", "-f", f"sha={target}")
        except ValueError:
            # Another publisher may have won the create race. Check its result.
            pass
        command("git", "fetch", "origin", "--tags")
        if git("rev-parse", f"refs/tags/{tag}^{{commit}}") != target:
            raise ValueError("Tag creation raced with another revision")
    if release is None:
        marker = "\n<!-- release-provenance " + json.dumps(manifest, sort_keys=True) + " -->\n"
        (prepared / "publication-notes.md").write_text(notes + marker, encoding="utf-8")
        try:
            command("gh", "release", "create", tag, "--draft", "--target", target,
                    "--title", title, "--notes-file", str(prepared / "publication-notes.md"))
        except ValueError:
            if gh_release(tag) is None:
                raise
        release = gh_release(tag)
    if release is None:
        raise ValueError("Created release cannot be read back")
    old_manifest = inspect(release)
    if existing_tag.returncode == 0 and git("rev-parse", f"refs/tags/{tag}^{{commit}}") != target:
        raise ValueError("Release tag points to another revision")
    observed = {}
    for asset, expected in manifest["assets"].items():
        found = next((item for item in release.get("assets", []) if item["name"] == asset), None)
        if found:
            with tempfile.TemporaryDirectory() as name:
                downloaded = Path(name) / asset
                command("gh", "release", "download", tag, "--pattern", asset, "--dir", name)
                actual = digest(downloaded)
                if (not release["draft"] and actual != old_manifest["assets"][asset]) or archive_members(downloaded) != archive_members(prepared / asset):
                    raise ValueError(f"Existing asset conflicts: {asset}")
                observed[asset] = actual
        elif release.get("draft"):
            command("gh", "release", "upload", tag, str(prepared / asset))
            observed[asset] = expected
        else:
            raise ValueError(f"Published release lacks asset: {asset}")
    if release.get("draft"):
        updated = dict(manifest, assets=observed)
        (prepared / "publication-notes.md").write_text(
            notes + "\n<!-- release-provenance " + json.dumps(updated, sort_keys=True) + " -->\n",
            encoding="utf-8")
        command("gh", "release", "edit", tag, "--notes-file", str(prepared / "publication-notes.md"))
        command("gh", "release", "edit", tag, "--draft=false")
    command("git", "fetch", "origin", "--tags")
    completed = gh_release(tag)
    final_manifest = dict(manifest, assets=observed) if release["draft"] else old_manifest
    final_body = notes + "\n<!-- release-provenance " + json.dumps(final_manifest, sort_keys=True) + " -->\n"
    if completed is None or completed.get("draft") or completed.get("title") != title or completed.get("body") != final_body or {a["name"] for a in completed["assets"]} != set(manifest["assets"]) or git("rev-parse", f"refs/tags/{tag}^{{commit}}") != target:
        raise ValueError("Published release read-back failed")
    for asset, expected in final_manifest["assets"].items():
        with tempfile.TemporaryDirectory() as name:
            downloaded = Path(name) / asset
            command("gh", "release", "download", tag, "--pattern", asset, "--dir", name)
            if digest(downloaded) != expected:
                raise ValueError(f"Published asset read-back differs: {asset}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("prepare", "publish"))
    parser.add_argument("--target", required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--attempt", required=True)
    parser.add_argument("--workflow", required=True)
    parser.add_argument("--before", default="")
    parser.add_argument("--output", type=Path, default=Path("release-prepared"))
    args = parser.parse_args()
    if args.mode == "prepare":
        prepare(Path.cwd(), args.output, args.target, args.run, args.attempt, args.workflow, args.before)
    else:
        manifest = verify(Path.cwd(), args.output, args.target, args.run, args.attempt, args.workflow, args.before)
        (args.output / "publication-notes.md").write_text(
            (args.output / "release-notes.md").read_text(encoding="utf-8") +
            "\n<!-- release-provenance " + json.dumps(manifest, sort_keys=True) + " -->\n",
            encoding="utf-8")
        publish(args.output, manifest)


if __name__ == "__main__":
    main()
