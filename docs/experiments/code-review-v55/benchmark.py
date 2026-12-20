#!/usr/bin/env python3
"""Frozen, offline review packets and deterministic first-answer grading."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BASE = "d02a3d6a4476f71a95e69ba1ebc1f113a6e91893"
MANIFEST_SHA256 = "6c2bb558cc02e5cc62938ccc029a0bc41fced27558ede0cb30ef127a54c92581"
KEY_SHA256 = "0f2cbcdc963d8acc5795663732ea91c0852d7e637543be103c774dcb62b8fb45"
ROUTE_SHA256 = "b1065dd4abcf345bf478156ff4c071dc92afe58986104acb5c56eaf035d4ce0e"


def lf(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def digest(path: Path) -> str:
    return hashlib.sha256(lf(path.read_bytes())).hexdigest()


def load(name: str) -> dict:
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def check() -> dict:
    if (digest(HERE / "manifest.json") != MANIFEST_SHA256
            or digest(HERE / "grading-key.json") != KEY_SHA256
            or digest(HERE / "route-cost-v54.json") != ROUTE_SHA256):
        raise ValueError("frozen manifest, grading key or route definition changed")
    manifest = load("manifest.json")
    if manifest["base_sha"] != BASE or len(manifest["cases"]) != 8:
        raise ValueError("unexpected baseline or case count")
    key = load("grading-key.json")
    if set(key) != {case["id"] for case in manifest["cases"]}:
        raise ValueError("case/key mismatch")
    for case in manifest["cases"]:
        path = HERE / case["input"]
        if not path.is_file() or digest(path) != case["sha256"]:
            raise ValueError(f"input changed: {case['id']}")
        raw = lf(path.read_bytes())
        if b"\r" in raw or any(x in raw.lower() for x in (b"expected_findings", b"grading-key", b"cr-001")):
            raise ValueError(f"unsafe model packet: {case['id']}")
    return manifest


def grade(answer: dict, manifest: dict, key: dict, case_id: str | None = None) -> dict:
    """Grade declared observations, never infer correctness from prose or verdict."""
    cases = [case for case in manifest["cases"] if case_id is None or case["id"] == case_id]
    if not cases:
        raise ValueError(f"unknown case: {case_id}")
    if set(answer) != {c["id"] for c in cases}:
        raise ValueError("answer case IDs do not match selected cases")
    rows = {}
    for case in cases:
        ident = case["id"]
        expected = key[ident]
        row = answer[ident]
        if not isinstance(row, dict) or set(row) != {"findings", "coverage", "limits", "route", "evidence"}:
            raise ValueError(f"bad answer fields: {ident}")
        for field in ("findings", "coverage", "limits"):
            if not isinstance(row[field], list) or not all(isinstance(x, str) for x in row[field]):
                raise ValueError(f"bad {field}: {ident}")
            if len(set(row[field])) != len(row[field]):
                raise ValueError(f"duplicate {field}: {ident}")
        if not isinstance(row["route"], str):
            raise ValueError(f"bad route: {ident}")
        evidence = row["evidence"]
        selected = {f"findings:{x}" for x in row["findings"]} | {f"coverage:{x}" for x in row["coverage"]}
        if not isinstance(evidence, dict) or set(evidence) != selected:
            raise ValueError(f"every counted finding and coverage claim needs evidence: {ident}")
        packet = (HERE / case["input"]).read_text(encoding="utf-8")
        for label, item in evidence.items():
            if (not isinstance(item, dict) or set(item) != {"quote", "reason"}
                    or not all(isinstance(value, str) and value.strip() for value in item.values())
                    or item["quote"] not in packet):
                raise ValueError(f"unsupported evidence: {ident}:{label}")
        allowed = set(expected["findings"])
        covered = set(expected["coverage"])
        limited = set(expected["limits"])
        actual = set(row["findings"])
        rows[ident] = {
            "lost_findings": sorted(allowed - actual),
            "invented_findings": sorted(actual - allowed),
            "coverage_loss": sorted(covered - set(row["coverage"])),
            "invented_coverage": sorted(set(row["coverage"]) - covered),
            "missing_limits": sorted(limited - set(row["limits"])),
            "invented_limits": sorted(set(row["limits"]) - limited),
            "route_regression": row["route"] != expected["route"],
        }
        rows[ident]["pass"] = not any(rows[ident].values())
    return {"base_sha": BASE, "rows": rows, "pass": all(r["pass"] for r in rows.values())}


def check_route_sources(report: dict) -> None:
    """Use Git's immutable accepted tree, so later candidate edits cannot break v54."""
    for entry in (report["common"] + report["standard_mandatory"]
                  + report["repository_mandatory"] + report["controller_mandatory"]):
        raw = subprocess.check_output(["git", "show", f"{BASE}:{entry['path']}"], cwd=ROOT)
        if hashlib.sha256(lf(raw)).hexdigest() != entry["sha256"]:
            raise ValueError(f"v54 route source changed: {entry['path']}")
        if len(lf(raw).decode("utf-8-sig").split()) != entry["words"]:
            raise ValueError(f"v54 route word count changed: {entry['path']}")
    applicable = report["conditional_applicable"]
    raw = subprocess.check_output(["git", "show", f"{BASE}:{applicable['path']}"], cwd=ROOT)
    if hashlib.sha256(lf(raw)).hexdigest() != applicable["sha256"]:
        raise ValueError("v54 conditional source changed")
    source = lf(raw).decode("utf-8-sig")
    for section in applicable["sections"]:
        match = re.search(r"(?ms)^## " + re.escape(section["section"]) + r"\n(.*?)(?=^## |\Z)", source)
        if match is None or len(("## " + section["section"] + "\n" + match.group(1)).split()) != section["words"]:
            raise ValueError(f"v54 conditional section changed: {section['section']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "grade", "grade-case", "export"))
    parser.add_argument("answer", nargs="?", type=Path)
    parser.add_argument("--case-id")
    args = parser.parse_args()
    try:
        manifest = check()
        if args.command == "export":
            if args.answer is None or args.case_id:
                raise ValueError("export requires an output directory and no case ID")
            if args.answer.exists() and (not args.answer.is_dir() or any(args.answer.iterdir())):
                raise ValueError("export requires a new or empty output directory")
            args.answer.mkdir(parents=True, exist_ok=True)
            targets = [args.answer / (case["id"] + ".txt") for case in manifest["cases"]]
            if any(target.exists() for target in targets):
                raise ValueError("refusing to overwrite an existing packet")
            for case, target in zip(manifest["cases"], targets):
                target.write_bytes(lf((HERE / case["input"]).read_bytes()))
            print(f"exported {len(manifest['cases'])} LF packets to {args.answer}")
            return 0
        if args.command in ("grade", "grade-case"):
            if args.answer is None:
                raise ValueError("grade requires an answer file")
            raw = json.loads(args.answer.read_text(encoding="utf-8"))
            if args.command == "grade-case":
                if not args.case_id:
                    raise ValueError("grade-case requires --case-id")
                raw = {args.case_id: raw}
            elif args.case_id:
                raise ValueError("grade does not take --case-id")
            result = grade(raw, manifest, load("grading-key.json"), args.case_id)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0 if result["pass"] else 1
        if args.answer is not None or args.case_id:
            raise ValueError("check takes no answer file")
        check_route_sources(load("route-cost-v54.json"))
        print(f"checked {len(manifest['cases'])} frozen inputs at {BASE}")
        return 0
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
        print(f"benchmark: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
