"""Offline controls for the monitor-ci decision contract."""

import copy
import io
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

    def test_successful_suite_does_not_prove_pass_count(self):
        completed = []

        class Methods(unittest.TestCase):
            def test_pass(self):
                completed.append(self.id())

            @unittest.skip("method unavailable")
            def test_skip(self):
                self.fail("skipped method executed")

        class SkippedSetup(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                raise unittest.SkipTest("setup unavailable")

            def test_unavailable(self):
                self.fail("skipped class executed")

        loader = unittest.TestLoader()
        suite = unittest.TestSuite(loader.loadTestsFromTestCase(case)
                                   for case in (Methods, SkippedSetup))
        log = io.StringIO()
        result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(result.testsRun, 2)
        self.assertEqual(len(result.skipped), 2)
        self.assertEqual({reason for _, reason in result.skipped},
                         {"method unavailable", "setup unavailable"})
        self.assertEqual(len(completed), 1)
        self.assertNotEqual(result.testsRun, len(completed))
        self.assertNotEqual(result.testsRun - len(result.skipped), len(completed))

        decision = run(observation())
        self.assertEqual(decision.returncode, 0, decision.stderr)
        self.assertEqual(json.loads(decision.stdout)["outcome"], "SUCCESS")

        # Protect the report instructions applied to this evidence. The helper
        # decides the job outcome, and the skill owns the report wording.
        report = (HELPER.parent.parent / "SKILL.md").read_text(encoding="utf-8").split("## Report\n", 1)[1]
        for rule in (
            "distinguish suite status and counts run, passed and skipped",
            "A job or evaluator `SUCCESS` alone establishes no test counts.",
            "actual runner logs or results for the pinned run, attempt and job",
            "preserving each runner's units",
            "Report explicit pass counts when supported.",
            "Derive counts only from evidence of exhaustive, disjoint categories covering the same population.",
            "Setup skips may be outside the run total.",
            "Keep local results and other attempts separate.",
            "Mark unverified counts unknown.",
        ):
            self.assertIn(rule, report)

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
