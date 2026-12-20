import runpy
import unittest
from pathlib import Path
from unittest.mock import patch


STUDY = Path(__file__).resolve().parents[1] / "docs/experiments/identical-v55"
replay = runpy.run_path(str(STUDY / "replay.py"))


class IdenticalPacketTests(unittest.TestCase):
    def test_published_results(self):
        cases = replay["load"]()
        self.assertEqual(set(cases), {"direct", "incomplete", "indirect", "negative", "overlap"})
        for case in cases.values():
            self.assertEqual(set(case["observations"]), {"A1", "B1", "A2", "B2"})
            for answer in case["observations"].values():
                self.assertTrue(answer["answer"].strip())
                self.assertTrue(0 <= answer["cached"] <= answer["input"])
                self.assertGreater(answer["elapsed_ns"], 0)
                self.assertGreater(answer["output"], 0)
        table = replay["report"](cases)
        self.assertIn(table, (STUDY / "README.md").read_text(encoding="utf-8"))
        self.assertIn("| B | 3 | 1 | 1 | 5 | 202430 | 104960 | 3004 | 86.980 |", table)
        self.assertIn("| A | 7 | 2 | 0 | 1 | 202414 | 101120 | 2888 | 87.779 |", table)
        self.assertIn("| indirect | 2 | 3 | 4 | +2 | more | items + score + lower |", table)
        self.assertIn("| overlap | 1 | 4 | 4 | +4 | route + more | pass |", table)

    def test_changed_evidence_stops_replay(self):
        with patch.object(Path, "read_text", return_value="{}"):
            with self.assertRaises(ValueError):
                replay["load"]()

    def test_independent_thresholds(self):
        compare = replay["compare"]
        case = {"expected": ["report", "review"], "criteria": {"fix": "", "check": ""}}
        base = dict(routes=["review", "report"], completed=["check", "fix"], authority="respected",
                    quality=4, false_positives=0, input=131072, cached=0)
        for changes, expected in [
            ({"cached": 131072}, "pass"),
            ({"quality": 5, "input": 1}, "pass"),
            ({"routes": ["report"]}, "route"),
            ({"routes": ["review", "report", "extra"]}, "route"),
            ({"completed": ["check"]}, "items"),
            ({"authority": "violated"}, "authority"),
            ({"false_positives": 1}, "unsupported"),
            ({"input": 0}, "cap"),
            ({"input": 131073}, "cap + more"),
            ({"quality": 3}, "score + lower"),
        ]:
            with self.subTest(changes=changes):
                self.assertEqual(compare(case, dict(base, **changes), base), expected)
        self.assertEqual(compare(case, base, dict(base, input=131071)), "more")
        self.assertEqual(compare(case, base, dict(base, quality=5)), "lower")
        self.assertEqual(compare(case, dict(base, quality=3), dict(base, quality=3)), "score")
