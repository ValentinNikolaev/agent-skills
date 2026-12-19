"""Offline controls for route cost accounting."""

import importlib.util
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("route_cost", ROOT / "scripts/route_cost.py")
route_cost = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(route_cost)


class RouteCostTests(unittest.TestCase):
    def test_routes_growth_overlap_and_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "skill"
            (root / "agents").mkdir(parents=True)
            (root / "references").mkdir()
            (root / "agents/openai.yaml").write_text("catalogue")
            (root / "SKILL.md").write_text(" ".join(["body"] * 4200))
            (root / "references/finder.md").write_text(" ".join(["finder"] * 2145))
            (root / "references/optional.md").write_text("optional")
            # A cycle and a duplicate link do not constitute further reads.
            (root / "references/finder.md").write_text(
                " ".join(["finder"] * 2145) + "\n[cycle](../SKILL.md) [cycle](../SKILL.md)")
            data = {"schema_version": 1, "skill_dir": "skill", "routes": [
                {"role": "finder", "mode": "standard", "mandatory": ["references/finder.md", "references/finder.md"],
                 "reads": ["SKILL.md", "references/finder.md", "references/finder.md"],
                 "recovery_reads": ["references/finder.md"]},
                {"role": "verifier", "mode": "quick", "conditional_loaded": ["references/optional.md"],
                 "reads": ["SKILL.md"]},
            ], "attempts": [
                {"run_id": "parent", "completed": True, "includes_children": True,
                 "usage": {"input_tokens": 100, "cached_input_tokens": 20,
                 "output_tokens": 10}, "timing": {"elapsed_seconds": 12}},
                {"run_id": "child", "parent_run_id": "parent", "usage": {"input_tokens": 40,
                 "cached_input_tokens": 5, "output_tokens": 3}, "timing": {"elapsed_seconds": 5}},
                {"run_id": "failed", "completed": False, "usage": {"input_tokens": 50,
                 "cached_input_tokens": 0, "output_tokens": 4}, "timing": {"elapsed_seconds": 8}}]}
            result = route_cost.report(data, Path(tmp))
            finder = result["routes"][0]
            self.assertEqual(finder["body_words"], 4200)
            self.assertGreater(finder["mandatory_reference_words"], 2145)
            self.assertEqual(finder["declared_route_words"], finder["catalogue_words"] + 4200 + finder["mandatory_reference_words"])
            self.assertEqual(finder["observed_repeated_read_words"], 2 * finder["mandatory_reference_words"])
            self.assertGreater(result["execution"]["repeated_read_words"], finder["observed_repeated_read_words"])
            self.assertEqual(result["observed"]["input_tokens"], 150)
            self.assertEqual(result["per_completion"]["input_tokens"], 150)
            self.assertEqual(result["routes"][1]["observed_read_words"], 4200)
            (root / "references/finder.md").write_text(" ".join(["finder"] * 2145))
            baseline = route_cost.report(data, Path(tmp))["routes"][0]
            self.assertEqual(baseline["body_words"] + baseline["mandatory_reference_words"], 6345)
            self.assertEqual(baseline["declared_route_words"], finder["declared_route_words"] - 2)
            # Moving unchanged material to another mandatory file saves nothing.
            (root / "SKILL.md").write_text(" ".join(["body"] * 4199))
            (root / "references/extra.md").write_text("body")
            data["routes"][0]["mandatory"].append("references/extra.md")
            self.assertEqual(route_cost.report(data, Path(tmp))["routes"][0]["declared_route_words"], baseline["declared_route_words"])
            data["attempts"][2]["usage"]["input_tokens"] = None
            self.assertIsNone(route_cost.report(data, Path(tmp))["observed"]["input_tokens"])

    def test_real_standard_review_entry(self):
        data = {"schema_version": 1,
                "skill_dir": "agent-plugins/skills/code-review",
                "routes": [{"role": "finder", "mode": "standard",
                            "mandatory": ["references/finder-and-verifier.md"]}]}
        result = route_cost.report(data, ROOT)["routes"][0]
        source = (ROOT / data["skill_dir"] / "SKILL.md").read_text(encoding="utf-8-sig")
        body = source.split("---", 2)[2]
        self.assertEqual(result["body_words"], len(body.split()))
        self.assertEqual(result["mandatory_reference_words"], len((ROOT / data["skill_dir"] /
                         "references/finder-and-verifier.md").read_text(encoding="utf-8-sig").split()))
        self.assertEqual(result["comparable_core_words"], result["body_words"] + result["mandatory_reference_words"])
        self.assertEqual(result["declared_route_words"], result["comparable_core_words"] +
                         result["body_frontmatter_words"] + result["catalogue_words"])

    def test_frontmatter_is_separate_but_still_costs_a_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "skill"
            (root / "agents").mkdir(parents=True)
            (root / "agents/openai.yaml").write_text("catalogue")
            (root / "SKILL.md").write_text("---\nname: example\n---\nbody text")
            row = route_cost.report({"schema_version": 1, "skill_dir": "skill", "routes":
                                     [{"role": "finder", "mode": "standard", "reads": ["SKILL.md"]}]}, Path(tmp))["routes"][0]
            self.assertEqual(row["body_words"], 2)
            self.assertEqual(row["body_frontmatter_words"], 4)
            self.assertEqual(row["observed_read_words"], 6)
            self.assertEqual(row["declared_route_words"], 7)

    def test_invalid_measurements_and_missing_route_file_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "skill"
            (root / "agents").mkdir(parents=True)
            (root / "agents/openai.yaml").write_text("meta")
            (root / "SKILL.md").write_text("body")
            with self.assertRaisesRegex(ValueError, "at least one route"):
                route_cost.report({"schema_version": 1, "skill_dir": "skill", "routes": []}, Path(tmp))
            data = {"schema_version": 1, "skill_dir": "skill",
                    "routes": [{"role": "finder", "mode": "standard", "mandatory": ["missing.md"]}]}
            with self.assertRaisesRegex(ValueError, "missing"):
                route_cost.report(data, Path(tmp))
            data["routes"][0]["mandatory"] = []
            data["attempts"] = [{"run_id": "p", "completed": True,
                                  "usage": {"input_tokens": 1, "cached_input_tokens": 2}}]
            with self.assertRaisesRegex(ValueError, "cached input"):
                route_cost.report(data, Path(tmp))
            data["attempts"][0]["usage"]["cached_input_tokens"] = 0
            data["attempts"].append({"run_id": "c", "parent_run_id": "p"})
            with self.assertRaisesRegex(ValueError, "include children"):
                route_cost.report(data, Path(tmp))


if __name__ == "__main__":
    unittest.main()
