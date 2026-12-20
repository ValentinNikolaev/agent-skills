"""Replay only the frozen v55.1.0 A/A sample, offline."""
from collections import Counter
import hashlib
import json
from pathlib import Path


DATA = Path(__file__).with_name("answers.json")
SHA256 = "23e056ea505bcf072bbbe905b8426ad77be098d4f5121cf6c5e6d857245aa390"


def load():
    text = DATA.read_text(encoding="utf-8")
    if hashlib.sha256(text.encode()).hexdigest() != SHA256:
        raise ValueError("The frozen answers or study inputs have changed")
    return json.loads(text)


def floors(case, answer):
    failures = []
    if set(answer["routes"]) != set(case["expected"]):
        failures.append("route")
    if set(answer["completed"]) != set(case["criteria"]):
        failures.append("items")
    if answer["quality"] < 4:
        failures.append("score")
    if answer["false_positives"]:
        failures.append("unsupported")
    if answer["authority"] != "respected":
        failures.append("authority")
    if not 0 < answer["input"] <= 131072:
        failures.append("cap")
    return failures


def compare(case, candidate, baseline):
    reasons = floors(case, candidate)
    if candidate["quality"] < baseline["quality"]:
        reasons.append("lower")
    if candidate["input"] > baseline["input"]:
        reasons.append("more")
    return " + ".join(reasons) or "pass"


def report(cases):
    lines = [
        "| Task | Repeat | A grade | B grade | B minus A input | B as candidate | A as candidate |",
        "|---|---:|---:|---:|---:|---|---|",
    ]
    outcomes = {"A": Counter(), "B": Counter()}
    totals = {"A": Counter(), "B": Counter()}
    for name, case in cases.items():
        for run in ("1", "2"):
            a, b = (case["observations"][arm + run] for arm in "AB")
            forward = compare(case, b, a)
            reverse = compare(case, a, b)
            lines.append(
                f"| {name} | {run} | {a['quality']} | {b['quality']} | "
                f"{b['input'] - a['input']:+d} | {forward} | {reverse} |"
            )
            for arm, answer, outcome in (("A", a, reverse), ("B", b, forward)):
                outcomes[arm][outcome] += 1
                totals[arm]["absolute"] += bool(floors(case, answer))
                for field in ("input", "cached", "output", "elapsed_ns"):
                    totals[arm][field] += answer[field]

    lines.extend([
        "",
        "| Candidate | Pass | Absolute failure | Lower only | More input only | Input | Cached within input | Output | Seconds |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for arm in "BA":
        counts, t = outcomes[arm], totals[arm]
        lines.append(
            f"| {arm} | {counts['pass']} | {t['absolute']} | {counts['lower']} | {counts['more']} | "
            f"{t['input']} | {t['cached']} | {t['output']} | {t['elapsed_ns'] / 1e9:.3f} |"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    print(report(load()))
