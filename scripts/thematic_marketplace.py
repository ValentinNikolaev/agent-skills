"""Build and verify the thematic Claude and Codex marketplace."""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

import generate_skill_wrappers as wrappers


REPO = Path(__file__).resolve().parents[1]
LAYOUT_PATH = Path("agent-plugins/marketplace-layout.json")
INDEXES = {"claude": ".claude-plugin/marketplace.json", "codex": ".agents/plugins/marketplace.json"}
MARKER = ".generated-marketplace"



def read_layout(repo: Path, skills: dict) -> dict:
    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate key in marketplace layout: {key}")
            result[key] = value
        return result

    data = json.loads((repo / LAYOUT_PATH).read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    if not isinstance(data, dict):
        raise ValueError("Expected an object mapping plugin names to their skills")
    owners = {}
    for plugin, spec in data.items():
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", plugin):
            raise ValueError(f"Invalid plugin name: {plugin}")
        if not isinstance(spec, dict):
            raise ValueError(f"{plugin}: expected a plugin definition")
        if not isinstance(spec.get("description"), str) or not spec["description"].strip():
            raise ValueError(f"{plugin}: missing description")
        if not isinstance(spec.get("skills"), list) or not spec["skills"]:
            raise ValueError(f"{plugin}: expected a nonempty skill list")
        for name in spec["skills"]:
            if not isinstance(name, str) or name not in skills or name in owners:
                raise ValueError(f"{plugin}: unknown or repeated public skill {name!r}")
            owners[name] = plugin
    if missing := sorted(skills.keys() - owners.keys()):
        raise ValueError(f"Unassigned skills: {', '.join(missing)}")
    if owners.get("code-review") != "agent-plugins":
        raise ValueError("The published agent-plugins:code-review identity must be retained")
    return data


@dataclass(frozen=True)
class Link:
    start: int
    end: int
    target: Path  # Relative to the canonical skills root, including its owner.


def cross_links(document: Path, root: Path) -> list[Link]:
    text = document.read_text(encoding="utf-8-sig")
    owner = document.relative_to(root).parts[0]
    links = []
    for offset, line in wrappers.markdown_prose_rows(text):
        # Mask inline examples without moving the offsets in the original line.
        prose = wrappers.INLINE_CODE_RE.sub(lambda match: " " * len(match[0]), line)
        for match in wrappers.MARKDOWN_LINK_RE.finditer(prose):
            raw = line[match.start(1):match.end(1)]
            file = wrappers.normalize_link_target(raw).split("#", 1)[0]
            if ".." not in file.split("/") or re.match(r"[a-z][a-z0-9+.-]*:", file, re.I):
                continue
            target = (document.parent / file).resolve()
            if not target.is_relative_to(root) or not target.exists():
                raise ValueError(f"{document}: unavailable local target {file}")
            relative = target.relative_to(root)
            if relative.parts and relative.parts[0] != owner:
                start = offset + match.start(1) + raw.index(file)
                links.append(Link(start, start + len(file), relative))
    return links


def copy_plugin(repo, plugin, spec, skills, documents, dependencies, destination, owner, versions, rules):
    public = set(spec["skills"])
    included = set()
    pending = list(public)
    while pending:
        name = pending.pop()
        if name not in included:
            included.add(name)
            pending.extend(dependencies[name] - included)

    def installed(relative):
        category = "skills" if relative.parts[0] in public else "support"
        return Path(category) / relative

    root = destination / "plugins" / plugin
    for name in sorted(included):
        source = skills[name]
        output = root / installed(Path(name))
        output.mkdir(parents=True)
        wrappers.copy_resource_tree(source, output)
        wrappers.copy_shared_resource_overlays(source, repo / wrappers.DEFAULT_SHARED_DIR, repo, output, rules)
        wrappers.copy_resource_file(source.skill_file, output / "SKILL.md")
        for relative, links in documents[name].items():
            document = root / installed(relative)
            text = document.read_text(encoding="utf-8-sig")
            for link in reversed(links):
                path = posixpath.relpath(installed(link.target).as_posix(), installed(relative).parent.as_posix())
                text = text[:link.start] + path + text[link.end:]
            document.write_text(text, encoding="utf-8", newline="\n")

    wrappers.copy_resource_file(repo / "LICENSE", root / "LICENSE")
    notices = (repo / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    docs_url = f"https://github.com/{wrappers.REPOSITORY_SLUG}/blob/master/docs/"
    (root / "THIRD_PARTY_NOTICES.md").write_text(
        notices.replace("](docs/", f"]({docs_url}"), encoding="utf-8", newline="\n"
    )
    manifest = {"name": plugin,
                "description": spec["description"], "skills": "./skills/"}
    write_json(root / ".claude-plugin/plugin.json", {**manifest, "author": owner, "version": versions["claude"]})
    write_json(root / ".codex-plugin/plugin.json",
               {**manifest, "version": versions["codex"], "hooks": "./hooks/codex.json"})
    copy_plugin_hooks(repo, plugin, root)


def copy_plugin_hooks(repo, plugin, root):
    """Ship the common hook set, then lay the plugin's own files over it.

    ``agent-plugins/hooks/<plugin>/`` holds regular files that replace or add to the
    common set, so exactly one plugin can own a hook that the others must not run.
    """
    base = repo / "agent-plugins/hooks"
    (root / "hooks").mkdir()
    for filename in ("hooks.json", "codex.json", "release_notice.py"):
        wrappers.copy_resource_file(base / filename, root / "hooks" / filename)
    overlay = base / plugin
    if overlay.is_symlink():
        raise ValueError(f"Hook overlay is a symlink: {overlay}")
    if overlay.is_dir():
        for path in sorted(overlay.iterdir()):
            if path.name == "__pycache__" or path.suffix == ".pyc":
                continue
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Hook overlay entries must be regular files: {path}")
            wrappers.copy_resource_file(path, root / "hooks" / path.name)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def build(repo, output):
    repo = repo.resolve()
    if output.is_symlink():
        raise ValueError(f"Preview destination is a symlink: {output}")
    output = output.resolve()
    if output.exists():
        raise ValueError(f"Preview destination already exists: {output}")
    if output.is_relative_to(repo):
        raise ValueError("Choose a preview destination outside the source checkout")
    sources = repo / wrappers.DEFAULT_SOURCE_DIR
    rules = wrappers.read_overlay_rules(repo)
    skills = {s.name: s for s in wrappers.discover_skills(sources, [])}
    layout = read_layout(repo, skills)
    documents, dependencies = {}, {}
    for name, skill in skills.items():
        wrappers.validate_no_symlinks(skill)
        documents[name] = {}
        dependencies[name] = set()
        for path in wrappers.iter_source_entries(skill.directory):
            if path.is_file() and path.suffix.lower() in {".md", ".markdown"}:
                links = cross_links(path, sources)
                if links:
                    documents[name][path.relative_to(sources)] = links
                    dependencies[name].update(link.target.parts[0] for link in links)

    with tempfile.TemporaryDirectory(prefix="skill-preview-", dir=output.parent) as temp:
        stage = Path(temp) / "marketplace"
        versions = {client: json.loads((repo / f".{client}-plugin/plugin.json").read_text(
            encoding="utf-8"))["version"] for client in INDEXES}
        owner = {"name": "Valentin Nikolaev"}
        for plugin, spec in layout.items():
            copy_plugin(repo, plugin, spec, skills, documents, dependencies, stage, owner, versions, rules)
        (stage / "plugins" / MARKER).write_text("Generated from agent-plugins/marketplace-layout.json.\n",
                                               encoding="utf-8", newline="\n")
        for client, index in INDEXES.items():
            catalog = {"name": wrappers.MARKETPLACE_NAME}
            if client == "claude":
                catalog.update(owner=owner, description="Valentin Nikolaev’s thematic skill plugins")
            else:
                catalog["interface"] = {"displayName": "Valentin Agent Plugins"}
            entries = []
            for plugin, spec in layout.items():
                source = f"./plugins/{plugin}"
                if client == "claude":
                    entries.append({"name": plugin, "source": source, "description": spec["description"]})
                else:
                    entries.append({"name": plugin, "source": {"source": "local", "path": source},
                                    "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                                    "category": "Productivity"})
            catalog["plugins"] = entries
            write_json(stage / index, catalog)
        stage.rename(output)
    return layout


def sync(repo: Path, *, write: bool = False) -> str | None:
    """Compare or synchronize the two catalogs and their shared install roots."""
    target = repo / "plugins"
    with tempfile.TemporaryDirectory(prefix="marketplace-build-") as temporary:
        stage = Path(temporary) / "expected"
        build(repo, stage)
        actual = wrappers.snapshot_tree(target)
        expected = wrappers.snapshot_tree(stage / "plugins")
        bump = wrappers.compare_snapshots(actual, expected)
        indexes = [index for index in INDEXES.values()
                   if not (repo / index).is_file()
                   or (repo / index).read_bytes() != (stage / index).read_bytes()]
        if write and (bump or indexes):
            if target.resolve() != repo.resolve() / "plugins" or target.is_symlink():
                raise ValueError(f"Unsafe marketplace destination: {target}")
            if target.exists() and not (target / MARKER).is_file():
                raise ValueError(f"Refusing to overwrite an unmanaged directory: {target}")
            if bump:
                if any(p.is_symlink() or p.resolve() != p for p in target.rglob("*")):
                    raise ValueError(f"Unexpected link in generated marketplace: {target}")
                wrappers.replace_directory(stage / "plugins", target, force=True)
            for index in indexes:
                (repo / index).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(stage / index, repo / index)
        return bump or ("minor" if indexes else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory under an existing parent outside this checkout")
    args = parser.parse_args()
    try:
        layout = build(REPO, args.output)
    except (OSError, ValueError, wrappers.GenerationError) as error:
        parser.exit(1, f"Preview failed: {error}\n")
    for plugin, spec in layout.items():
        print(f"{plugin}: {len(spec['skills'])} public skills")


if __name__ == "__main__":
    main()
