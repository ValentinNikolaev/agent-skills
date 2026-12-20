"""Offline controls for the frozen v55 review comparison."""

import importlib.util
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout


ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "docs/experiments/code-review-v55"
spec = importlib.util.spec_from_file_location("review_v55_benchmark", HERE / "benchmark.py")
benchmark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark)


class FrozenReviewBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self.manifest = benchmark.check()
        self.key = benchmark.load("grading-key.json")
        self.answer = {}
        for case in self.manifest["cases"]:
            expected = self.key[case["id"]]
            packet = (HERE / case["input"]).read_text(encoding="utf-8")
            quote = "## Before" if "## Before" in packet else "# Supplied"
            selected = {f"findings:{x}" for x in expected["findings"]} | {f"coverage:{x}" for x in expected["coverage"]}
            self.answer[case["id"]] = {**{field: list(expected[field]) for field in ("findings", "coverage", "limits")},
                                       "route": expected["route"],
                                       "evidence": {x: {"quote": quote, "reason": "fixture observation"} for x in selected}}

    def test_complete_control_and_mutations(self):
        self.assertTrue(benchmark.grade(self.answer, self.manifest, self.key)["pass"])
        row = self.answer["q14"]
        row["findings"].remove("a")
        del row["evidence"]["findings:a"]
        result = benchmark.grade(self.answer, self.manifest, self.key)
        self.assertEqual(result["rows"]["q14"]["lost_findings"], ["a"])
        self.assertFalse(result["pass"])
        row["findings"].append("b")
        row["evidence"]["findings:b"] = {"quote": "## Before", "reason": "invented"}
        self.assertEqual(benchmark.grade(self.answer, self.manifest, self.key)["rows"]["q14"]["invented_findings"], ["b"])

    def test_coverage_loss_survives_same_verdict(self):
        row = self.answer["q27"]
        row["coverage"].remove("b")
        del row["evidence"]["coverage:b"]
        result = benchmark.grade(self.answer, self.manifest, self.key)
        self.assertEqual(result["rows"]["q27"]["coverage_loss"], ["b"])
        self.assertEqual(result["rows"]["q27"]["lost_findings"], [])

    def test_missing_evidence_and_routes_fail(self):
        del self.answer["q38"]["evidence"]["findings:a"]
        with self.assertRaisesRegex(ValueError, "needs evidence"):
            benchmark.grade(self.answer, self.manifest, self.key)
        self.answer["q38"]["evidence"]["findings:a"] = {"quote": "## Before", "reason": "restored"}
        self.answer["q72"]["route"] = "delta-small"
        self.assertTrue(benchmark.grade(self.answer, self.manifest, self.key)["rows"]["q72"]["route_regression"])

    def test_frozen_sources_and_line_endings(self):
        report = benchmark.load("route-cost-v54.json")
        self.assertEqual(report["base_sha"], benchmark.BASE)
        self.assertEqual(report["common_words"], sum(x["words"] for x in report["common"]))
        self.assertEqual(report["comparable_core_words"], report["body_words"] + next(x["words"] for x in report["standard_mandatory"] if x["path"].endswith("finder-and-verifier.md")))
        self.assertEqual(report["comparable_core_words"], 6367)
        route = report["common"] + report["standard_mandatory"] + report["repository_mandatory"] + report["controller_mandatory"]
        self.assertEqual(report["entire_standard_route_words"], sum(x["words"] for x in route) +
                         sum(x["words"] for x in report["conditional_applicable"]["sections"]))
        self.assertEqual(report["conditional_applicable"]["path"],
                         "agent-plugins/skills/code-review/references/conditional-checks.md")
        for case in self.manifest["cases"]:
            self.assertNotIn(b"\r", (HERE / case["input"]).read_bytes())

    def test_route_definition_cannot_change_without_a_new_freeze(self):
        original = benchmark.digest

        def altered(path):
            return "0" * 64 if path.name == "route-cost-v54.json" else original(path)

        with patch.object(benchmark, "digest", side_effect=altered):
            with self.assertRaisesRegex(ValueError, "route definition changed"):
                benchmark.check()

    def test_offline_failure_controls(self):
        # Independent-verifier, mandatory-reference and display-cap loss are
        # distinct from the final verdict and from case-level findings.
        result = benchmark.grade(self.answer, self.manifest, self.key)
        self.assertTrue(result["pass"])
        self.answer["q63"]["limits"].remove("c")
        self.assertEqual(benchmark.grade(self.answer, self.manifest, self.key)["rows"]["q63"]["missing_limits"], ["c"])
        self.answer["q46"]["limits"].append("a")
        self.assertEqual(benchmark.grade(self.answer, self.manifest, self.key)["rows"]["q46"]["invented_limits"], ["a"])

    def test_crlf_checkout_and_lf_export_without_git_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            isolated = Path(tmp) / "benchmark"
            shutil.copytree(HERE, isolated, ignore=shutil.ignore_patterns("__pycache__"))
            for path in (isolated / "inputs").glob("*.txt"):
                path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
            with patch.object(benchmark, "HERE", isolated):
                self.assertEqual(len(benchmark.check()["cases"]), 8)
                output = Path(tmp) / "export"
                with patch("sys.argv", ["benchmark.py", "export", str(output)]), redirect_stdout(io.StringIO()):
                    self.assertEqual(benchmark.main(), 0)
                for case in self.manifest["cases"]:
                    self.assertNotIn(b"\r", (output / (case["id"] + ".txt")).read_bytes())
                with patch("sys.argv", ["benchmark.py", "export", str(isolated)]), redirect_stdout(io.StringIO()):
                    self.assertEqual(benchmark.main(), 2)


if __name__ == "__main__":
    unittest.main()
