"""Create, validate, list and export review regression cases kept as Markdown files.

Usage:
  python -I regression_cases.py new <folder> <case-id> --title TITLE
  python -I regression_cases.py validate <file-or-folder> [...]
  python -I regression_cases.py list <folder>
  python -I regression_cases.py export <file> --out <path>

A case records one defect a review missed. `validate` checks its fields and, for a public
case, scans for personal or local details. `export` copies a valid public case and refuses a
private one; it never rewrites text. Set REGRESSION_CASES_DENYLIST to a file of terms (one
per line) that a public case must not contain.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

FIELDS = ("Visibility", "Source", "Found by", "Missed by", "Acceptance", "Rule", "Location",
          "Expected finding", "Violating fragment", "Control", "Cause", "Skill prompt")
REQUIRED = ("Visibility", "Source", "Missed by", "Acceptance", "Rule", "Location",
            "Expected finding", "Control", "Cause", "Skill prompt")
HEADING = re.compile(r"^#\s+([A-Za-z0-9][A-Za-z0-9._-]*):\s+(\S.*)$")
FIELD = re.compile(r"^(?:[-*]\s+)?(" + "|".join(re.escape(f) for f in FIELDS) + r"):\s*(.*)$")
LEAKS = (
    ("email address", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("local path", re.compile(
        r"(?<![\w\\])[A-Za-z]:[\\/]|\\\\[\w.-]+\\[\w$.-]+|~[\\/]"
        r"|(?i:[\\/](?:Users|home|root|var|opt|mnt|Volumes|srv|etc)[\\/][\w.-]+)")),
    ("secret-like token", re.compile(
        r"\b(?:ghp|gho|ghs|ghu|ghr|sk|xox[bpas])[-_][A-Za-z0-9_-]{16,}|github_pat_\w{20,}"
        r"|\bAKIA[0-9A-Z]{16}\b|\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]+")),
)
PLACEHOLDER = "TODO"
TEMPLATE = """# {id}: {title}
Visibility: private
Source: TODO repository, change and revisions
Found by: TODO who or what found it
Missed by: TODO skill, version and rounds that missed it
Acceptance: TODO the improved skill reports the violation on the original diff and stays silent on the control
- Rule: TODO the rule or check that applies
- Location: TODO file:line
- Expected finding: TODO what a correct review reports and why it matters
- Violating fragment: TODO the exact text or code
- Control: TODO the corrected version that must stay silent
- Cause: TODO why the existing rule did not fire
- Skill prompt: TODO the instruction that would have caught it
"""


def parse(text: str):
    lines = text.splitlines()
    match = HEADING.match(lines[0]) if lines else None
    fields: dict[str, str] = {}
    for line in lines[1:]:
        found = FIELD.match(line)
        if found and found.group(1) not in fields:
            fields[found.group(1)] = found.group(2).strip()
    return (match.group(1), match.group(2)) if match else None, fields


def denylist() -> list[str]:
    path = os.environ.get("REGRESSION_CASES_DENYLIST")
    if not path:
        return []
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        print("REGRESSION_CASES_DENYLIST is set but its file cannot be read; fix it or unset it")
        raise SystemExit(2)
    return [t.strip() for t in text.splitlines() if t.strip()]


def check(path: Path, terms: list[str]) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return [f"{path}: unreadable or not UTF-8 text"]
    heading, fields = parse(text)
    problems = []
    if heading is None:
        problems.append("first line must be '# <id>: <title>'")
    elif path.stem != heading[0]:
        problems.append(f"file name must be {heading[0]}.md")
    for name in REQUIRED:
        if not fields.get(name):
            problems.append(f"missing {name}")
    for name, value in fields.items():
        if value.startswith(PLACEHOLDER):
            problems.append(f"{name} is still a placeholder")
    visibility = fields.get("Visibility", "")
    if visibility and visibility not in ("private", "public"):
        problems.append("Visibility must be private or public")
    if visibility == "public":
        for label, pattern in LEAKS:
            if pattern.search(text):
                problems.append(f"public case contains a {label}")
        lowered = text.lower()
        problems.extend(f"public case contains denied term {t!r}" for t in terms if t.lower() in lowered)
    return [f"{path}: {p}" for p in problems]


def case_files(targets: list[str]) -> list[Path]:
    files: list[Path] = []
    for target in targets:
        path = Path(target)
        if path.is_dir():
            files.extend(sorted(path.glob("*.md")))
        elif path.is_file():
            files.append(path)
        else:
            print(f"{path}: not found")
    return files


def main(argv: list[str]) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser(prog="regression_cases.py", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    new = sub.add_parser("new")
    new.add_argument("folder")
    new.add_argument("case_id")
    new.add_argument("--title", required=True)
    for name in ("validate", "list"):
        sub.add_parser(name).add_argument("targets", nargs="+" if name == "validate" else 1)
    export = sub.add_parser("export")
    export.add_argument("file")
    export.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    if args.command == "new":
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.case_id):
            print("case id may use letters, digits, '.', '_' and '-'")
            return 2
        path = Path(args.folder) / f"{args.case_id}.md"
        if path.exists():
            print(f"{path} already exists; not overwritten")
            return 1
        path.parent.mkdir(parents=True, exist_ok=True)
        title = " ".join(args.title.split())
        path.write_text(TEMPLATE.format(id=args.case_id, title=title), encoding="utf-8", newline="\n")
        print(path)
        return 0
    terms = denylist()
    if args.command == "validate":
        files = case_files(args.targets)
        problems = [p for f in files for p in check(f, terms)]
        if not files:
            print("no cases found")
            return 1
        print("\n".join(problems) if problems else f"{len(files)} case(s) valid")
        return 1 if problems else 0
    if args.command == "list":
        for path in case_files(args.targets):
            heading, fields = parse(path.read_text(encoding="utf-8-sig", errors="replace"))
            if heading:
                print(" | ".join([heading[0], fields.get("Visibility", "?"), fields.get("Missed by", "?"),
                                  fields.get("Rule", "?")]))
        return 0
    path = Path(args.file)
    problems = check(path, terms)
    _, fields = parse(path.read_text(encoding="utf-8-sig", errors="replace")) if path.is_file() else (None, {})
    out = Path(args.out)
    if fields.get("Visibility") != "public":
        problems.append(f"{path}: only a public case can be exported")
    if out.name != path.name:
        problems.append(f"{out}: the exported file must be named {path.name}")
    if out.exists():
        problems.append(f"{out}: already exists; not overwritten")
    if problems:
        print("\n".join(problems))
        return 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(path.read_bytes())
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
