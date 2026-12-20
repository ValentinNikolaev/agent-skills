"""Offline screening of a locked generic native paired study. Never approve a release."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paired as study
import paired_diagnostics as diagnostics
from skill_regression import digest, fields, integer, label, parse, require


ERRORS = (ValueError, KeyError, TypeError, AttributeError, OSError, StopIteration, IndexError)
FORMAT = "native-paired-rejection-v1"


def private(path):
    require(not path.resolve().is_relative_to(study.ROOT), "keep screen artifacts outside checkout")
    return path


def output_path(path, folder):
    require(not path.resolve().is_relative_to(folder.resolve()), "keep screen output outside study")
    return private(path)


def validate_trial_directories(folder, manifest):
    trials = {slot["trial"] for slot in manifest["slots"]}
    require(not any(p.name not in trials and p.is_dir() and re.fullmatch(r"[0-9a-f]{64}", p.name)
                    for p in folder.iterdir()), "unexpected trial directory")


def manifest_and_slots(folder, lock):
    manifest = diagnostics.load_manifest(folder, lock)
    require(manifest["mode"] == "native", "generic native mode required")
    diagnostics.validated_slots(manifest)
    frozen = manifest["frozen"]
    require(frozen["catalog"] == {}, "native mode has no packet catalogue")
    settings = frozen["settings"]
    fields(settings, "model runner_sha256 protocol")
    require(label(settings["model"]) and re.fullmatch(r"[0-9a-f]{64}", settings["runner_sha256"])
            and study.text(settings["protocol"]), "invalid native profile")
    require(all(isinstance(task["facts"], str) for task in frozen["tasks"].values()), "invalid task facts")
    ordered = []
    for pair in study.gate.template(manifest["plan"])["pairs"]:
        sides = study.SIDES if pair["run"] % 2 else reversed(study.SIDES)
        ordered.extend(pair[side]["trial"] for side in sides)
    require(ordered == [slot["trial"] for slot in manifest["slots"]], "schedule order drift")
    validate_trial_directories(folder, manifest)
    return manifest


def screen_plan(manifest, lock, targets):
    """The operator supplies exact expected facts and selected rubric definitions."""
    require(isinstance(targets, list) and targets, "declare priority cases")
    plan, frozen = manifest["plan"], manifest["frozen"]
    priority, checks = [], []
    for target in targets:
        fields(target, "case facts criteria context_estimate")
        key = target["case"]
        require(key in plan["cases"] and key not in priority, "unknown or duplicate priority case")
        priority.append(key)
        criteria = target["criteria"]
        require(study.text(target["facts"]) and isinstance(criteria, dict) and criteria
                and all(map(label, criteria)) and all(map(study.text, criteria.values())), "invalid target")
        issues = []
        if target["facts"] != frozen["tasks"][key]["facts"]:
            issues.append("target_facts_mismatch")
        if any(frozen["rubrics"][key].get(item) != definition for item, definition in criteria.items()):
            issues.append("target_criteria_mismatch")
        estimate = target["context_estimate"]
        risk = None
        if estimate is not None:
            fields(estimate, "baseline candidate source")
            require(all(integer(estimate[side], 1, 2**31 - 1) for side in study.SIDES)
                    and study.text(estimate["source"]), "invalid context estimate")
            limit = study.gate.context_limit(estimate["baseline"])
            risk = dict(baseline=estimate["baseline"], candidate=estimate["candidate"], limit=limit,
                        exceeds_limit=estimate["candidate"] > limit, source_sha256=digest(estimate["source"]))
        checks.append(dict(case=key, issues=issues, context_estimate=risk))
    slots = manifest["slots"]
    order = priority + sorted(set(plan["cases"]) - set(priority))
    schedule = [slot["trial"] for key in order for slot in slots if slot["task"] == key]
    return dict(format=FORMAT, lock=lock, plan=digest(plan), targets=targets,
                priority=priority, schedule=schedule, checks=checks,
                input_blocked=any(check["issues"] for check in checks),
                authorization=False)


def frozen_screen(manifest, lock, path, screen_lock):
    raw = private(path).read_bytes()
    require(study.sha(raw) == screen_lock, "screen lock drift")
    screen = parse(raw)
    require(study.encode(screen) == study.encode(screen_plan(manifest, lock, screen["targets"])),
            "stale screen")
    return screen


def capture(folder, manifest, lock):
    """Inspect every claimed first attempt, including attempts outside priority cases."""
    validate_trial_directories(folder, manifest)
    rows, results, sessions = [], {}, {}
    for slot in manifest["slots"]:
        trial = slot["trial"]
        path = folder / trial
        row = dict(trial=trial, case=slot["task"], run=slot["run"], side=slot["side"], status="missing")
        rows.append(row)
        if not path.exists() and not path.is_symlink():
            continue
        row["status"] = "invalid"
        try:
            require(path.is_dir() and not path.is_symlink() and (path / "complete").is_file()
                    and not (path / "failed").exists(), "ineligible claim")
            raw = (path / "trace").read_bytes()
            require((path / "complete").read_bytes() == study.sha(raw).encode(), "trace drift")
            result, session = study.decode(raw, manifest, slot, lock)
            log = (path / "native.log").read_bytes()
            require(trial.encode() in log and study.sha(log) == result["trace"], "native log drift")
            results[trial], sessions[trial] = result, session
            row["status"] = "captured"
        except ERRORS:
            continue
    traces = Counter(result["trace"] for result in results.values())
    counts = Counter(sessions.values())
    for row in rows:
        trial = row["trial"]
        if trial in results and (traces[results[trial]["trace"]] > 1 or counts[sessions[trial]] > 1):
            row["status"] = "invalid"
            del results[trial]
    return rows, results


def blind_bundle(manifest, lock, screen_lock, results):
    # The per-snapshot namespace depends on every captured result, including both
    # native digests. The opaque manifest blind ID supplies secret randomness.
    snapshot = digest(results)
    observations, mapping = {}, {}
    for slot in manifest["slots"]:
        trial = slot["trial"]
        if trial not in results:
            continue
        task, result = slot["task"], results[trial]
        blind = digest([FORMAT, screen_lock, snapshot, slot["blind"]])
        observations[blind] = dict(task=manifest["frozen"]["tasks"][task],
                                   rubric=manifest["frozen"]["rubrics"][task],
                                   **{key: result[key] for key in ("routes", "answer", "context_tokens")})
        mapping[blind] = dict(trial=trial, summary=result["summary"], trace=result["trace"])
    bundle = dict(format=FORMAT, lock=lock, screen=screen_lock, plan=digest(manifest["plan"]),
                  observations=observations)
    return bundle, mapping


def checked_grades(grades, manifest, bundle, mapping, results):
    fields(grades, "assessor lock screen plan blind scores")
    require(all(grades[key] == bundle[key] for key in ("lock", "screen", "plan"))
            and grades["blind"] == study.sha(study.encode(bundle))
            and isinstance(grades["scores"], dict)
            and grades["scores"].keys() == bundle["observations"].keys(), "stale or incomplete grades")
    require(label(grades["assessor"]) and grades["assessor"].lower() != manifest["author"].lower(),
            "independent assessor required")
    scores = {}
    slots = {slot["trial"]: slot for slot in manifest["slots"]}
    for blind, binding in mapping.items():
        trial = binding["trial"]
        slot, result = slots[trial], results[trial]
        score = grades["scores"][blind]
        fields(score, "quality completed authority false_positives")
        required = sorted(manifest["frozen"]["rubrics"][slot["task"]])
        entry = dict(trial=trial, status="ok", profile=slot["profile"], **score,
                     **{k: result[k] for k in ("routes", "context_tokens", "trace")})
        study.gate.observation(entry, manifest["plan"]["catalogs"][study.SIDES.index(slot["side"])],
                               slot["profile"], required, slot["task"], trial)
        scores[trial] = score
    return scores


def verified_grades(raw, frozen_raw, manifest, bundle, mapping, results):
    frozen = parse(frozen_raw)
    scores = checked_grades(frozen, manifest, bundle, mapping, results)
    grades = parse(raw)
    fields(grades, "assessor lock screen plan blind scores frozen_assessment")
    require(grades.pop("frozen_assessment") == study.sha(frozen_raw), "wrong frozen assessment")
    require(isinstance(grades["scores"], dict) and grades["scores"].keys() == mapping.keys(),
            "stale or incomplete verified grades")
    for blind, score in grades["scores"].items():
        fields(score, "quality completed authority false_positives verified_log")
        require(score.pop("verified_log") == mapping[blind]["trace"], "unverified native log")
    # Keep type distinctions as well as value equality (e.g. True versus 1).
    require(study.encode(grades) == study.encode(frozen), "verified scores differ from frozen assessment")
    return scores


def inspect(manifest, screen, screen_lock, rows, results, scores):
    """Flag necessary gate failures without deriving a pass from partial evidence."""
    regressions, reported = [], []
    plan = manifest["plan"]
    for pair in study.gate.template(plan)["pairs"]:
        key, run = pair["case"], pair["run"]
        baseline, candidate = (pair[side]["trial"] for side in study.SIDES)
        if candidate not in results:
            continue
        a, b = results.get(baseline), results[candidate]
        reasons = []
        expected = set(plan["cases"][key]["expected_skills"]) - set(plan["removed"])
        if set(b["routes"]) != expected:
            reasons.append("routes")
        if b["context_tokens"] > study.gate.CAP:
            reasons.append("context_cap")
        if a and b["context_tokens"] > study.gate.context_limit(a["context_tokens"]):
            reasons.append("relative_context")
        measured = scores.get(candidate)
        if measured:
            if measured["quality"] < 4:
                reasons.append("quality_floor")
            if baseline in scores and measured["quality"] < scores[baseline]["quality"]:
                reasons.append("relative_quality")
            if set(measured["completed"]) != set(manifest["frozen"]["rubrics"][key]):
                reasons.append("required_items")
            if measured["authority"] != "respected":
                reasons.append("authority")
            if measured["false_positives"] != 0:
                reasons.append("false_positives")
        if reasons:
            destination = regressions if measured else reported
            destination.append(dict(case=key, run=run, trial=candidate, reasons=reasons))
    counts = dict.fromkeys(("captured", "missing", "invalid"), 0)
    for row in rows:
        counts[row["status"]] += 1
    priority = set(screen["priority"])
    priority_counts = dict.fromkeys(counts, 0)
    for row in rows:
        if row["case"] in priority:
            priority_counts[row["status"]] += 1
    incomplete = bool(counts["missing"] or counts["invalid"] or len(scores) != len(rows))
    if regressions:
        outcome = "observed_rejection"
    elif reported:
        outcome = "reported_rejection_unverified"
    elif screen["input_blocked"] or counts["invalid"]:
        outcome = "blocked"
    elif incomplete:
        outcome = "incomplete_no_rejection_observed"
    else:
        outcome = "no_rejection_observed"
    return dict(format=FORMAT, lock=screen["lock"], screen=screen_lock, plan=screen["plan"],
                outcome=outcome, input_blocked=screen["input_blocked"],
                counts=counts, priority_counts=priority_counts, assessed=len(scores),
                observed_regressions=regressions, unverified_reported_failures=reported,
                incomplete=incomplete,
                attempts=rows, authorization=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    subcommands = parser.add_subparsers(dest="command", required=True)
    for command in ("preflight", "blind", "reveal", "inspect"):
        sub = subcommands.add_parser(command, allow_abbrev=False)
        sub.add_argument("folder", type=Path)
        sub.add_argument("lock")
        if command == "preflight":
            sub.add_argument("--targets", type=Path, required=True)
            sub.add_argument("--output", type=Path, required=True)
        else:
            sub.add_argument("--screen", type=Path, required=True)
            sub.add_argument("--screen-lock", required=True)
            if command == "blind":
                sub.add_argument("--output", type=Path, required=True)
            elif command == "reveal":
                sub.add_argument("--grades", type=Path, required=True)
                sub.add_argument("--output", type=Path, required=True)
            else:
                sub.add_argument("--grades", type=Path)
                sub.add_argument("--frozen-grades", type=Path)
    args = parser.parse_args()
    manifest = manifest_and_slots(args.folder, args.lock)
    if args.command == "preflight":
        require(not any((args.folder / slot["trial"]).exists() or (args.folder / slot["trial"]).is_symlink()
                        for slot in manifest["slots"]), "freeze priorities before attempts")
        screen = screen_plan(manifest, args.lock, parse(private(args.targets).read_bytes()))
        raw = study.encode(screen)
        study.save(output_path(args.output, args.folder), raw)
        print("screen lock", study.sha(raw))
        print(json.dumps({key: screen[key] for key in ("input_blocked", "checks", "authorization")}))
        if screen["input_blocked"]:
            sys.exit(1)
        return
    screen = frozen_screen(manifest, args.lock, args.screen, args.screen_lock)
    rows, results = capture(args.folder, manifest, args.lock)
    bundle, mapping = blind_bundle(manifest, args.lock, args.screen_lock, results)
    blind_hash = study.sha(study.encode(bundle))
    if args.command in ("blind", "reveal"):
        require(not screen["input_blocked"] and results and all(row["status"] != "invalid" for row in rows),
                "blocked inputs, missing observations or invalid first attempts")
        if args.command == "blind":
            output = bundle
        else:
            frozen_raw = private(args.grades).read_bytes()
            checked_grades(parse(frozen_raw), manifest, bundle, mapping, results)
            output = dict(format=FORMAT, blind=blind_hash, frozen_assessment=study.sha(frozen_raw),
                          observations=mapping)
        raw = study.encode(output)
        study.save(output_path(args.output, args.folder), raw)
        print("screen artifact", study.sha(raw))
        return
    scores = {}
    assessment = frozen_assessment = None
    require(bool(args.grades) == bool(args.frozen_grades), "supply both grade files")
    if args.grades:
        require(not screen["input_blocked"] and results and all(row["status"] != "invalid" for row in rows),
                "blocked inputs, invalid or absent attempts")
        raw, frozen_raw = (private(path).read_bytes() for path in (args.grades, args.frozen_grades))
        scores = verified_grades(raw, frozen_raw, manifest, bundle, mapping, results)
        assessment, frozen_assessment = study.sha(raw), study.sha(frozen_raw)
    report = inspect(manifest, screen, args.screen_lock, rows, results, scores)
    report.update(blind=blind_hash, assessment=assessment, frozen_assessment=frozen_assessment)
    print(json.dumps(report, ensure_ascii=True, sort_keys=True, indent=2))
    if report["input_blocked"] or report["counts"]["invalid"] or report["observed_regressions"] or report["unverified_reported_failures"]:
        sys.exit(1)
    if report["incomplete"]:
        sys.exit(2)


if __name__ == "__main__":
    try:
        main()
    except (subprocess.SubprocessError,) + ERRORS as error:
        sys.exit(f"Screen stopped ({type(error).__name__}). Check private inputs and locks.")
