#!/usr/bin/env python3
"""Measure the frozen v54 and candidate standard Python review routes offline.

The route is the serialized-input evaluator scenario in the frozen 55A README.
Update EXTRA_READS/EXTRA_SECTIONS if a candidate adds compulsory material.
Moving compulsory text to another path must add that path here.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "docs/experiments/code-review-v55/route-cost-v54.json"
EXTRA_READS: tuple[str, ...] = ()
EXTRA_SECTIONS: tuple[tuple[str, str], ...] = ()


def words(path: str) -> int:
    target = (ROOT / path).resolve()
    if not target.is_file() or not target.is_relative_to(ROOT):
        raise ValueError(f"missing route file: {path}")
    return len(target.read_text(encoding="utf-8-sig").split())


def section_words(path: str, heading: str) -> int:
    source = (ROOT / path).read_text(encoding="utf-8-sig")
    matches = list(re.finditer(r"(?m)^## " + re.escape(heading) + r"\r?\n", source))
    if len(matches) != 1:
        raise ValueError(f"missing or ambiguous route section: {path}#{heading}")
    start = matches[0].start()
    end = re.search(r"(?m)^## ", source[matches[0].end():])
    stop = matches[0].end() + end.start() if end else len(source)
    return len(source[start:stop].split())


def measure() -> dict:
    base = json.loads(BASELINE.read_text(encoding="utf-8"))
    files = [entry["path"] for group in ("common", "standard_mandatory",
             "controller_mandatory", "repository_mandatory") for entry in base[group]]
    files.extend(EXTRA_READS)
    if len(files) != len(set(files)):
        raise ValueError("duplicate mandatory route file")
    sections = [(base["conditional_applicable"]["path"], row["section"])
                for row in base["conditional_applicable"]["sections"]]
    sections.extend(EXTRA_SECTIONS)
    if len(sections) != len(set(sections)):
        raise ValueError("duplicate mandatory route section")
    file_rows = [{"path": path, "words": words(path)} for path in files]
    section_rows = [{"path": path, "section": heading,
                     "words": section_words(path, heading)} for path, heading in sections]
    skill = (ROOT / "agent-plugins/skills/code-review/SKILL.md").read_text(encoding="utf-8-sig")
    frontmatter = re.match(r"(?s)\A---\r?\n.*?\r?\n---\r?\n", skill)
    if not frontmatter:
        raise ValueError("missing skill frontmatter")
    finder = "agent-plugins/skills/code-review/references/finder-and-verifier.md"
    core = len(skill[frontmatter.end():].split()) + words(finder)
    full = sum(row["words"] for row in file_rows + section_rows)
    return {"scenario": "standard Python serialized-input evaluator in this repository",
            "baseline_sha": base["base_sha"], "baseline_core_words": base["comparable_core_words"],
            "baseline_full_words": base["entire_standard_route_words"],
            "candidate_core_words": core, "core_ceiling": 4441,
            "candidate_full_words": full, "full_ceiling": 10759,
            "core_pass": core <= 4441, "full_pass": full <= 10759,
            "files": file_rows, "sections": section_rows,
            "limits": ["whitespace words, not model tokens", "one declared first-pass route; runtime rereads unknown"]}


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
