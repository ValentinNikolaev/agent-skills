"""Resolve the controlling session's review preference to a model and effort."""

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys


# Ordered choices let the controller restrict the selection to its host catalog.
ROUTES = {
    "economy": ("medium", ("gpt-6.1-terra", "gpt-6-luna", "gpt-6.1-sol",
                           "gpt-6-sol", "gpt-6-astra", "gpt-6.2-astra", "gpt-6.2-sol",
                           "gpt-5.6-sol", "gpt-5.6-luna", "gpt-5.6-terra")),
    "balanced": ("medium", ("gpt-6.1-sol", "gpt-6.2-sol", "gpt-6-astra",
                            "gpt-6.2-astra", "gpt-6-sol", "gpt-6.1-terra", "gpt-6-luna",
                            "gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna")),
    "thorough": ("high", ("gpt-6-astra", "gpt-6.2-astra", "gpt-6.2-sol",
                          "gpt-6.1-sol", "gpt-6-sol", "gpt-6.1-terra", "gpt-6-luna",
                          "gpt-5.6-terra", "gpt-5.6-sol", "gpt-5.6-luna")),
}
TESTED = frozenset(model for _, candidates in ROUTES.values() for model in candidates)
GPT_ID = re.compile(r"gpt-(\d+)(?:\.(\d+))?(?:-([a-z]+(?:-pro)?))?")


def select(level, available, model=None, effort=None):
    default_effort, candidates = ROUTES[level]
    choices = (model,) if model else candidates
    for candidate in choices:
        if candidate in available:
            return {"level": level, "model": candidate, "effort": effort or default_effort}
    raise ValueError(f"No available model matches {', '.join(choices)}")


def generation(match):
    return int(match[1]), int(match[2] or 0)


def catalog_candidates(catalog):
    models = catalog.get("models") if isinstance(catalog, dict) else None
    if not isinstance(models, list) or not models:
        raise ValueError("missing or empty models list")
    visible = set()
    upgrades = {}
    for model in models:
        if not isinstance(model, dict) or not isinstance(model.get("slug"), str):
            raise ValueError("missing model ID")
        slug = model["slug"]
        if model.get("visibility") == "list":
            visible.add(slug)
        elif not isinstance(model.get("visibility"), str):
            raise ValueError("missing model visibility")
        upgrade = model.get("upgrade")
        if slug in TESTED and isinstance(upgrade, dict) and isinstance(upgrade.get("model"), str):
            upgrades.setdefault(upgrade["model"], []).append(slug)
    if not visible:
        raise ValueError("catalog has no listed models")
    return successors(visible, upgrades)


def successors(visible, upgrades):
    latest = {}
    for slug in TESTED:
        match = GPT_ID.fullmatch(slug)
        if not match:
            continue
        family = match[3]
        latest[family] = max(latest.get(family, (0, 0)), generation(match))

    candidates = []
    for slug in sorted(visible - TESTED):
        if slug in upgrades:
            reason = "catalog upgrade from " + ", ".join(sorted(upgrades[slug]))
        else:
            match = GPT_ID.fullmatch(slug)
            if not match:
                continue
            version, family = generation(match), match[3]
            if family is None and version > max(latest.values()):
                reason = "newer numbered GPT generation"
            elif family and family in latest and version > latest[family]:
                reason = "newer generation of the tested " + family + " family"
            elif (family and family not in latest and version >= max(latest.values())
                  and (family == "pro" or family.removesuffix("-pro") in latest)):
                reason = "unbenchmarked Pro tier in the current or a newer GPT generation"
            else:
                continue
        candidates.append({"model": slug, "reason": reason})
    return candidates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--level", choices=ROUTES)
    parser.add_argument("--available", nargs="+", help="Model IDs offered by the review host")
    parser.add_argument("--model", help="Exact model requested by the user")
    parser.add_argument("--effort", help="Explicit effort supported by the selected model")
    parser.add_argument("--check-catalog", action="store_true", help="Report unbenchmarked GPT successors")
    parser.add_argument("--catalog", type=Path, help="Use a saved Codex catalog for the check")
    args = parser.parse_args()
    if args.check_catalog:
        if args.level or args.model or args.effort or args.available:
            parser.error("check the catalog separately from selecting a review model")
        try:
            if args.catalog:
                data = args.catalog.read_text(encoding="utf-8-sig")
            else:
                cli = shutil.which("codex") or shutil.which("codex.cmd")
                if not cli:
                    raise ValueError("Codex CLI unavailable")
                data = subprocess.run([cli, "debug", "models"], check=True, capture_output=True,
                                      timeout=30).stdout.decode("utf-8-sig")
            candidates = catalog_candidates(json.loads(data))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            parser.exit(2, f"Could not check the model catalog: {exc}\n")
        print(json.dumps({"candidates": candidates}))
        return
    if args.catalog or not args.level or not args.available:
        parser.error("selecting a review model requires --level and --available; use --check-catalog for discovery")
    try:
        route = select(args.level, args.available, args.model, args.effort)
    except ValueError as exc:
        parser.exit(2, f"{exc}\n")
    candidates = successors(set(args.available), {})
    if candidates:
        route["candidates"] = candidates
    print(json.dumps(route))


if __name__ == "__main__":
    # python -I ignores PYTHONUTF8 and PYTHONIOENCODING, so set the output encoding here.
    for _stream in (sys.stdout, sys.stderr):
        getattr(_stream, "reconfigure", lambda **_: None)(encoding="utf-8", errors="replace")
    main()
