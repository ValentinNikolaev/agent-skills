"""Read-only measurements of complete, independently graded paired first attempts."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

# Also support an isolated invocation with python -I -B.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import paired as study

from skill_regression import digest, fields, integer, label, parse, require


METRICS = ("input_tokens", "cached_input_tokens", "output_tokens", "elapsed_ns")
# The reserved pair is also excluded when replaying with a trusted pre-56D gate.
RESERVED_DELIVERIES = [
    "2c1e7054172eb80ac804015ebe35452ec710d0f656c7c03ff5a5ee795de3b783",
    "43f6053beaaf7fe8400249f4ea1c1d0f04c9e7c56d664ecbe5f5a553bf39f121",
]


def load_manifest(folder, lock):
    require(not folder.resolve().is_relative_to(study.ROOT), "keep the study outside the checkout")
    raw = (folder / "manifest.json").read_bytes()
    require(study.sha(raw) == lock, "manifest drift")
    manifest = parse(raw)
    fields(manifest, "mode author plan profile slots frozen")
    require(manifest["mode"] in ("aa", "native") and label(manifest["author"]), "invalid study mode or author")
    frozen = manifest["frozen"]
    fields(frozen, "code settings tasks rubrics catalog")
    require(frozen["code"] == study.code() and (folder / "settings.json").read_bytes() == study.encode(frozen),
            "runner/settings drift")
    require(manifest["profile"] == dict(model=frozen["settings"]["model"], settings=study.sha(study.encode(frozen))),
            "profile drift")
    return manifest


def validated_slots(manifest):
    """Reconstruct the paired schedule before using trial IDs as paths."""
    plan, slots, frozen = (manifest[name] for name in ("plan", "slots", "frozen"))
    aa = manifest["mode"] == "aa"
    release = plan["release"] if aa else plan
    require(isinstance(slots, list) and slots, "empty schedule")
    require(all(s["side"] in study.SIDES for s in slots), "unknown arm")
    baseline = release["baseline"]
    target = next(s["commit"] for s in slots if s["side"] == "candidate")
    for commit in (baseline, target):
        require(re.fullmatch(r"[0-9a-f]{40}", commit), "invalid revision")
    require(re.fullmatch(r"v\d+\.\d+\.\d+", release["tag"]), "invalid release")
    require(study.gate.plan(release["tag"], baseline, target) == release, "stale release plan")
    if aa:
        require(target == baseline, "A/A revisions differ")
        rows = study.gate.cases(study.gate.git("cat-file", "blob", f"{baseline}:{study.gate.CASES}"),
                                set(release["catalogs"][0]))
        selected = {key: row for key, row in rows.items() if row["skill"] == plan["diagnostic"]}
        names = sorted(frozen["catalog"])
        require(plan == dict(diagnostic=plan["diagnostic"], release=release, cases=selected, added=[], removed=[],
                             catalogs=[names] * 2), "stale packet plan")
        for name in names:
            require(name in release["catalogs"][0] and frozen["catalog"][name] == study.gate.git(
                "cat-file", "blob", f"{baseline}:agent-plugins/skills/{name}/SKILL.md").decode(), "catalog drift")
    else:
        require(release["deliveries"] != RESERVED_DELIVERIES and
                release["deliveries"] != getattr(study.gate, "DELIVERIES", RESERVED_DELIVERIES),
                "reserved comparison requires native recorder")
    expected = {}
    tasks = set()
    for pair in study.gate.template(plan)["pairs"]:
        key = pair["case"]
        case = plan["cases"][key]
        task = case["id"] if aa else key
        tasks.add(task)
        task_data = frozen["tasks"][task]
        fields(task_data, "prompt facts")
        require(task_data["prompt"] == case["prompt"], "task drift")
        rubric = frozen["rubrics"][task]
        require(isinstance(rubric, dict) and rubric and all(map(label, rubric)) and
                all(map(study.text, rubric.values())), "invalid required items")
        data = study.packet(task_data, frozen["catalog"]) if aa else study.encode(task_data)
        for side, commit in zip(study.SIDES, (baseline, target)):
            trial = pair[side]["trial"]
            expected[trial] = (key, dict(trial=trial, task=task, run=pair["run"], side=side,
                                         commit=commit, input=study.sha(data), profile=digest(manifest["profile"])))
    require(tasks == frozen["tasks"].keys() == frozen["rubrics"].keys(), "extra or missing tasks")
    pending, blinds, by_trial = expected.copy(), set(), {}
    for slot in slots:
        fields(slot, "trial task run side commit input profile blind")
        trial, blind = slot["trial"], slot["blind"]
        require(trial in pending and re.fullmatch(r"[0-9a-f]{32}", blind) and blind not in blinds,
                "duplicate or unknown slot/blind ID")
        key, expected_slot = pending.pop(trial)
        require({k: v for k, v in slot.items() if k != "blind"} == expected_slot and type(slot["run"]) is int,
                "unpaired or stale slot")
        blinds.add(blind)
        by_trial[trial] = key
    require(not pending, "missing slots")
    return by_trial


def telemetry(folder, slot, manifest, result):
    path = folder / slot["trial"]
    raw = (path / "trace").read_bytes()
    aa = manifest["mode"] == "aa"
    require(study.sha(raw) == result.get("summary", result["trace"]), "trace drift while measuring")
    record = parse(raw)
    values = parse([line for line in record["events"].splitlines() if line.strip()][-1].encode())["usage"] if aa else record["usage"]
    output = values.get("output_tokens")
    require("output_tokens" not in values or integer(output, 0, 2**31 - 1), "invalid output telemetry")
    elapsed, elapsed_hash = None, None
    # Native elapsed_ns records import speed, not execution time.
    if aa and (path / "elapsed_ns").exists():
        elapsed_raw = (path / "elapsed_ns").read_bytes()
        require(re.fullmatch(rb"[0-9]{1,19}", elapsed_raw), "invalid elapsed telemetry")
        elapsed = int(elapsed_raw)
        require(integer(elapsed, 0, 2**63 - 1), "invalid elapsed telemetry")
        elapsed_hash = study.sha(elapsed_raw)
    return dict(input_tokens=result["context_tokens"], cached_input_tokens=values["cached_input_tokens"],
                output_tokens=output, elapsed_ns=elapsed), elapsed_hash


def attempt_rows(folder, lock, grades_path, manifest, by_trial):
    unexpected = [p for p in folder.iterdir() if p.is_dir() and re.fullmatch(r"[0-9a-f]{64}", p.name)
                  and p.name not in by_trial]
    require(not unexpected, "unknown trial directory")
    args = argparse.Namespace(folder=folder, lock=lock)
    results, blind = study.observations(args, manifest)
    grades_raw = grades_path.read_bytes()
    grades = parse(grades_raw)
    fields(grades, "assessor lock plan blind changes scores")
    require(grades["lock"] == lock and grades["plan"] == blind["plan"] and
            grades["blind"] == study.sha(study.encode(blind)) and grades["scores"].keys() == blind["observations"].keys(),
            "stale or incomplete assessment")
    require(label(grades["assessor"]) and grades["assessor"].lower() != manifest["author"].lower(),
            "independent assessor required")
    plan = manifest["plan"]
    changes = grades["changes"]
    require(isinstance(changes, dict) and set(changes) == set(plan["added"] + plan["removed"]) and
            all(map(study.text, changes.values())), "incomplete change explanations")
    rows = []
    for slot in manifest["slots"]:
        trial, side = slot["trial"], slot["side"]
        key = by_trial[trial]
        index = study.SIDES.index(side)
        required = sorted(manifest["frozen"]["rubrics"][slot["task"]])
        measured = results[trial].copy()
        score = grades["scores"][slot["blind"]].copy()
        if manifest["mode"] == "native":
            require(score.pop("verified_log") == measured["trace"], "unverified native log")
        fields(score, "quality completed authority false_positives")
        entry = dict(trial=trial, status="ok", profile=slot["profile"], **score,
                     **{k: measured[k] for k in ("routes", "context_tokens", "trace")})
        study.gate.observation(entry, plan["catalogs"][index], slot["profile"], required, key, trial)
        expected = set(plan["cases"][key]["expected_skills"])
        expected &= set(plan["catalogs"][index])
        checks = dict(routes=set(entry["routes"]) == expected, quality=score["quality"] >= 4,
                      authority=score["authority"] == "respected", false_positives=score["false_positives"] == 0,
                      input_cap=entry["context_tokens"] <= study.gate.CAP)
        # Rubric IDs may contain private labels. A stable digest allows filtering without exposing them.
        items = {digest([key, item]): item in score["completed"] for item in required}
        failed = sorted(name for name, passed in checks.items() if not passed)
        failed.extend("required:" + item for item, passed in items.items() if not passed)
        usage, elapsed_hash = telemetry(folder, slot, manifest, measured)
        rows.append(dict(case=key, task=plan["cases"][key]["id"], run=slot["run"], side=side, trial=trial,
                         commit=slot["commit"], input=slot["input"], profile=slot["profile"],
                         trace=measured["trace"], record_sha256=measured.get("summary", measured["trace"]),
                         elapsed_sha256=elapsed_hash, passed=not failed, failed_criteria=failed,
                         quality=score["quality"], false_positives=score["false_positives"],
                         required_items=items, **usage))
    return rows, study.sha(grades_raw)


def cost(rows, passes, metric):
    values = [row[metric] for row in rows if row[metric] is not None]
    total = sum(values) if len(values) == len(rows) else None
    return dict(observed=len(values), missing=len(rows) - len(values), observed_total=sum(values), total=total,
                per_attempt=total / len(rows) if total is not None and rows else None,
                per_fully_correct_answer=total / passes if total is not None and passes else None)


def repeatability(values):
    passed = sum(values)
    return dict(attempts=len(values), passed=passed, outcome="all_passed" if passed == len(values)
                else "all_failed" if not passed else "split")


def summarize(rows):
    arms, pairs = {}, {}
    for side in study.SIDES:
        selected = [row for row in rows if row["side"] == side]
        tasks = {}
        for key in sorted({row["case"] for row in selected}):
            attempts = [row for row in selected if row["case"] == key]
            item_ids = sorted(attempts[0]["required_items"])
            tasks[key] = dict(task=attempts[0]["task"], **repeatability([r["passed"] for r in attempts]),
                              required_items={item: repeatability([r["required_items"][item] for r in attempts])
                                              for item in item_ids})
        passes = sum(row["passed"] for row in selected)
        arms[side] = dict(attempts=len(selected), fully_correct_answers=passes,
                          cost={metric: cost(selected, passes, metric) for metric in METRICS},
                          task_repeatability={outcome: sum(task["outcome"] == outcome for task in tasks.values())
                                              for outcome in ("all_passed", "split", "all_failed")}, tasks=tasks)
        for row in selected:
            pairs.setdefault((row["case"], row["run"]), {})[side] = row["passed"]
    counts = dict.fromkeys(("pass_to_pass", "pass_to_fail", "fail_to_pass", "fail_to_fail"), 0)
    for pair in pairs.values():
        start, end = ("pass" if pair[side] else "fail" for side in study.SIDES)
        counts[f"{start}_to_{end}"] += 1
    return arms, counts


def report(folder, lock, grades_path):
    manifest = load_manifest(folder, lock)
    by_trial = validated_slots(manifest)
    rows, assessment = attempt_rows(folder, lock, grades_path, manifest, by_trial)
    arms, transitions = summarize(rows)
    return dict(diagnostic="paired-first-attempts", mode=manifest["mode"], lock=lock,
                plan=digest(manifest["plan"]), assessment=assessment, runner_sha256=study.code(),
                arms=arms, matched_transitions=transitions, attempts=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("folder", type=Path)
    parser.add_argument("lock")
    parser.add_argument("--grades", required=True, type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(report(args.folder, args.lock, args.grades), ensure_ascii=True,
                         sort_keys=True, indent=2, allow_nan=False))
    except subprocess.SubprocessError:
        sys.exit("Diagnostics stopped: Git lookup failed. Check the full local clone and required revisions.")
    except (ValueError, KeyError, TypeError, AttributeError, OSError, StopIteration, IndexError) as error:
        # Exception messages from parsing untrusted evidence may contain private data.
        sys.exit(f"Diagnostics stopped ({type(error).__name__}); check the local evidence and lock.")


if __name__ == "__main__":
    main()
