#!/usr/bin/env python3
"""Read-only, deterministic checks for repository Markdown documentation."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from bisect import bisect_right
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Iterator
from urllib.parse import unquote


MARKDOWN_SUFFIXES = {".md", ".markdown"}
PATH_SUFFIXES = (
    "md|markdown|rst|adoc|html?|css|pdf|docx?|pptx?|xlsx?|csv|tsv|"
    "png|jpe?g|gif|svg|webp|ya?ml|json|toml|ini|txt|"
    "py|js|mjs|cjs|ts|tsx|jsx|go|rs|java|kt|kts|rb|php|cs|cpp|c|h|sh|ps1"
)
IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "vendor",
    "dist",
    "build",
    "target",
    "coverage",
    "__pycache__",
}
HISTORICAL_MARKERS = re.compile(
    r"\b(historical|history only|legacy example|external provenance|upstream provenance|"
    r"ported from|formerly located|old location|archived at)\b",
    re.IGNORECASE,
)
# A label opens after an even run of backslashes. Inside it, bracket and
# backslash escapes consume pairs so escaped brackets remain literal text.
INLINE_LINK_RE = re.compile(
    r"(?<!\\)(?:\\\\)*(?P<link>!?\[(?:[^\\\[\]]|\\[\[\]\\]|\\(?![\[\]\\]))*\]"
    r"\([^\S\n]*(?:<(?P<angle>[^>\n]+)>|(?P<plain>[^)\s]+))"
    r"(?:[^\S\n]+[\"'][^)\n]*[\"'])?[^\S\n]*\))"
)
QUOTE_PREFIX_RE = re.compile(r"(?:[ \t]{0,3}>[ \t]?)+")
THEMATIC_BREAK_RE = re.compile(r"[ \t]{0,3}(?:(?:-[ \t]*){3,}|(?:_[ \t]*){3,}|(?:\*[ \t]*){3,})$")
LIST_ITEM_RE = re.compile(r"[ \t]{0,3}(?:[-+*]|(?P<number>\d{1,9})[.)])[ \t]")
HEADING_RE = re.compile(r"[ \t]{0,3}#{1,6}(?:\s|$)")
SETEXT_RE = re.compile(r"[ \t]{0,3}(?:=+|-+)[ \t]*$")
TABLE_DELIMITER_CELL_RE = re.compile(r"[ \t]*:?-+:?[ \t]*$")
REFERENCE_LINK_RE = re.compile(
    r"^\s*\[[^\]]+\]:\s*(?:<(?P<angle>[^>]+)>|(?P<plain>\S+))"
)
PLAIN_PATH_RE = re.compile(
    rf"(?<![\w:/\\])(?P<path>(?:\.{{1,2}}[\\/])?"
    rf"(?:[A-Za-z0-9_.-]+[\\/])+[A-Za-z0-9_.-]+\.(?:{PATH_SUFFIXES}))"
    r"(?::(?P<line>\d+))?(?![\w])",
    re.IGNORECASE,
)
INLINE_CODE_RE = re.compile(r"(`+)(.*?)(\1)")
ABSOLUTE_WINDOWS_RE = re.compile(r"^[A-Za-z]:[\\/]")
URL_SCHEMES = ("http://", "https://", "mailto:", "tel:", "data:", "ftp://")
SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2}


@dataclass(frozen=True)
class Finding:
    severity: str
    code: str
    path: str
    line: int
    message: str
    target: str | None = None


@dataclass(frozen=True)
class LinkRef:
    target: str
    line: int


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check Markdown links, conservative plain paths, indexes, and explicit Unicode policies without writing files."
    )
    parser.add_argument("paths", nargs="*", help="Markdown files or directories to scan")
    parser.add_argument(
        "--repo-root",
        type=Path,
        help="Repository boundary used to resolve repo-relative plain paths (default: nearest .git parent or cwd)",
    )
    parser.add_argument(
        "--index",
        action="append",
        default=[],
        type=Path,
        help="Declared Markdown index to compare with its index root; repeat as needed",
    )
    parser.add_argument(
        "--index-root",
        type=Path,
        help="Directory whose Markdown files must appear in each --index (default: each index parent)",
    )
    parser.add_argument(
        "--prohibited-regex",
        action="append",
        default=[],
        help="Explicit repository-policy regex to flag in prose; repeat as needed",
    )
    parser.add_argument(
        "--prohibited-range",
        action="append",
        default=[],
        metavar="START-END",
        help="Explicit Unicode code-point range, for example 0400-04FF or U+0400-U+04FF",
    )
    parser.add_argument("--format", choices=("text", "json"), default="text")
    parser.add_argument(
        "--fail-on",
        choices=("critical", "warning", "never"),
        default="critical",
        help="Exit nonzero at this severity (default: critical)",
    )
    return parser.parse_args(argv)


def discover_repo_root(explicit: Path | None) -> Path:
    if explicit:
        return explicit.resolve()
    current = Path.cwd().resolve()
    for candidate in (current, *current.parents):
        if (candidate / ".git").exists():
            return candidate
    return current


def within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def display_path(path: Path, repo_root: Path) -> str:
    try:
        return path.relative_to(repo_root).as_posix()
    except ValueError:
        return str(path)


def iter_markdown(path: Path) -> Iterator[Path]:
    if path.is_symlink():
        return
    if path.is_file():
        if path.suffix.lower() in MARKDOWN_SUFFIXES:
            yield path
        return
    if not path.is_dir():
        return
    for current, dirnames, filenames in os.walk(path, followlinks=False):
        dirnames[:] = sorted(
            name
            for name in dirnames
            if name not in IGNORED_DIRS and not (Path(current) / name).is_symlink()
        )
        for filename in sorted(filenames):
            candidate = Path(current) / filename
            if not candidate.is_symlink() and candidate.suffix.lower() in MARKDOWN_SUFFIXES:
                yield candidate.resolve()


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8-sig", errors="replace").splitlines()


def replace_span(text: str, start: int, end: int) -> str:
    return text[:start] + (" " * (end - start)) + text[end:]


def strip_inline_code(text: str) -> str:
    result = text
    while True:
        match = INLINE_CODE_RE.search(result)
        if not match:
            return result
        result = replace_span(result, match.start(), match.end())


def prose_lines(lines: Iterable[str]) -> Iterator[tuple[int, str]]:
    fence_char: str | None = None
    fence_length = 0
    for number, original in enumerate(lines, start=1):
        stripped = original.lstrip()
        fence = re.match(r"(`{3,}|~{3,})", stripped)
        if fence:
            marker = fence.group(1)
            if fence_char is None:
                fence_char = marker[0]
                fence_length = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_length:
                fence_char = None
                fence_length = 0
            continue
        if fence_char is None and not original.startswith(("    ", "\t")):
            yield number, strip_inline_code(original)


def unescaped_pipes(text: str) -> Iterator[int]:
    slashes = 0
    for position, char in enumerate(text):
        if char == "|" and slashes % 2 == 0:
            yield position
        slashes = slashes + 1 if char == "\\" else 0


def table_cells(text: str) -> list[tuple[int, int]]:
    pipes = list(unescaped_pipes(text))
    start, end = 0, len(text)
    if pipes and not text[:pipes[0]].strip():
        start = pipes.pop(0) + 1
    if pipes and not text[pipes[-1] + 1:].strip():
        end = pipes.pop()
    separators = [position for position in pipes if start <= position <= end]
    return list(zip([start, *(position + 1 for position in separators)], [*separators, end]))


def table_content(line: str) -> tuple[str, int, int, int, int]:
    quote = QUOTE_PREFIX_RE.match(line) if line.lstrip().startswith(">") else None
    offset = quote.end() if quote else 0
    depth = quote.group().count(">") if quote else 0
    content = line[offset:]
    indent = len(content) - len(content.lstrip(" "))
    marker = LIST_ITEM_RE.match(content)
    marker_width = marker.end() if marker else 0
    offset += marker_width or indent
    return line[offset:], offset, depth, indent, marker_width


def table_rows(prose: list[tuple[int, str]]) -> set[int]:
    table_lines: set[int] = set()
    index = 1
    while index < len(prose):
        header_number, header_line = prose[index - 1]
        number, delimiter_line = prose[index]
        if "|" not in delimiter_line:
            index += 1
            continue
        header, _, depth, _, marker_width = table_content(header_line)
        delimiter, _, next_depth, next_indent, next_marker = table_content(delimiter_line)
        cells = table_cells(delimiter)
        if (number != header_number + 1
                or depth != next_depth or next_marker
                or (next_indent < marker_width if marker_width else next_indent > 3)
                or not header.strip() or len(table_cells(header)) != len(cells)
                or not all(TABLE_DELIMITER_CELL_RE.fullmatch(delimiter[a:b]) for a, b in cells)):
            index += 1
            continue
        table_lines.update((header_number, number))
        index += 1
        while index < len(prose):
            row_number, row_line = prose[index]
            row, _, row_depth, row_indent, row_marker = table_content(row_line)
            prior_number = prose[index - 1][0]
            if (row_number != prior_number + 1 or not row.strip()
                    or row_depth != depth or row_marker
                    or (row_indent < marker_width if marker_width else row_indent > 3)
                    or HEADING_RE.match(row) or LIST_ITEM_RE.match(row)
                    or THEMATIC_BREAK_RE.fullmatch(row)):
                break
            table_lines.add(row_number)
            index += 1
    return table_lines


def prose_blocks(
    prose: Iterable[tuple[int, str]], raw_lines: list[str], table_lines: set[int],
) -> Iterator[list[tuple[int, str]]]:
    block: list[tuple[int, str]] = []
    quote_depth = 0
    in_list_item = False
    for number, line in prose:
        raw = raw_lines[number - 1]
        prefix = QUOTE_PREFIX_RE.match(raw) if raw.lstrip().startswith(">") else None
        depth = prefix.group().count(">") if prefix else 0
        offset = prefix.end() if prefix else 0
        content = line[offset:]
        stripped = content.lstrip()
        standalone = (
            not raw[offset:].strip()
            or number in table_lines
            or (block and SETEXT_RE.fullmatch(raw[offset:]) is not None)
            or (stripped.startswith("#") and HEADING_RE.match(content) is not None)
            or (stripped.startswith("[") and REFERENCE_LINK_RE.match(content) is not None)
            or (stripped.startswith(("-", "_", "*")) and THEMATIC_BREAK_RE.fullmatch(content) is not None)
        )
        # An ordinary paragraph continuation may omit quote markers. Only
        # entering a deeper quote starts a new block here.
        if block and (number != block[-1][0] + 1 or standalone or depth > quote_depth):
            yield block
            block = []
            in_list_item = False
        marker = LIST_ITEM_RE.match(content) if stripped and stripped[0] in "-+*0123456789" else None
        # An ordered list can interrupt an ordinary paragraph only at item 1.
        new_item = marker and (
            not block or in_list_item or int(marker.group("number") or 1) == 1
        )
        if new_item and block:
            yield block
            block = []
        if standalone:
            yield [(number, line)]
            in_list_item = False
        else:
            if not block:
                quote_depth = depth
            block.append((number, line))
            if new_item:
                in_list_item = True
    if block:
        yield block


def scan_links(
    prose: Iterable[tuple[int, str]], raw_lines: list[str],
) -> tuple[list[LinkRef], list[tuple[int, str]]]:
    links: list[LinkRef] = []
    without_links: list[tuple[int, str]] = []
    prose = list(prose)
    table_lines = table_rows(prose)
    for block in prose_blocks(prose, raw_lines, table_lines):
        if not any("[" in line for _, line in block):
            without_links.extend(block)
            continue
        text = "\n".join(line for _, line in block)
        starts = []
        offset = 0
        for number, line in block:
            starts.append(offset)
            offset += len(line) + 1
            match = REFERENCE_LINK_RE.match(line)
            if match:
                links.append(LinkRef(match.group("angle") or match.group("plain"), number))
        masked = list(text)
        # Soft-wrapped labels belong to one link, but each finding keeps its
        # physical source line and the mask retains all surrounding prose.
        if len(block) == 1 and block[0][0] in table_lines:
            content, cell_offset, _, _, _ = table_content(text)
            spans = [(start + cell_offset, end + cell_offset) for start, end in table_cells(content)]
        else:
            spans = [(0, len(text))]
        for match in (match for start, end in spans for match in INLINE_LINK_RE.finditer(text, start, end)):
            start, end = match.span("link")
            number = block[bisect_right(starts, start) - 1][0]
            links.append(LinkRef(match.group("angle") or match.group("plain"), number))
            masked[start:end] = re.sub(r"[^\n]", " ", match.group("link"))
        without_links.extend(
            (number, masked_line)
            for (number, _), masked_line in zip(block, "".join(masked).split("\n"))
        )
    return links, without_links


def is_placeholder(target: str) -> bool:
    return any(token in target for token in ("<", ">", "{", "}", "$", "*", "%"))


def split_target(target: str) -> tuple[str, str]:
    target = target.strip()
    before_fragment, separator, fragment = target.partition("#")
    path_part = before_fragment.split("?", 1)[0]
    return unquote(path_part), unquote(fragment) if separator else ""


def is_external_or_absolute(path_part: str) -> bool:
    lowered = path_part.lower()
    return (
        lowered.startswith(URL_SCHEMES)
        or path_part.startswith(("/", "\\\\", "~"))
        or ABSOLUTE_WINDOWS_RE.match(path_part) is not None
    )


def resolve_markdown_target(source: Path, path_part: str) -> Path:
    normalized = path_part.replace("/", os.sep).replace("\\", os.sep)
    return (source.parent / normalized).resolve()


def github_anchors(prose: Iterable[tuple[int, str]]) -> set[str]:
    anchors: set[str] = set()
    seen: dict[str, int] = {}
    for _, line in prose:
        heading = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", line)
        if heading:
            text = re.sub(r"!?\[([^\]]+)\]\([^)]*\)", r"\1", heading.group(1))
            text = re.sub(r"<[^>]+>", "", text)
            text = "".join(ch for ch in text.lower() if ch.isalnum() or ch in " _-")
            base = text.strip().replace(" ", "-")
            if base:
                count = seen.get(base, 0)
                anchors.add(base if count == 0 else f"{base}-{count}")
                seen[base] = count + 1
        for explicit in re.finditer(r"\bid=[\"']([^\"']+)[\"']", line, re.IGNORECASE):
            anchors.add(explicit.group(1))
    return anchors


def check_anchor(
    source: Path,
    fragment: str,
    line_number: int,
    repo_root: Path,
    anchors: set[str],
    line_count: int,
) -> Finding | None:
    line_anchor = re.fullmatch(r"L(\d+)(?:-L(\d+))?", fragment, re.IGNORECASE)
    if line_anchor:
        end = int(line_anchor.group(2) or line_anchor.group(1))
        if end <= line_count:
            return None
    elif fragment in anchors or fragment.lower() in {anchor.lower() for anchor in anchors}:
        return None
    return Finding(
        "warning",
        "BROKEN_ANCHOR",
        display_path(source, repo_root),
        line_number,
        "Local Markdown anchor was not found; verify custom renderer behavior before reporting.",
        fragment,
    )


def check_links(
    path: Path,
    repo_root: Path,
    anchor_cache: dict[Path, tuple[set[str], int]],
    prose: list[tuple[int, str]],
    line_count: int,
    links: list[LinkRef],
) -> list[Finding]:
    findings: list[Finding] = []
    for link in links:
        path_part, fragment = split_target(link.target)
        if is_placeholder(link.target) or (path_part and is_external_or_absolute(path_part)):
            continue
        target = path if not path_part else resolve_markdown_target(path, path_part)
        if not within(target, repo_root):
            findings.append(
                Finding(
                    "info",
                    "OUTSIDE_REPOSITORY",
                    display_path(path, repo_root),
                    link.line,
                    "Relative link resolves outside the repository and was not followed.",
                    link.target,
                )
            )
            continue
        if not target.exists():
            findings.append(
                Finding(
                    "critical",
                    "BROKEN_LINK",
                    display_path(path, repo_root),
                    link.line,
                    "Required local Markdown target does not exist.",
                    link.target,
                )
            )
            continue
        if not fragment or not target.is_file() or target.suffix.lower() not in MARKDOWN_SUFFIXES:
            continue
        if target not in anchor_cache:
            if target == path:
                anchor_cache[target] = github_anchors(prose), line_count
            else:
                target_lines = read_lines(target)
                anchor_cache[target] = github_anchors(prose_lines(target_lines)), len(target_lines)
        anchors, target_line_count = anchor_cache[target]
        anchor_finding = check_anchor(path, fragment, link.line, repo_root, anchors, target_line_count)
        if anchor_finding:
            findings.append(anchor_finding)
    return findings


def plain_path_candidates(source: Path, raw_path: str, repo_root: Path) -> list[Path]:
    normalized = raw_path.replace("/", os.sep).replace("\\", os.sep)
    if normalized.startswith((f".{os.sep}", f"..{os.sep}")):
        return [(source.parent / normalized).resolve()]
    candidates = [(repo_root / normalized).resolve(), (source.parent / normalized).resolve()]
    return list(dict.fromkeys(candidates))


def check_plain_paths(
    path: Path, repo_root: Path, source_prose: Iterable[tuple[int, str]],
    masked_prose: Iterable[tuple[int, str]],
) -> list[Finding]:
    findings: list[Finding] = []
    for (line_number, prose), (_, without_links) in zip(source_prose, masked_prose):
        if HISTORICAL_MARKERS.search(prose):
            continue
        if REFERENCE_LINK_RE.match(prose):
            continue
        for match in PLAIN_PATH_RE.finditer(without_links):
            raw_path = match.group("path")
            if is_placeholder(raw_path):
                continue
            parts = set(Path(raw_path.replace("\\", "/")).parts)
            if parts & IGNORED_DIRS:
                continue
            candidates = plain_path_candidates(path, raw_path, repo_root)
            existing = next((candidate for candidate in candidates if candidate.exists()), None)
            if existing is None:
                findings.append(
                    Finding(
                        "warning",
                        "MISSING_PLAIN_PATH",
                        display_path(path, repo_root),
                        line_number,
                        "Conservative plain repository path did not resolve; verify whether it is illustrative or historical.",
                        raw_path,
                    )
                )
                continue
            requested_line = match.group("line")
            if requested_line and existing.is_file():
                try:
                    line_count = len(read_lines(existing))
                except OSError:
                    continue
                if int(requested_line) > line_count:
                    findings.append(
                        Finding(
                            "warning",
                            "PLAIN_PATH_LINE_RANGE",
                            display_path(path, repo_root),
                            line_number,
                            "Plain path line reference exceeds the target file length.",
                            f"{raw_path}:{requested_line}",
                        )
                    )
    return findings


def parse_unicode_range(spec: str) -> tuple[int, int]:
    normalized = spec.upper().replace("U+", "")
    match = re.fullmatch(r"([0-9A-F]{1,6})-([0-9A-F]{1,6})", normalized)
    if not match:
        raise ValueError(f"invalid Unicode range {spec!r}; expected START-END, for example 0400-04FF")
    start, end = int(match.group(1), 16), int(match.group(2), 16)
    if start > end or end > 0x10FFFF:
        raise ValueError(f"invalid Unicode range {spec!r}")
    return start, end


def check_prohibited(
    path: Path,
    repo_root: Path,
    regexes: list[re.Pattern[str]],
    ranges: list[tuple[int, int, str]],
    source_prose: Iterable[tuple[int, str]],
) -> list[Finding]:
    findings: list[Finding] = []
    for line_number, prose in source_prose:
        for pattern in regexes:
            match = pattern.search(prose)
            if match:
                findings.append(
                    Finding(
                        "warning",
                        "PROHIBITED_PATTERN",
                        display_path(path, repo_root),
                        line_number,
                        "Text matches an explicitly supplied repository-policy pattern.",
                        pattern.pattern,
                    )
                )
        for start, end, label in ranges:
            offending = next((char for char in prose if start <= ord(char) <= end), None)
            if offending:
                findings.append(
                    Finding(
                        "warning",
                        "PROHIBITED_UNICODE_RANGE",
                        display_path(path, repo_root),
                        line_number,
                        f"Text contains U+{ord(offending):04X} from an explicitly supplied prohibited range.",
                        label,
                    )
                )
    return findings


def resolve_cli_path(path: Path, repo_root: Path) -> Path:
    return path.resolve() if path.is_absolute() else (repo_root / path).resolve()


def check_indexes(
    indexes: list[Path], index_root: Path | None, repo_root: Path
) -> list[Finding]:
    findings: list[Finding] = []
    for raw_index in indexes:
        index = resolve_cli_path(raw_index, repo_root)
        if not index.is_file():
            findings.append(
                Finding("critical", "MISSING_INDEX", display_path(index, repo_root), 1, "Declared index file does not exist.")
            )
            continue
        root = resolve_cli_path(index_root, repo_root) if index_root else index.parent
        if not within(index, repo_root) or not within(root, repo_root):
            findings.append(
                Finding("critical", "INDEX_OUTSIDE_REPOSITORY", display_path(index, repo_root), 1, "Index or index root escapes the repository boundary.")
            )
            continue
        linked: set[Path] = set()
        lines = read_lines(index)
        links, _ = scan_links(prose_lines(lines), lines)
        for link in links:
            path_part, _ = split_target(link.target)
            if not path_part or is_external_or_absolute(path_part) or is_placeholder(path_part):
                continue
            target = resolve_markdown_target(index, path_part)
            if target.suffix.lower() in MARKDOWN_SUFFIXES and target.exists() and within(target, root):
                linked.add(target)
        for candidate in iter_markdown(root):
            if candidate == index:
                continue
            if candidate not in linked:
                findings.append(
                    Finding(
                        "warning",
                        "INDEX_ORPHAN",
                        display_path(candidate, repo_root),
                        1,
                        f"Markdown file is not linked from declared index {display_path(index, repo_root)}.",
                    )
                )
    return findings


def sort_findings(findings: Iterable[Finding]) -> list[Finding]:
    return sorted(
        set(findings),
        key=lambda item: (SEVERITY_ORDER[item.severity], item.path.casefold(), item.line, item.code, item.target or ""),
    )


def print_results(findings: list[Finding], scanned: list[Path], repo_root: Path, output_format: str) -> None:
    counts = {severity: sum(item.severity == severity for item in findings) for severity in SEVERITY_ORDER}
    if output_format == "json":
        payload = {
            "repo_root": str(repo_root),
            "scanned_files": [display_path(path, repo_root) for path in scanned],
            "counts": counts,
            "findings": [asdict(item) for item in findings],
        }
        print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False))
        return
    print(
        f"Documentation check: {counts['critical']} critical, {counts['warning']} warning, "
        f"{counts['info']} info; scanned {len(scanned)} Markdown file(s)."
    )
    for item in findings:
        target = f" [{item.target}]" if item.target else ""
        print(f"{item.severity.upper()} {item.code} {item.path}:{item.line} {item.message}{target}")


def exit_code(findings: list[Finding], fail_on: str) -> int:
    if fail_on == "never":
        return 0
    threshold = SEVERITY_ORDER[fail_on]
    return 1 if any(SEVERITY_ORDER[item.severity] <= threshold for item in findings) else 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    repo_root = discover_repo_root(args.repo_root)
    raw_paths = [Path(value) for value in args.paths]
    if not raw_paths:
        raw_paths = [Path("docs") if (repo_root / "docs").is_dir() else Path(".")]

    findings: list[Finding] = []
    scanned_set: set[Path] = set()
    for raw_path in raw_paths:
        resolved = resolve_cli_path(raw_path, repo_root)
        if not within(resolved, repo_root):
            findings.append(
                Finding("critical", "SCOPE_OUTSIDE_REPOSITORY", str(resolved), 1, "Requested scope escapes the repository boundary.")
            )
            continue
        if not resolved.exists():
            findings.append(
                Finding("critical", "MISSING_SCOPE", display_path(resolved, repo_root), 1, "Requested documentation scope does not exist.")
            )
            continue
        scanned_set.update(iter_markdown(resolved))

    for raw_index in args.index:
        index = resolve_cli_path(raw_index, repo_root)
        if index.is_file() and within(index, repo_root):
            scanned_set.add(index)

    try:
        regexes = [re.compile(pattern) for pattern in args.prohibited_regex]
        ranges = [(*parse_unicode_range(spec), spec) for spec in args.prohibited_range]
    except (re.error, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    anchor_cache: dict[Path, tuple[set[str], int]] = {}
    scanned = sorted(scanned_set, key=lambda path: display_path(path, repo_root).casefold())
    for path in scanned:
        try:
            lines = read_lines(path)
            prose = list(prose_lines(lines))
            links, masked_prose = scan_links(prose, lines)
            findings.extend(check_links(path, repo_root, anchor_cache, prose, len(lines), links))
            findings.extend(check_plain_paths(path, repo_root, prose, masked_prose))
            findings.extend(check_prohibited(path, repo_root, regexes, ranges, prose))
        except OSError as error:
            findings.append(
                Finding("critical", "READ_ERROR", display_path(path, repo_root), 1, f"Could not read Markdown file: {error}")
            )
    findings.extend(check_indexes(args.index, args.index_root, repo_root))
    ordered = sort_findings(findings)
    print_results(ordered, scanned, repo_root, args.format)
    return exit_code(ordered, args.fail_on)


if __name__ == "__main__":
    # python -I ignores PYTHONUTF8 and PYTHONIOENCODING, so set the output encoding here.
    for _stream in (sys.stdout, sys.stderr):
        getattr(_stream, "reconfigure", lambda **_: None)(encoding="utf-8", errors="replace")
    raise SystemExit(main())
