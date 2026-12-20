"""The candidate cost gate counts all declared mandatory standard-route reads."""

import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("review_route_cost", ROOT / "scripts/measure_review_v55_route.py")
route = importlib.util.module_from_spec(spec)
spec.loader.exec_module(route)


class RouteCostTests(unittest.TestCase):
    def test_candidate_uses_the_frozen_route_and_meets_both_limits(self):
        result = route.measure()
        self.assertEqual(result["baseline_full_words"], 15371)
        self.assertEqual(result["baseline_core_words"], 6367)
        self.assertTrue(result["core_pass"], result)
        self.assertTrue(result["full_pass"], result)
        self.assertEqual(len(result["sections"]), 5)
        self.assertEqual(len(result["files"]), 11)

    def test_new_compulsory_read_is_counted_even_if_renamed(self):
        with patch.object(route, "EXTRA_READS", ("agent-plugins/skills/code-review/references/quick-review.md",)):
            result = route.measure()
        self.assertGreater(result["candidate_full_words"], route.measure()["candidate_full_words"])
        self.assertFalse(result["full_pass"])

    def test_missing_compulsory_section_fails_closed(self):
        with patch.object(route, "EXTRA_SECTIONS", (("agent-plugins/skills/code-review/references/conditional-checks.md", "missing"),)):
            with self.assertRaisesRegex(ValueError, "missing or ambiguous"):
                route.measure()


if __name__ == "__main__":
    unittest.main()
