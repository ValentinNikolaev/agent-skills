"""Replay the locked v55 writing scores without calling an editor or grader."""

import argparse
import hashlib
import itertools
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARMS = ("full", "short", "plain")
PINS = {
    "rules.json": "cacbec9d4021805f164e05c595c8ddecd458636a289d68ed8dbc676f1bb46139",
    "answers.jsonl": "b1ffd5d8af44b4a9ed9cc0257fd34d669799c26f4c5df461ec39f0d4d1dc118e",
}


def frozen(path):
    text = path.read_text(encoding="utf-8")
    if hashlib.sha256(text.encode()).hexdigest() != PINS[path.name]:
        raise ValueError(f"{path.name} differs from the frozen public export")
    return text


def load(folder=HERE):
    rules = json.loads(frozen(folder / "rules.json"))
    rows = [json.loads(line) for line in frozen(folder / "answers.jsonl").splitlines()]
    return rules, rows


def check_packets(rules, rows, skills):
    """Optional source comparison so a future skill edit won't break historical replay."""
    skill = (skills / "humanizer/SKILL.md").read_text(encoding="utf-8-sig")
    contract = (skills / "review-retrospective/references/run-contract.md").read_text(
        encoding="utf-8-sig"
    )
    capture = contract.split("## Capture records\n", 1)[1].split("## Optional shared facts", 1)[0]
    suffix = "\n\n## Capture records\n" + capture.strip("\n") + "\n"
    if skill.count(rules["removed"]) != 1:
        raise ValueError("Expected the frozen six-pattern list once")
    variants = {
        "full": skill + suffix,
        "short": skill.replace(rules["removed"], "") + suffix,
        "plain": "",
    }
    inputs = {case["id"]: case["input"] for case in rules["cases"]}
    for row in rows:
        if row["arm"] in variants:
            source = rules["brief"] + "\n\n" + inputs[row["case"]] + "\n"
            packet = rules["prefix"] + variants[row["arm"]] + "\n\n" + source
            if hashlib.sha256(packet.encode()).hexdigest() != row["packet_sha256"]:
                raise ValueError(f"Packet mismatch for {row['case']} {row['arm']}")


def replay(rules, rows):
    cases = {case["id"]: case for case in rules["cases"]}
    controls = {seed["kind"]: seed for seed in rules["controls"]}
    orders = list(itertools.permutations(ARMS))
    expected = [
        (case, arm, repeat)
        for repeat in (1, 2)
        for i, case in enumerate(cases)
        for arm in orders[(i + 3 * (repeat - 1)) % 6]
    ]
    actual = [(r["case"], r["arm"], r["repeat"]) for r in rows if r["arm"] in ARMS]
    if actual != expected:
        raise ValueError("Missing, duplicated or reordered edit")

    sources = {}
    seeds = {}
    disagreements = 0
    for row in rows:
        case, arm = row["case"], row["arm"]
        grades = row["grades"]
        dispute = grades[0] != grades[1]
        disagreements += dispute
        if len(grades) != 2 + dispute:
            raise ValueError("Only disagreements require a third grade")
        score = grades[-1]
        if arm == "seed":
            kind = row["kind"]
            seed = controls[kind]
            if (case, row["text"]) != (seed["case"], seed["input"]):
                raise ValueError(f"Incorrect seed text for {kind}")
            if score[seed["fail"] - 1] != "0" or not score.endswith("!"):
                raise ValueError(f"Missed meaning loss for {kind}")
            seeds[kind] = score
        elif arm == "source":
            if row["text"] != cases[case]["input"]:
                raise ValueError(f"Changed reference for {case}")
            sources[case] = score
    if len(rows) != 45 or sources.keys() != cases.keys() or seeds.keys() != controls.keys():
        raise ValueError("Expected six references and three distinct controls")

    result = {"agreements": len(rows) - disagreements, "controls": seeds, "arms": {}}
    for arm in ("source", *ARMS):
        subset = [r for r in rows if r["arm"] == arm]
        totals = {"target": 0, "holdout": 0, "passed": 0, "edited": 0, "losses": 0}
        repeats = {}
        regressions = []
        usage = {}
        for row in subset:
            case = row["case"]
            group = cases[case]["group"]
            score = row["grades"][-1]
            totals[group] += score.count("1")
            totals["passed"] += score == "111"
            totals["losses"] += score.endswith("!")
            totals["edited"] += row["text"] != cases[case]["input"]
            for i, (before, after) in enumerate(zip(sources[case], score), 1):
                if before == "1" and after == "0":
                    regressions.append((case, row["repeat"], i))
            if arm != "source":
                repeat = repeats.setdefault(row["repeat"], {"target": 0, "holdout": 0})
                repeat[group] += score.count("1")
                for key, tokens in row["usage"].items():
                    usage[key] = usage.get(key, 0) + tokens
                usage["elapsed_ms"] = usage.get("elapsed_ms", 0) + round(row["elapsed_s"] * 1000)
        result["arms"][arm] = dict(totals, repeats=repeats, regressions=regressions, usage=usage)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-sources", action="store_true", help="compare checkout prompts")
    args = parser.parse_args()
    rules, rows = load()
    if args.check_sources:
        check_packets(rules, rows, HERE.parents[2] / "agent-plugins/skills")
    print(json.dumps(replay(rules, rows), indent=2))
