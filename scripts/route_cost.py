#!/usr/bin/env python3
"""Offline route/context cost report. No model calls or release side effects.

Input is JSON with schema_version=1, skill_dir, routes, and optional attempts.
Each route names a role, mode, mandatory and loaded conditional files (paths
relative to skill_dir). Reads are explicit events; static links do not imply a
runtime read. Attempts use the review-retrospective run-contract usage fields.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path


def _file(root: Path, name: str) -> Path:
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError(f"missing or out-of-skill file: {name}")
    return path


def _words(root: Path, names: set[str]) -> int:
    return sum(len(_file(root, name).read_text(encoding="utf-8-sig").split()) for name in names)


def _body_parts(root: Path, name: str) -> tuple[int, int]:
    text = _file(root, name).read_text(encoding="utf-8-sig")
    lines = text.splitlines(keepends=True)
    if lines and lines[0].strip() == "---":
        for end in range(1, len(lines)):
            if lines[end].strip() == "---":
                return len("".join(lines[end + 1:]).split()), len("".join(lines[:end + 1]).split())
    return len(text.split()), 0


def report(data: dict, base: Path) -> dict:
    if data.get("schema_version") != 1:
        raise ValueError("schema_version must be 1")
    root = (base / data["skill_dir"]).resolve()
    if not root.is_dir():
        raise ValueError("skill_dir is missing")
    if not data.get("routes"):
        raise ValueError("at least one route is required")
    catalogue = data.get("catalogue", "agents/openai.yaml")
    body = data.get("body", "SKILL.md")
    body_words, frontmatter_words = _body_parts(root, body)
    routes = []
    all_reads: list[str] = []
    execution_route_words = 0
    for route in data["routes"]:
        mandatory = set(route.get("mandatory", [])) | {catalogue, body}
        conditional = set(route.get("conditional_loaded", []))
        unique = mandatory | conditional
        reads = route.get("reads", []) + route.get("recovery_reads", [])
        for name in unique | set(reads):
            _file(root, name)
        all_reads.extend(reads)
        execution_route_words += _words(root, unique)
        verified = route.get("route_verified") is True and not (set(reads) - unique)
        routes.append({"role": route["role"], "mode": route["mode"],
                       "route_verified": verified,
                       "undeclared_reads": sorted(set(reads) - unique),
                       "catalogue_words": _words(root, {catalogue}),
                       "body_words": body_words,
                       "body_frontmatter_words": frontmatter_words,
                       "mandatory_reference_words": _words(root, mandatory - {catalogue, body}),
                       "comparable_core_words": body_words + _words(root, mandatory - {catalogue, body}),
                       "conditional_reference_words": _words(root, conditional - mandatory),
                       "declared_route_words": _words(root, unique),
                       "complete_route_words": _words(root, unique) if verified else None,
                       "observed_read_words": _words(root, set(reads)) if reads else None,
                       "observed_repeated_read_words": sum(
                           _words(root, {name}) for name in reads) - _words(root, set(reads)) if reads else None,
                       "recovery_reads": route.get("recovery_reads", []),
                       "files": sorted(unique)})
    attempts = data.get("attempts", [])
    observed = {key: 0 for key in ("input_tokens", "cached_input_tokens", "output_tokens", "elapsed_seconds")}
    known = {key: True for key in observed}
    ids = {row["run_id"] for row in attempts}
    if len(ids) != len(attempts):
        raise ValueError("duplicate run_id")
    # A parent total already includes its child totals. Use maximal records only.
    selected = [row for row in attempts if row.get("parent_run_id") not in ids]
    for row in selected:
        if any(child.get("parent_run_id") == row["run_id"] for child in attempts) and row.get("includes_children") is not True:
            raise ValueError(f"parent {row['run_id']} must explicitly include children")
    for row in selected:
        usage = row.get("usage") or {}
        timing = row.get("timing") or {}
        for key in observed:
            value = timing.get(key) if key == "elapsed_seconds" else usage.get(key)
            if value is None:
                known[key] = False
            elif (not isinstance(value, (int, float)) or isinstance(value, bool)
                  or not math.isfinite(value) or value < 0):
                raise ValueError(f"invalid {key} in {row['run_id']}")
            else:
                observed[key] += value
        if (usage.get("input_tokens") is not None and usage.get("cached_input_tokens") is not None
                and usage["cached_input_tokens"] > usage["input_tokens"]):
            raise ValueError(f"cached input exceeds input in {row['run_id']}")
    totals = {key: observed[key] if known[key] and selected else None for key in observed}
    completions = sum(row.get("completed") is True for row in selected)
    return {"schema_version": 1, "routes": routes,
            "execution": {"declared_route_words": execution_route_words,
                          "complete_route_words": execution_route_words if all(r["route_verified"] for r in routes) else None,
                          "observed_read_words": sum(_words(root, {name}) for name in all_reads) if all_reads else None,
                          "repeated_read_words": sum(_words(root, {name}) for name in all_reads) - _words(root, set(all_reads)) if all_reads else None},
            "observed": totals, "attempts": len(attempts), "completed": completions,
            "per_completion": {key: value / completions if value is not None and completions else None
                               for key, value in totals.items()},
            "limits": ["word counts are not token estimates",
                       "static route inputs are declared; runtime reads require observed events"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(report(json.loads(args.input.read_text(encoding="utf-8")),
                                args.input.resolve().parent), indent=2))
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        print(f"route_cost: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
