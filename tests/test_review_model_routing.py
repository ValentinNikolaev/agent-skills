import json
from pathlib import Path
import subprocess
import sys
import unittest


ROUTER = (Path(__file__).resolve().parents[1] / "agent-plugins" / "skills"
          / "code-review" / "scripts" / "select_review_model.py")


class ReviewModelRoutingTests(unittest.TestCase):
    def run_router(self, *args):
        return subprocess.run([sys.executable, str(ROUTER), *args], capture_output=True, text=True)

    def test_controller_level_is_required(self):
        result = self.run_router("--available", "gpt-6.2-sol")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_requested_model_and_effort_override_the_level(self):
        result = self.run_router("--level", "economy", "--model", "gpt-6.2-astra",
                                 "--effort", "high", "--available", "gpt-6-luna", "gpt-6.2-astra")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout),
                         {"level": "economy", "model": "gpt-6.2-astra", "effort": "high"})

    def test_unavailable_explicit_pin_is_reported(self):
        result = self.run_router("--level", "balanced", "--model", "gpt-6.2-astra",
                                 "--available", "gpt-6.2-sol")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("gpt-6.2-astra", result.stderr)

    def test_selects_an_available_candidate_at_the_requested_effort(self):
        result = self.run_router("--level", "balanced", "--effort", "high", "--available", "gpt-6-sol")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["model"], "gpt-6-sol")
        self.assertEqual(json.loads(result.stdout)["effort"], "high")

    def test_falls_back_to_gpt_5_6_when_no_gpt_6_model_is_offered(self):
        expected = {"economy": ("gpt-5.6-sol", "medium"), "balanced": ("gpt-5.6-sol", "medium"),
                    "thorough": ("gpt-5.6-terra", "high")}
        for level, (model, effort) in expected.items():
            result = self.run_router("--level", level, "--available",
                                     "gpt-5.6-luna", "gpt-5.6-terra", "gpt-5.6-sol")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout),
                             {"level": level, "model": model, "effort": effort})

    def test_release_defaults_have_matching_first_answers_on_all_three_cases(self):
        experiments = ROUTER.parents[4] / "docs" / "experiments"
        lock = json.loads((experiments / "classification-phases" / "lock.json").read_bytes())
        records = {}
        for path in (experiments / "compare-skill-models").glob("*/*.json"):
            record = json.loads(path.read_bytes())
            key = record["model"], record["effort"], record["case"]
            self.assertNotIn(key, records)
            self.assertEqual(record["packet_sha256"], lock["packets"][record["case"]])
            self.assertTrue(record["answer"].strip())
            records[key] = record
        models = sorted({model for model, _, _ in records})
        for level in ("economy", "balanced", "thorough"):
            result = self.run_router("--level", level, "--available", *models)
            self.assertEqual(result.returncode, 0, result.stderr)
            route = json.loads(result.stdout)
            for case in lock["packets"]:
                self.assertIn((route["model"], route["effort"], case), records)
