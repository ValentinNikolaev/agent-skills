import json
from pathlib import Path
import subprocess
import sys
import unittest


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "agent-plugins/skills/code-review/scripts/compare_review_numbers.py"
)


class ReviewNumberTests(unittest.TestCase):
    def run_script(self, pairs):
        rows = [
            {"location": "measure.go:42", "input": str(i), "basis": "public unit contract",
             "expected": expected, "actual": actual}
            for i, (expected, actual) in enumerate(pairs)
        ]
        return subprocess.run(
            [sys.executable, str(SCRIPT)], input=json.dumps(rows),
            capture_output=True, text=True, check=False,
        )

    def test_equal_rows_do_not_hide_an_exact_decimal_difference(self):
        result = self.run_script([
            ("3.10E-90", "31E-91"),
            ("9007199254740993", "9007199254740992"),
            ("2e-40", "2.01e-40"),
            ("9", "9.0"),
        ])
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["checked"], 4)
        self.assertEqual([row["input"] for row in report["mismatches"]], ["1", "2"])
        self.assertEqual(report["mismatches"][1]["actual"], "2.01e-40")

    def test_rejects_an_invalid_batch_without_returning_a_partial_result(self):
        for invalid in ("Infinity", "NaN", "unknown", 1.5):
            with self.subTest(invalid=invalid):
                result = self.run_script([("1", "2"), ("3", invalid)])
                self.assertEqual(result.returncode, 2)
                self.assertIn("row 2", result.stderr)
                self.assertEqual(result.stdout, "")
