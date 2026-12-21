import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from docs.experiments import attempt_history as history


SCRIPT = Path(history.__file__).resolve()


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def row(identity, **changes):
    return dict(dict(attempt_id=digest(identity), task="q72", arm="baseline", revision="a" * 40,
                     repeat=1, input_sha256=digest("input"), instructions_sha256=digest("instructions"),
                     evidence_sha256=digest("evidence:" + identity), status="pass", signals=[],
                     source_status="assessed"), **changes)


class History(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def write(self, name, data):
        path = self.folder / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def export(self, name, rows, status="assessed"):
        return self.write(name, dict(schema="first-attempt-history-v1", study=name, source_status=status, attempts=rows))

    def cli(self, *args):
        return subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), *map(str, args)],
                              capture_output=True, text=True, check=False)

    def result(self, *args):
        result = self.cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_cross_study_controls_and_mixed_failures(self):
        failure = row("failure", status="fail", signals=["routes", "required:" + digest("rubric")])
        matching = row("control", revision="b" * 40, arm="candidate", instructions_sha256=None)
        different = row("different", repeat=2, input_sha256=digest("different"))
        unknown = row("unknown", repeat=3, input_sha256=None, source_status="partial")
        no_evidence = row("without-evidence", repeat=4, evidence_sha256=None, source_status="partial")
        a = self.export("early", [failure])
        b = self.export("later", [matching, different, unknown, no_evidence])
        report = self.result(a, b, "--task", "q72", "--study", "early", "--signal", "required", "--status", "fail")
        self.assertEqual(report["unique_attempts"], 5)
        self.assertEqual(len(report["matches"]), 1)
        match = report["matches"][0]
        self.assertEqual(match["signals"], sorted(failure["signals"]))
        diagnosis = match["diagnosis"]
        self.assertEqual(diagnosis["matching_input_controls"], [
            dict(attempt_id=matching["attempt_id"], same_instructions=None)])
        self.assertEqual(diagnosis["controls_with_unknown_input"], [unknown["attempt_id"]])
        self.assertEqual(diagnosis["controls_without_evidence"], [no_evidence["attempt_id"]])
        self.assertEqual({control["attempt_id"] for control in report["controls"]},
                         {matching["attempt_id"], unknown["attempt_id"], no_evidence["attempt_id"]})
        self.assertEqual(len(diagnosis["next_checks"]), 2)

    def test_duplicate_exports_and_independent_occurrences(self):
        first = row("first")
        second = row("second", repeat=2)
        a = self.export("one", [first, first, second])
        b = self.export("two", [first])
        report = self.result(a, a, b)
        self.assertEqual(report["unique_attempts"], 2)
        seen = report["matches"][0]
        self.assertEqual(seen["sources"], {"one": "assessed", "two": "assessed"})
        self.assertEqual(self.result(a, b, "--study", "two")["matches"][0]["attempt_id"], first["attempt_id"])

    def test_collisions_rejected(self):
        original = row("one")
        a = self.export("original", [original])
        for conflict in (
            dict(original, status="fail", signals=["answer"]),
            row("other", evidence_sha256=original["evidence_sha256"]),
        ):
            with self.subTest(conflict=conflict["attempt_id"]):
                b = self.export("conflict", [conflict])
                result = self.cli(a, b)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn("input 2", result.stderr)
        self.assertNotEqual(self.cli(self.export("slot", [original, row("other")])).returncode, 0)

    def test_missing_and_partial_source(self):
        missing = row("missing", status="unknown", source_status="missing", evidence_sha256=None,
                      input_sha256=None, instructions_sha256=None, revision=None)
        a = self.export("gap", [missing], status="missing")
        b = self.export("unavailable", [], status="missing")
        report = self.result(a, b, "--source-status", "missing")
        self.assertEqual(len(report["sources"]), 2)
        self.assertEqual(report["unique_attempts"], 1)
        self.assertIn("assessment_outcome", report["matches"][0]["diagnosis"]["unknowns"])
        self.assertIn("evidence_sha256", report["matches"][0]["diagnosis"]["unknowns"])

    def test_paired_report_import(self):
        item = digest("item")
        attempts = []
        for side in ("baseline", "candidate"):
            passed = side == "baseline"
            attempts.append(dict(case=digest("case"), task="q72", run=1, side=side, trial=digest(side),
                                 commit=("a" if passed else "b") * 40, input=digest("input"),
                                 profile=digest("profile"), trace=digest("trace:" + side),
                                 record_sha256=digest("record:" + side), elapsed_sha256=None,
                                 passed=passed, failed_criteria=[] if passed else ["required:" + item, "routes"],
                                 quality=5, false_positives=0, required_items={item: passed},
                                 input_tokens=42, cached_input_tokens=20, output_tokens=None, elapsed_ns=None))
        paired = dict(diagnostic="paired-first-attempts", mode="native", lock=digest("lock"),
                      plan=digest("plan"), assessment=digest("grade"),
                      runner_sha256=[digest("runner"), digest("gate")], arms={}, matched_transitions={},
                      attempts=attempts)
        path = self.write("paired.json", paired)
        report = self.result(path, path, "--status", "fail")
        failure = report["matches"][0]
        self.assertEqual(report["unique_attempts"], 2)
        self.assertEqual(failure["task"], "q72")
        self.assertEqual(failure["paired_case"], digest("case"))
        self.assertEqual(failure["paired_trial"], digest("candidate"))
        self.assertEqual(failure["attempt_id"], digest(paired["lock"] + ":" + digest("candidate")))
        self.assertIsNone(failure["instructions_sha256"])
        self.assertEqual(report["sources"][0]["runner_sha256"], paired["runner_sha256"])
        self.assertEqual(len(failure["diagnosis"]["matching_input_controls"]), 1)
        for malformed in (dict(paired, runner_sha256=digest("runner")),
                          dict(paired, attempts=attempts[:1]),
                          dict(paired, attempts=[attempts[0], dict(attempts[1], passed=True)])):
            self.assertNotEqual(self.cli(self.write("bad.json", malformed)).returncode, 0)

        private_case = "C:/private/trace-987"
        for invalid_case in (private_case, "A" * 64, "a" * 63):
            with self.subTest(case=invalid_case):
                malformed = dict(paired, attempts=[dict(attempt, case=invalid_case) for attempt in attempts])
                result = self.cli(self.write("bad-case.json", malformed))
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertNotIn(invalid_case, result.stderr)

    def test_invalid_inputs_are_not_echoed(self):
        private = "private session or answer"
        for invalid in (
            row("bad", signals=[private], status="fail"),
            row("bad", repeat=True),
            row("bad", task=private),
            row("bad", signals=["routes"]),
            row("bad", evidence_sha256=None),
            row("bad", source_status="missing"),
            dict(row("bad"), answer=private),
        ):
            with self.subTest(invalid=invalid):
                result = self.cli(self.export("bad", [invalid]))
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(private, result.stdout + result.stderr)
        path = self.folder / private
        path.write_text('{"schema":"first-attempt-history-v1","study":"one","study":"two"}', encoding="utf-8")
        for args in ([path], [path, "--status", private], [path.with_suffix(".missing")]):
            result = self.cli(*args)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(private, result.stdout + result.stderr)

    def test_diagnose_paired_preserves_positive_required_evidence(self):
        items = ["1" * 64, "2" * 64, "3" * 64, "4" * 64]
        attempts = []
        for run in (1, 2, 3):
            for side in ("baseline", "candidate"):
                passed = side == "baseline"
                required = dict.fromkeys(items, True)
                signals = [] if passed else ["routes"]
                if not passed and run == 3:
                    required[items[0]] = False
                    signals = ["quality", "required:" + items[0]]
                occurrence = str(run) + side
                attempts.append(dict(case="7" * 64, task="example-task", run=run, side=side,
                                     trial=digest("trial:" + occurrence), commit="c" * 40,
                                     input="8" * 64, profile="9" * 64, trace=digest("trace:" + occurrence),
                                     record_sha256=digest("record:" + occurrence),
                                     passed=passed, failed_criteria=signals, required_items=required))
        path = self.write("paired.json", dict(
            diagnostic="paired-first-attempts", mode="native", lock="a" * 64, plan="b" * 64,
            assessment="c" * 64, runner_sha256=["d" * 64, "e" * 64], attempts=attempts))
        default = self.result(path, "--status", "fail")
        report = self.result(path, path, "--diagnose", "--status", "fail")
        self.assertEqual(report["unique_attempts"], 6)
        self.assertEqual(len(report["matches"]), 3)
        expected_control_ids = {digest("a" * 64 + ":" + digest("trial:" + str(run) + "baseline"))
                                for run in (1, 2, 3)}
        for before, after in zip(default["matches"], report["matches"]):
            self.assertNotIn("required_items", before)
            self.assertNotIn("observations", before["diagnosis"])
            self.assertEqual(before["attempt_id"], after["attempt_id"])
            self.assertEqual(after["status"], "fail")
            diag = after["diagnosis"]
            self.assertEqual(diag["observations"]["required_items"],
                             {"met": 3 if after["repeat"] == 3 else 4, "total": 4})
            self.assertEqual(diag["observations"]["signals"], after["signals"])
            expected = [["required:" + items[0]], ["quality"]] if after["repeat"] == 3 else [["routes"]]
            self.assertEqual([hypothesis["signals"] for hypothesis in diag["hypotheses"]], expected)
            controls = diag["instruction_controls"]
            self.assertEqual(len(controls), 3)
            self.assertEqual({control["attempt_id"] for control in controls}, expected_control_ids)
            for control in controls:
                self.assertEqual(control["instructions"], "unknown")
                self.assertEqual(control["input"], "matching")
                self.assertTrue(control["evidence_hash_present"])
        self.assertEqual(len(report["controls"]), 3)
        self.assertEqual({control["attempt_id"] for control in report["controls"]}, expected_control_ids)
        for control in report["controls"]:
            self.assertEqual(control["required_items"], {"met": 4, "total": 4})
        for match in report["matches"]:
            del match["required_items"]
            for field in ("observations", "hypotheses", "instruction_controls", "prioritized_next_checks"):
                del match["diagnosis"][field]
        for control in report["controls"]:
            del control["required_items"]
        self.assertEqual(report, default)

    def test_diagnose_historical_controls_and_unknown_rubric(self):
        failure = row("failure", status="fail", signals=["required:" + "1" * 64])
        a = self.export("early", [failure])
        passing = [row("control-" + str(index), repeat=index, instructions_sha256=instructions)
                   for index, instructions in enumerate(
                       [digest("instructions")] * 3 + ["2" * 64] * 2, 1)]
        passing.extend([
            row("unknown-instructions", repeat=6, instructions_sha256=None, source_status="partial"),
            row("unverified", repeat=7, source_status="partial", evidence_sha256=None),
            row("unknown-input", repeat=8, input_sha256=None, source_status="partial"),
            row("different-input", repeat=9, input_sha256="3" * 64),
        ])
        b = self.export("later", passing, status="partial")
        c = self.export("complete-study", [passing[5]])
        report = self.result(a, b, c, "--diagnose", "--study", "early", "--signal", "required")
        self.assertEqual(len(report["matches"]), 1)
        diag = report["matches"][0]["diagnosis"]
        self.assertIsNone(diag["observations"]["required_items"])
        controls = {item["attempt_id"]: item for item in diag["instruction_controls"]}
        self.assertEqual(len(controls), 8)
        self.assertEqual([controls[item["attempt_id"]]["instructions"] for item in passing[:5]],
                         ["matching", "matching", "matching", "changed", "changed"])
        self.assertEqual(controls[passing[5]["attempt_id"]]["instructions"], "unknown")
        self.assertEqual(controls[passing[5]["attempt_id"]]["sources"]["later"],
                         {"row_status": "partial", "study_status": "partial"})
        self.assertEqual(controls[passing[5]["attempt_id"]]["sources"]["complete-study"],
                         {"row_status": "partial", "study_status": "assessed"})
        self.assertEqual(controls[passing[0]["attempt_id"]]["sources"]["later"],
                         {"row_status": "assessed", "study_status": "partial"})
        self.assertFalse(controls[passing[6]["attempt_id"]]["evidence_hash_present"])
        self.assertEqual(controls[passing[7]["attempt_id"]]["input"], "unknown")
        self.assertNotIn(passing[8]["attempt_id"], controls)
        self.assertEqual(diag["hypotheses"][0]["signals"], ["required:" + "1" * 64])

        # The subject can lack its instruction hash even when passing controls have known hashes.
        subject_unknown = self.export("unknown-subject", [dict(failure, instructions_sha256=None)])
        report = self.result(subject_unknown, b, "--diagnose", "--status", "fail")
        controls = {item["attempt_id"]: item for item in report["matches"][0]["diagnosis"]["instruction_controls"]}
        self.assertEqual(set(controls), {item["attempt_id"] for item in passing[:8]})
        for item in passing[:5]:
            control = controls[item["attempt_id"]]
            self.assertEqual(control["instructions"], "unknown")
            self.assertEqual(control["input"], "matching")
            self.assertTrue(control["evidence_hash_present"])

    def test_diagnose_mixed_partial_and_missing_observations(self):
        failure = row("mixed", status="fail", source_status="partial", evidence_sha256=None,
                      signals=["answer", "routes", "authority", "false_positives", "environment",
                               "other", "quality", "input_cap", "required:" + "1" * 64, "required:" + "2" * 64])
        missing = row("missing", repeat=2, status="unknown", source_status="missing", evidence_sha256=None)
        passing = row("pass", repeat=3)
        path = self.export("one", [failure, missing, passing], status="partial")
        complete_study = self.export("two", [failure])
        report = self.result(path, complete_study, "--diagnose")
        mixed, missing, passing = report["matches"]
        diag = mixed["diagnosis"]
        self.assertEqual(diag["observations"]["status"], "fail")
        self.assertEqual(diag["observations"]["signals"], sorted(failure["signals"]))
        self.assertEqual(diag["observations"]["sources"]["two"],
                         {"row_status": "partial", "study_status": "assessed"})
        self.assertEqual(passing["diagnosis"]["observations"]["sources"]["one"],
                         {"row_status": "assessed", "study_status": "partial"})
        self.assertEqual([item["signals"][0] for item in diag["hypotheses"]],
                         ["authority", "environment", "input_cap", "routes", "required:" + "1" * 64,
                          "quality", "answer", "false_positives", "other"])
        self.assertEqual(diag["hypotheses"][4]["signals"], ["required:" + "1" * 64, "required:" + "2" * 64])
        # The order matters: confirm the assessment and execution constraints,
        # then inspect routes, rubric and answer evidence before comparing controls.
        expected_checks = [
            "original assessment before interpreting",
            "original authorization",
            "execution environment and failure trace",
            "applicable context limit",
            "expected skills and available catalog",
            "hashed requirement in the original rubric",
            "original grading rubric",
            "original task and assessment",
            "reported findings against the original evidence",
            "original assessment for the recorded failure",
            "required-item results from the original rubric",
            "missing evidence in the original archive",
            "study design, grading, revision, instructions, arm and source completeness",
        ]
        checks = diag["prioritized_next_checks"]
        self.assertEqual(len(checks), len(expected_checks))
        for expected, check in zip(expected_checks, checks):
            self.assertIn(expected, check)
        self.assertEqual(missing["diagnosis"]["hypotheses"], [])
        self.assertEqual(missing["diagnosis"]["observations"]["status"], "unknown")
        self.assertEqual(passing["diagnosis"]["hypotheses"], [])
        self.assertEqual(passing["diagnosis"]["instruction_controls"], [])
        self.assertEqual(passing["diagnosis"]["observations"]["status"], "pass")
        private = "private answer text"
        invalid = self.export("bad", [dict(failure, signals=[private])])
        result = self.cli(invalid, "--diagnose")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertNotIn(private, result.stderr)


if __name__ == "__main__":
    unittest.main()
