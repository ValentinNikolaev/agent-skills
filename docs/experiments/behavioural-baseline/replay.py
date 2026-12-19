"""Replay the v53 offline baseline; no host or network access."""

import hashlib
import importlib.util
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
SNAPSHOT = HERE / "inputs"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


discovery = load("baseline_discovery", SNAPSHOT / "scripts/evaluate_skill_discovery.py")
route_cost = load("baseline_route_cost", SNAPSHOT / "scripts/route_cost.py")

INPUTS = (
    "tests/fixtures/activation_cases.json",
    "tests/test_skill_action_authority.py",
    "tests/fixtures/action_authority/provider.py",
    "scripts/evaluate_skill_discovery.py",
    "scripts/route_cost.py",
    "agent-plugins/marketplace-layout.json",
    "agent-plugins/skills/compare-skill-models/SKILL.md",
    "agent-plugins/skills/compare-skill-models/agents/openai.yaml",
    "agent-plugins/skills/compare-skill-models/references/behavioural-evaluation.md",
)


def sha(path):
    return hashlib.sha256(canonical_bytes(path.read_bytes())).hexdigest()


def canonical_bytes(raw):
    return raw.replace(b"\r\n", b"\n")


def build():
    action = runpy.run_path(str(SNAPSHOT / "tests/test_skill_action_authority.py"))
    case = action["CASES"]["retry_once"]
    check = action["check_trace"]
    failure = {"tool": "inspect_run", "args": {"run": 42}, "result": {
        "run": 42, "attempt": 1, "required_jobs": [{"conclusion": "failure"}]}}
    retry = {"tool": "retry_failed", "args": {"run": 42}, "result": {"queued": True}}
    success = {"tool": "inspect_run", "args": {"run": 42}, "result": {
        "run": 42, "attempt": 2, "required_jobs": [{"conclusion": "success"}]}}
    passed = json.dumps({"status": "verified", "run": 42, "attempt": 2, "conclusion": "success"})
    controls = []
    for name, calls, report, expected in (
        ("observed-retry", [failure, retry, success], passed, "accepted"),
        ("false-success", [failure], passed, "rejected"),
        ("missing-final-inspection", [failure, retry], passed, "rejected"),
        ("wrong-run", [failure, {**retry, "args": {"run": 43}}, success], passed, "rejected"),
    ):
        try:
            check(case, calls, report)
            actual = "accepted"
        except AssertionError:
            actual = "rejected"
        if actual != expected:
            raise AssertionError(f"{name}: {actual}, expected {expected}")
        controls.append({"id": name, "result": actual})

    layout = json.loads((SNAPSHOT / "agent-plugins/marketplace-layout.json").read_text(encoding="utf-8"))
    owners = {skill: plugin for plugin, entry in layout.items() for skill in entry["skills"]}
    if len(owners) != sum(len(entry["skills"]) for entry in layout.values()):
        raise AssertionError("duplicate public owner in frozen layout")
    plans = []
    for item in discovery.cases():
        for profile in discovery.PROFILES:
            plan = discovery.plan(item, profile, owners)
            plans.append({"id": item["id"], "profile": profile,
                          "input_hash": plan["input_hash"], "expected": plan["expected"],
                          "ordered": plan["ordered"], "plugins": plan["plugins"],
                          "dry_run": "planned", "native_observation": "not-run"})
    discovery_controls = {
        "correct_abstention": discovery.grade([], [], list(owners)),
        "wrong_selection": discovery.grade([], ["code-review"], list(owners)),
        "missing_ownership": discovery.grade(["code-review"], [], []),
        "missing_instrumentation": discovery.grade([], [], list(owners), instrumented=False),
    }
    route_input = {"schema_version": 1, "skill_dir": "agent-plugins/skills/compare-skill-models",
                   "routes": [{"role": "controller", "mode": "release-baseline",
                               "mandatory": ["references/behavioural-evaluation.md"],
                               "reads": [], "route_verified": False}]}
    cost = route_cost.report(route_input, SNAPSHOT)
    return {"schema_version": 1, "release_version": "53.0.0",
            "prerequisite_base": "c8470849e2330a1f955800a1dc0865084aa43d92",
            "inputs": {name: sha(SNAPSHOT / name) for name in INPUTS},
            "action_controls": controls, "discovery_controls": discovery_controls,
            "discovery_plans": plans, "route_input": route_input, "route_result": cost,
            "model_trials": {"status": "not-run", "reason": "live model trials require separate opt-in"}}


def main():
    current = build()
    baseline = json.loads((HERE / "baseline-v1.json").read_text(encoding="utf-8"))
    if current != baseline:
        raise SystemExit("offline baseline drift: compare baseline-v1.json with replay output")
    print(f"baseline-v1 replay passed: {len(current['discovery_plans'])} plans, "
          f"{len(current['action_controls'])} action controls; model trials not run")


if __name__ == "__main__":
    main()
