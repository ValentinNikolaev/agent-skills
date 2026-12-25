#!/usr/bin/env python3
"""Turn the written note of a version into the title and body of its GitHub release.

The note is docs/releases/v<version>.md in the release commit. It is read as data and
checked by parse_note, in the pull request as well as by the publisher. "Release notes"
in scripts/README.md says how to write one. Preview a committed note with

    python scripts/build_release_notes.py --version 57.0.0
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from typing import Sequence

from generate_skill_wrappers import REPOSITORY_SLUG

MAX_HEADLINE_CHARS = 80
MAX_NOTE_BYTES = 10_000


def run_git(args: Sequence[str], *, check: bool = True) -> str:
    result = subprocess.run(
        ["git", *args],
        check=False,
        encoding="utf-8",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if check and result.returncode != 0:
        raise SystemExit(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout.strip()


REMOVED_SKILL_REPLACEMENTS = {
    "stop-slop": (
        "Use `ai-detector` for prose analysis and `humanizer` for edits. "
        "See `docs/stop-slop-removal.md`."
    ),
}


def removed_skills(changes: Sequence[tuple[str, str]]) -> list[str]:
    """Return canonical skills whose SKILL.md was deleted in this comparison."""
    return sorted(
        {
            match[1]
            for status, path in changes
            if status.startswith("D")
            and (match := re.fullmatch(r"agent-plugins/skills/([^/]+)/SKILL\.md", path))
        }
    )


def previous_release_tag(target: str) -> str | None:
    tag = run_git(
        [
            "describe",
            "--tags",
            "--match",
            "v*",
            "--match",
            "agent-plugins-v*",
            "--abbrev=0",
            f"{target}^",
        ],
        check=False,
    )
    return tag or None


def changed_files(base: str, target: str) -> list[tuple[str, str]]:
    output = run_git(["diff", "--name-status", base, target])
    changes: list[tuple[str, str]] = []
    for line in output.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            status = parts[0]
            path = parts[-1]
            changes.append((status, path))
    return changes


def note_path(version: str) -> str:
    return f"docs/releases/v{version}.md"


def parse_note(data: bytes, version: str) -> tuple[str, str]:
    """Return the title and text of a note. Raise ValueError if it must not be published."""

    def require(condition: object, problem: str) -> None:
        if not condition:
            raise ValueError(f"{note_path(version)}: {problem}")

    require(len(data) <= MAX_NOTE_BYTES, f"the note is longer than {MAX_NOTE_BYTES:,} bytes")
    note = data.decode("utf-8-sig", "surrogateescape").replace("\r\n", "\n")
    # A reviewer has to see everything that is published.
    hidden = "".join(char for char in note if not char.isprintable() and char not in "\n\t")
    require(not hidden, f"invisible characters or invalid UTF-8: {hidden[:5]!a}")
    # The publisher appends its provenance marker, which repeats the title, as an HTML comment.
    require(not re.search(r"<!--|--!?>", note), "HTML comments are not allowed")
    require(len(re.findall(r"^ {0,3}(?:```|~~~)", note, re.M)) % 2 == 0, "a code block is not closed")
    heading, _, text = note.partition("\n")
    match = re.fullmatch(rf"# (v{re.escape(version)}: (\S|\S.*\S))", heading)
    require(
        match and len(match[2]) <= MAX_HEADLINE_CHARS,
        f"the first line must be '# v{version}: <headline>' "
        f"with a headline of at most {MAX_HEADLINE_CHARS} characters",
    )
    require(text.strip(), "there is no text below the heading")
    return match[1], text.strip()


def release_body(text: str, version: str, target: str) -> str:
    """Add to the text what follows from the comparison with the previous release."""
    previous_tag = previous_release_tag(target)
    changes = changed_files(previous_tag or f"{target}^", target)
    parts = [text]
    if any(path == "agent-plugins/marketplace-layout.json" for _, path in changes):
        parts.append("The marketplace now groups skills by plugin. "
                     "Review keeps the `agent-plugins:code-review` command. "
                     "Install the owners of the other skills used by your projects. "
                     f"[Plugin names, upgrade and rollback](https://github.com/{REPOSITORY_SLUG}"
                     f"/blob/v{version}/docs/marketplace-migration.md).")
    removed = removed_skills(changes)
    if removed:
        lines = ["Removed skills:"]
        for skill in removed:
            replacement = REMOVED_SKILL_REPLACEMENTS.get(
                skill, "No replacement is recorded."
            )
            lines.append(f"- `{skill}`: {replacement}")
        parts.append("\n".join(lines))
    if previous_tag:
        parts.append(f"[All changes since {previous_tag}](https://github.com/{REPOSITORY_SLUG}"
                     f"/compare/{previous_tag}...v{version})")
    return "\n\n".join(parts) + "\n"


def render_notes(version: str, target: str) -> tuple[str, str]:
    """Return the release title and body from the note in the target commit."""
    result = subprocess.run(
        ["git", "cat-file", "blob", f"{target}:{note_path(version)}"], capture_output=True)
    if result.returncode:
        raise ValueError(f"{note_path(version)} is missing in {target}")
    title, text = parse_note(result.stdout, version)
    return title, release_body(text, version, target)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", required=True)
    parser.add_argument("--target", default="HEAD")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        title, body = render_notes(args.version, args.target)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(f"{title}\n\n{body}", end="")


if __name__ == "__main__":
    main()
