"""Search archived first-attempt observations offline, without grading them."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys


SCHEMA = "first-attempt-history-v1"
STATUSES = ("pass", "fail", "unknown")
SOURCE_STATUSES = ("assessed", "partial", "missing")
NEXT_CHECKS = {
    "routes": "Compare the recorded route with the expected skills and available catalog.",
    "quality": "Inspect the first answer against the original grading rubric.",
    "required": "Locate the hashed requirement in the original rubric and inspect its evidence.",
    "authority": "Compare the observed actions with the original authorization.",
    "false_positives": "Check the reported findings against the original evidence.",
    "input_cap": "Inspect recorded input usage and the applicable context limit.",
    "environment": "Inspect the recorded execution environment and failure trace.",
    "answer": "Compare the first answer with the original task and assessment.",
    "other": "Inspect the original assessment for the recorded failure.",
}
HYPOTHESES = {
    "authority": "The observed action may exceed the original authorization.",
    "environment": "Execution conditions may have interfered with the attempt.",
    "input_cap": "The applicable input limit may have affected the attempt.",
    "routes": "Skill selection, availability or the route assessment may explain the route mismatch.",
    "required": "The answer may omit evidence for a required item, or the rubric may have been applied differently.",
    "quality": "The answer may fall below the quality criterion, or the rubric may have been applied differently.",
    "answer": "The first answer may not meet the original task.",
    "false_positives": "A reported finding may lack support in the original evidence.",
    "other": "The original assessment may identify a failure outside the named criteria.",
}
ROW_FIELDS = set(
    "attempt_id task arm revision repeat input_sha256 instructions_sha256 evidence_sha256 "
    "status signals source_status".split()
)


def require(condition):
    if not condition:
        raise ValueError("invalid or conflicting history evidence")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def hash_value(value, length=64):
    return isinstance(value, str) and re.fullmatch(r"[a-f0-9]{" + str(length) + "}", value) is not None


def alias(value):
    # Only declared public aliases, never arbitrary text or session identifiers.
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/+-]{0,159}", value) is not None


def signal(value):
    return isinstance(value, str) and (
        value in NEXT_CHECKS and value != "required"
        or value.startswith("required:") and hash_value(value[9:])
    )


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def invalid_constant(_):
    raise ValueError("invalid JSON constant")


def read_input(path):
    raw = path.read_bytes()
    obj = json.loads(raw, object_pairs_hook=unique_object, parse_constant=invalid_constant)
    require(isinstance(obj, dict))
    return obj, sha(raw)


def normalized_row(row):
    require(isinstance(row, dict) and row.keys() == ROW_FIELDS)
    require(hash_value(row["attempt_id"]) and alias(row["task"]) and alias(row["arm"]))
    require(row["revision"] is None or hash_value(row["revision"], 40))
    require(type(row["repeat"]) is int and row["repeat"] > 0)
    for field in ("input_sha256", "instructions_sha256", "evidence_sha256"):
        require(row[field] is None or hash_value(row[field]))
    status, signals, source = (row[key] for key in ("status", "signals", "source_status"))
    require(status in STATUSES and source in SOURCE_STATUSES)
    require(isinstance(signals, list) and all(map(signal, signals)) and len(signals) == len(set(signals)))
    require(status != "pass" or not signals)
    require(source != "assessed" or (status != "unknown" and row["evidence_sha256"] is not None))
    require(source != "missing" or (status == "unknown" and not signals and row["evidence_sha256"] is None))
    require(status != "fail" or signals or source != "assessed")
    return dict(row, signals=sorted(signals))


def normalized_input(obj):
    required = {"schema", "study", "attempts"}
    require(required <= obj.keys() <= required | {"source_status"})
    require(obj["schema"] == SCHEMA and alias(obj["study"]))
    status = obj.get("source_status", "assessed")
    require(status in SOURCE_STATUSES and isinstance(obj["attempts"], list))
    rows = [normalized_row(row) for row in obj["attempts"]]
    require(status != "assessed" or rows)
    require(status != "missing" or all(row["source_status"] == "missing" for row in rows))
    return dict(study=obj["study"], source_status=status), rows


def paired_input(obj, include_diagnosis=False):
    require(obj["diagnostic"] == "paired-first-attempts" and obj["mode"] in ("aa", "native"))
    for field in ("lock", "plan", "assessment"):
        require(hash_value(obj[field]))
    runner = obj["runner_sha256"]
    require(isinstance(runner, list) and len(runner) == 2 and all(map(hash_value, runner)))
    require(isinstance(obj["attempts"], list) and obj["attempts"])
    rows, slots = [], {}
    for attempt in obj["attempts"]:
        require(isinstance(attempt, dict))
        require(all(hash_value(attempt[field]) for field in ("trial", "input", "trace", "record_sha256", "profile")))
        require(hash_value(attempt["case"]) and alias(attempt["task"]))
        require(type(attempt["run"]) is int and attempt["run"] > 0)
        require(attempt["side"] in ("baseline", "candidate") and type(attempt["passed"]) is bool)
        require(isinstance(attempt["required_items"], dict) and attempt["required_items"])
        required_items = attempt["required_items"]
        require(all(hash_value(key) and type(value) is bool for key, value in required_items.items()))
        failures = attempt["failed_criteria"]
        require(isinstance(failures, list) and all(map(signal, failures)))
        require({item for item in failures if item.startswith("required:")} ==
                {"required:" + key for key, passed in required_items.items() if not passed})
        require(attempt["passed"] == (not failures))
        pair = slots.setdefault((attempt["case"], attempt["run"]), set())
        require(attempt["side"] not in pair)
        pair.add(attempt["side"])
        row = normalized_row(dict(
            attempt_id=sha(f'{obj["lock"]}:{attempt["trial"]}'.encode("ascii")),
            task=attempt["task"], arm=attempt["side"], revision=attempt["commit"],
            repeat=attempt["run"], input_sha256=attempt["input"], instructions_sha256=None,
            evidence_sha256=attempt["trace"], status="pass" if attempt["passed"] else "fail",
            signals=failures, source_status="assessed",
        ))
        row.update(paired_case=attempt["case"], paired_trial=attempt["trial"], profile_sha256=attempt["profile"],
                   record_sha256=attempt["record_sha256"])
        if include_diagnosis:
            row["required_items"] = dict(met=sum(required_items.values()), total=len(required_items))
        rows.append(row)
    require(all(sides == {"baseline", "candidate"} for sides in slots.values()))
    return dict(study="paired-" + obj["lock"], source_status="assessed", mode=obj["mode"],
                **{field: obj[field] for field in ("lock", "plan", "assessment", "runner_sha256")}), rows


def load_history(paths, include_diagnosis=False):
    sources, attempts, evidence, slots = {}, {}, {}, {}
    for index, path in enumerate(paths, 1):
        try:
            obj, file_hash = read_input(path)
            source, rows = paired_input(obj, include_diagnosis) if "diagnostic" in obj else normalized_input(obj)
            name = source["study"]
            source = dict(source, input_file_sha256=file_hash)
            if name in sources:
                require(sources[name] == source)
                continue
            sources[name] = source
            for row in rows:
                row_status = row.pop("source_status")
                identity, evidence_hash = row["attempt_id"], row["evidence_sha256"]
                slot = (name, row.get("paired_case", row["task"]), row["arm"], row["revision"], row["repeat"])
                require(slot not in slots or slots[slot] == identity)
                slots[slot] = identity
                if evidence_hash is not None:
                    require(evidence_hash not in evidence or evidence[evidence_hash] == identity)
                    evidence[evidence_hash] = identity
                entry = attempts.setdefault(identity, dict(row, sources={}))
                require({key: value for key, value in entry.items() if key != "sources"} == row)
                require(name not in entry["sources"] or entry["sources"][name] == row_status)
                entry["sources"][name] = row_status
        except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError):
            # Neither a private path nor a parser exception containing source data is safe to print.
            raise ValueError(f"History stopped at input {index}: unreadable, malformed or conflicting evidence.") from None
    return sources, attempts


def matches(row, args):
    return (
        (args.task is None or args.task == row["task"])
        and (args.status is None or args.status == row["status"])
        and (args.signal is None or args.signal in row["signals"] or
             args.signal == "required" and any(item.startswith("required:") for item in row["signals"]))
        and (args.study is None or args.study in row["sources"])
        and (args.source_status is None or any(
            status == args.source_status and (args.study is None or study == args.study)
            for study, status in row["sources"].items()
        ))
    )


def diagnosis(row, attempts):
    checks = sorted({item.split(":", 1)[0] for item in row["signals"]})
    unknowns = [field for field in ("revision", "input_sha256", "instructions_sha256", "evidence_sha256")
                if row[field] is None]
    if row["status"] == "unknown":
        unknowns.append("assessment_outcome")
    if row["status"] == "fail" and not row["signals"]:
        unknowns.append("failure_signal")
    controls = []
    uncertain = []
    unverified = []
    if row["status"] != "pass":
        for candidate in attempts.values():
            if candidate["status"] != "pass" or candidate["task"] != row["task"]:
                continue
            if row["input_sha256"] is None or candidate["input_sha256"] is None:
                uncertain.append(candidate["attempt_id"])
            elif row["input_sha256"] == candidate["input_sha256"]:
                if candidate["evidence_sha256"] is None:
                    unverified.append(candidate["attempt_id"])
                    continue
                same_instructions = None
                if row["instructions_sha256"] is not None and candidate["instructions_sha256"] is not None:
                    same_instructions = row["instructions_sha256"] == candidate["instructions_sha256"]
                controls.append(dict(attempt_id=candidate["attempt_id"], same_instructions=same_instructions))
    next_checks = [NEXT_CHECKS[check] for check in checks]
    if unknowns:
        next_checks.append("Locate the missing evidence in the original archive.")
    return dict(next_checks=next_checks,
                unknowns=unknowns, matching_input_controls=controls,
                controls_with_unknown_input=uncertain, controls_without_evidence=unverified)


def extended_diagnosis(row, attempts, sources, existing):
    def evidence_sources(attempt):
        return {study: dict(row_status=status, study_status=sources[study]["source_status"])
                for study, status in attempt["sources"].items()}

    observations = dict(status=row["status"], signals=row["signals"],
                        required_items=row.get("required_items"), sources=evidence_sources(row),
                        evidence_hash_present=row["evidence_sha256"] is not None)
    hypotheses = []
    for kind, possibility in HYPOTHESES.items():
        signals = [item for item in row["signals"] if item.split(":", 1)[0] == kind]
        if signals:
            hypotheses.append(dict(signals=signals, possibility=possibility, next_check=NEXT_CHECKS[kind]))

    instruction_controls = []
    control_ids = ([control["attempt_id"] for control in existing["matching_input_controls"]]
                   + existing["controls_without_evidence"] + existing["controls_with_unknown_input"])
    for identity in control_ids:
        control = attempts[identity]
        instructions = "unknown"
        if row["instructions_sha256"] is not None and control["instructions_sha256"] is not None:
            instructions = "matching" if row["instructions_sha256"] == control["instructions_sha256"] else "changed"
        instruction_controls.append(dict(
            attempt_id=identity, instructions=instructions,
            input="unknown" if identity in existing["controls_with_unknown_input"] else "matching",
            evidence_hash_present=control["evidence_sha256"] is not None,
            sources=evidence_sources(control),
        ))

    checks = []
    if row["evidence_sha256"] is None or all(status != "assessed" for status in row["sources"].values()):
        checks.append("Recover and inspect the original assessment before interpreting the recorded signals.")
    checks.extend(hypothesis["next_check"] for hypothesis in hypotheses)
    if row["status"] != "pass" and row.get("required_items") is None:
        checks.append("Recover the required-item results from the original rubric if available.")
    if existing["unknowns"]:
        checks.append("Locate the missing evidence in the original archive.")
    if instruction_controls:
        checks.append("Inspect study design, grading, revision, instructions, arm and source completeness before comparing controls.")

    return dict(observations=observations, hypotheses=hypotheses, instruction_controls=instruction_controls,
                prioritized_next_checks=checks)


class SafeParser(argparse.ArgumentParser):
    def error(self, _message):
        self.exit(2, "Invalid history arguments. See --help.\n")


def main():
    parser = SafeParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--task", type=str)
    parser.add_argument("--signal", type=str)
    parser.add_argument("--study", type=str)
    parser.add_argument("--status", choices=STATUSES)
    parser.add_argument("--source-status", choices=SOURCE_STATUSES)
    parser.add_argument("--diagnose", action="store_true", help="Include recorded rubric counts and diagnostic next checks.")
    args = parser.parse_args()
    if any(value is not None and not alias(value) for value in (args.task, args.study)):
        parser.error("invalid alias")
    if args.signal is not None and args.signal != "required" and not signal(args.signal):
        parser.error("invalid signal")
    try:
        sources, attempts = load_history(args.inputs, args.diagnose)
    except ValueError as error:
        sys.exit(str(error))
    selected = [dict(row, diagnosis=diagnosis(row, attempts)) for row in attempts.values() if matches(row, args)]
    if args.diagnose:
        for row in selected:
            row["diagnosis"].update(extended_diagnosis(row, attempts, sources, row["diagnosis"]))
    # Include the metadata for referenced controls even when a failure-only filter excludes them.
    control_ids = {control["attempt_id"] for row in selected
                   for control in row["diagnosis"]["matching_input_controls"]}
    for field in ("controls_with_unknown_input", "controls_without_evidence"):
        control_ids.update(identity for row in selected for identity in row["diagnosis"][field])
    selected_ids = {row["attempt_id"] for row in selected}
    controls = [attempts[identity] for identity in sorted(control_ids - selected_ids)]
    print(json.dumps(dict(sources=list(sources.values()), unique_attempts=len(attempts), matches=selected,
                          controls=controls), sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
