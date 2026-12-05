#!/usr/bin/env python3
"""Static report of how canonical skills name each other.

A report for release preparation and review, not part of generation, validation or CI.

    python scripts/skill_chains.py            # edges, cross-plugin edges, groups that name each other
    python scripts/skill_chains.py --json     # the same as JSON

A skill names another when its SKILL.md or a reference holds the name in a code span
(`name`, `$name`, `plugin:name`, a path ending in the name) or links into its folder
(`](../name/...)`). The report does not judge prose. It lists the edges so a reviewer can see
which skills hand work to a skill in another plugin; a user who installed only one plugin
does not have that target, so each such hand-off should say what to do without it. Hand-offs
in both directions are normal for review skills, so a group is shown for information and
nothing here fails a build. Exit status is 0, or 2 when the repository cannot be read.
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent
CODE_SPAN_RE = re.compile(r"`([^`\n]+)`")
LINK_RE = re.compile(r"\]\((?:\.\./)+([a-z0-9][a-z0-9-]*)(?=[/#)])")
BARE_RE = re.compile(r"(?<![\w`-])(?:\$|[a-z0-9-]+:)([a-z0-9][a-z0-9-]*)(?![\w-])")
SPAN_SPLIT_RE = re.compile(r"[/:$\\]")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def skill_texts(directory: Path) -> dict[str, str]:
    """SKILL.md and every Markdown reference of one skill, keyed by relative path."""
    files = [directory / "SKILL.md"]
    if (directory / "references").is_dir():
        files.extend(sorted((directory / "references").rglob("*.md")))
    return {path.relative_to(directory).as_posix(): read_text(path) for path in files if path.is_file()}


def plugin_map(repo_root: Path) -> dict[str, str]:
    layout = json.loads(read_text(repo_root / "agent-plugins" / "marketplace-layout.json"))
    if not isinstance(layout, dict):
        raise ValueError("marketplace-layout.json must be an object of plugins")
    mapping: dict[str, str] = {}
    for plugin, entry in layout.items():
        skills = entry.get("skills") if isinstance(entry, dict) else None
        if not isinstance(skills, list):
            raise ValueError(f"marketplace-layout.json: plugin {plugin!r} has no skills list")
        mapping.update({skill: plugin for skill in skills if isinstance(skill, str)})
    return mapping


def mentions(text: str, names: Sequence[str]) -> set[str]:
    """Skill names that appear as a code span, a `$name` or `plugin:name`, or a link target."""
    known = set(names)
    found: set[str] = set()
    for span in CODE_SPAN_RE.findall(text):
        if not any(character.isspace() for character in span.strip()):
            found.update(token for token in SPAN_SPLIT_RE.split(span.strip()) if token in known)
    found.update(name for name in LINK_RE.findall(text) if name in known)
    found.update(name for name in BARE_RE.findall(text) if name in known)
    return found


def build_edges(skills_root: Path) -> dict[str, dict[str, list[str]]]:
    """edges[source][target] = files of source that name target."""
    directories = {path.name: path for path in sorted(skills_root.iterdir()) if (path / "SKILL.md").is_file()}
    edges: dict[str, dict[str, list[str]]] = {}
    for name, directory in directories.items():
        others = [other for other in directories if other != name]
        for relative, text in skill_texts(directory).items():
            for target in mentions(text, others):
                edges.setdefault(name, {}).setdefault(target, []).append(relative)
    return edges


def mutual_groups(edges: dict[str, dict[str, list[str]]]) -> list[list[str]]:
    """Groups of skills that can each reach every other through hand-offs (strongly connected)."""
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    groups: list[list[str]] = []
    counter = [0]

    def visit(node: str) -> None:
        index[node] = low[node] = counter[0]
        counter[0] += 1
        stack.append(node)
        on_stack.add(node)
        for neighbour in edges.get(node, {}):
            if neighbour not in index:
                visit(neighbour)
                low[node] = min(low[node], low[neighbour])
            elif neighbour in on_stack:
                low[node] = min(low[node], index[neighbour])
        if low[node] == index[node]:
            group = []
            while True:
                member = stack.pop()
                on_stack.discard(member)
                group.append(member)
                if member == node:
                    break
            if len(group) > 1:
                groups.append(sorted(group))

    for node in sorted(edges):
        if node not in index:
            visit(node)
    return sorted(groups)


def audit(repo_root: Path) -> dict:
    plugins = plugin_map(repo_root)
    edges = build_edges(repo_root / "agent-plugins" / "skills")
    rows = []
    for source in sorted(edges):
        for target, files in sorted(edges[source].items()):
            known = source in plugins and target in plugins
            rows.append({
                "from": source, "to": target, "files": files,
                "from_plugin": plugins.get(source), "to_plugin": plugins.get(target),
                "cross_plugin": not known or plugins[source] != plugins[target],
            })
    unlisted = sorted({name for row in rows for name in (row["from"], row["to"]) if name not in plugins})
    return {"edges": rows, "groups": mutual_groups(edges), "unlisted": unlisted,
            "cross_plugin": [row for row in rows if row["cross_plugin"]]}


def render(result: dict) -> str:
    lines = [f"edges={len(result['edges'])} cross_plugin={len(result['cross_plugin'])} "
             f"groups={len(result['groups'])} unlisted={len(result['unlisted'])}"]
    for row in result["edges"]:
        mark = "CROSS" if row["cross_plugin"] else "same "
        lines.append(f"{mark} {row['from']} ({row['from_plugin']}) -> {row['to']} ({row['to_plugin']})"
                     f"  [{', '.join(row['files'])}]")
    for group in result["groups"]:
        lines.append(f"GROUP of {len(group)} skills that can reach each other: {', '.join(group)}")
    if result["unlisted"]:
        lines.append("UNLISTED in marketplace-layout.json: " + ", ".join(result["unlisted"]))
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    parser.add_argument("--repo", default=str(REPO_ROOT), help="repository root (default: this repository)")
    args = parser.parse_args(argv)
    try:
        result = audit(Path(args.repo))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"skill_chains: cannot audit: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    print(json.dumps(result, indent=2) if args.json else render(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
