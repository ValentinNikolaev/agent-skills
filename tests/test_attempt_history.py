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


if __name__ == "__main__":
    unittest.main()
