"""Offline controls for the monitor-ci decision contract."""

import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "agent-plugins/skills/monitor-ci/scripts/evaluate_outcome.py"
HEAD = "a" * 40
BASE = "b" * 40
MERGE = "c" * 40


def observation():
    return {
        "schema_version": 1,
        "expected": {
            "repository": "example/widgets", "run_id": 42, "attempt": 2,
            "head_sha": HEAD, "base_sha": BASE, "current_base_sha": BASE,
            "required_jobs": ["test (linux)", "test (windows)"],
            "required_steps": {"test (linux)": ["checkout", "test"]},
            "required_artifacts": ["package"],
        },
        "observed": {
            "repository": "example/widgets", "run_id": 42, "attempt": 2,
            "head_sha": HEAD, "status": "completed", "artifacts": ["package"],
            "jobs": [
                {"name": "test (linux)", "conclusion": "success",
                 "steps": [{"name": "checkout", "conclusion": "success"},
                           {"name": "test", "conclusion": "success"}],
                 "checkout": {"sha": MERGE, "parents": [BASE, HEAD]}},
                {"name": "test (windows)", "conclusion": "success",
                 "checkout": {"sha": MERGE, "parents": [BASE, HEAD]}},
            ],
        },
    }


def run(value, args=()):
    return subprocess.run([sys.executable, "-I", str(HELPER), *args],
                          input=json.dumps(value), text=True, capture_output=True,
                          cwd=ROOT, timeout=15)


class OutcomeTests(unittest.TestCase):
    def test_decision_table(self):
        cases = {
            "success": (lambda d: None, "SUCCESS", []),
            "active": (lambda d: d["observed"].update(status="in_progress"), "IN_PROGRESS", []),
            "wrong attempt": (lambda d: d["observed"].update(attempt=1), "INCOMPLETE", ["WRONG_ATTEMPT"]),
            "wrong head": (lambda d: d["observed"].update(head_sha="d" * 40), "INCOMPLETE", ["WRONG_REVISION"]),
            "stale rerun": (lambda d: d["expected"].update(current_base_sha="d" * 40), "INCOMPLETE", ["STALE_BASE"]),
            "wrong checkout": (lambda d: d["observed"]["jobs"][0]["checkout"].update(parents=["d" * 40, HEAD]), "INCOMPLETE", ["CHECKOUT_MISMATCH"]),
            "missing checkout": (lambda d: d["observed"]["jobs"][0].pop("checkout"), "INCOMPLETE", ["CHECKOUT_UNVERIFIED"]),
            "missing matrix job": (lambda d: d["observed"]["jobs"].pop(), "INCOMPLETE", ["REQUIRED_JOB_MISSING"]),
            "skipped job": (lambda d: d["observed"]["jobs"][0].update(conclusion="skipped"), "INCOMPLETE", ["REQUIRED_JOB_SKIPPED"]),
            "failed job": (lambda d: d["observed"]["jobs"][0].update(conclusion="failure"), "FAILED", ["REQUIRED_JOB_FAILED"]),
            "cancelled job": (lambda d: d["observed"]["jobs"][0].update(conclusion="cancelled"), "FAILED", ["REQUIRED_JOB_FAILED"]),
            "timed out job": (lambda d: d["observed"]["jobs"][0].update(conclusion="timed_out"), "FAILED", ["REQUIRED_JOB_FAILED"]),
            "skipped step": (lambda d: d["observed"]["jobs"][0]["steps"][1].update(conclusion="skipped"), "INCOMPLETE", ["REQUIRED_STEP_SKIPPED"]),
            "missing step": (lambda d: d["observed"]["jobs"][0]["steps"].pop(), "INCOMPLETE", ["REQUIRED_STEP_MISSING"]),
            "failed step": (lambda d: d["observed"]["jobs"][0]["steps"][1].update(conclusion="failure"), "FAILED", ["REQUIRED_STEP_FAILED"]),
            "missing artifact": (lambda d: d["observed"].update(artifacts=[]), "INCOMPLETE", ["REQUIRED_ARTIFACT_MISSING"]),
            "head-only": (lambda d: [j.update(checkout={"sha": HEAD, "parents": [BASE]}) for j in d["observed"]["jobs"]], "SUCCESS", []),
            "self-parent": (lambda d: d["observed"]["jobs"][0].update(checkout={"sha": HEAD, "parents": [BASE, HEAD]}), "INCOMPLETE", ["CHECKOUT_MISMATCH"]),
            "base self-parent": (lambda d: d["observed"]["jobs"][0].update(checkout={"sha": BASE, "parents": [BASE, HEAD]}), "INCOMPLETE", ["CHECKOUT_MISMATCH"]),
            "missing job conclusion": (lambda d: d["observed"]["jobs"][0].pop("conclusion"), "INCOMPLETE", ["REQUIRED_JOB_INCOMPLETE"]),
            "missing step conclusion": (lambda d: d["observed"]["jobs"][0]["steps"][0].pop("conclusion"), "INCOMPLETE", ["REQUIRED_STEP_INCOMPLETE"]),
            "wrong repository": (lambda d: d["observed"].update(repository="example/other"), "INCOMPLETE", ["WRONG_REPOSITORY"]),
            "wrong run": (lambda d: d["observed"].update(run_id=43), "INCOMPLETE", ["WRONG_RUN"]),
            "historical": (lambda d: (d["expected"].update(mode="historical", current_base_sha="d" * 40)), "SUCCESS", []),
        }
        for label, (change, outcome, reasons) in cases.items():
            with self.subTest(label):
                data = observation()
                change(data)
                result = run(data)
                self.assertEqual(result.returncode, 0, result.stderr)
                decision = json.loads(result.stdout)
                self.assertEqual(decision["outcome"], outcome)
                self.assertEqual(decision["reasons"], reasons)

    def test_bad_inputs(self):
        cases = [
            lambda d: d.update(schema_version=2),
            lambda d: d["expected"].update(run_id=True),
            lambda d: d["expected"].update(head_sha="short"),
            lambda d: d["observed"].update(status="unknown"),
            lambda d: d["observed"]["jobs"].append(copy.deepcopy(d["observed"]["jobs"][0])),
            lambda d: d["expected"].update(required_jobs=["test", "test"]),
            lambda d: d["observed"]["jobs"][0]["checkout"].update(sha="short"),
            lambda d: d["observed"]["jobs"][0]["checkout"].update(parents="invalid"),
        ]
        for change in cases:
            with self.subTest(change=change):
                data = observation()
                change(data)
                result = run(data)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(json.loads(result.stdout)["error"], "INVALID_INPUT")

    def test_help(self):
        result = run(observation(), ["--help"])
        self.assertEqual(result.returncode, 0)
        self.assertIn("usage:", result.stdout)


if __name__ == "__main__":
    unittest.main()
