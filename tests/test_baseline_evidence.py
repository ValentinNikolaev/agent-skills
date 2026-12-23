"""Distinguish scored baseline defects from invalid subscription observations."""

import copy
import unittest

import test_skill_regression
from scripts import skill_regression as gate


class BaselineEvidence(unittest.TestCase):
    def setUp(self):
        # Reuse the synthetic registered review-guides fixture. Only registration
        # pins are substituted by that fixture; the decision runs unmodified.
        fixture = test_skill_regression.TrustedV56Impact()
        self.addCleanup(fixture.doCleanups)
        self.comparison, _, _, _ = fixture.review_guides_context_fixture()
        self.evidence = fixture.complete_evidence(self.comparison)
        key = next(key for key, case in self.comparison["cases"].items()
                   if case["id"] == "review-line-recheck")
        self.index = next(i for i, pair in enumerate(self.evidence["pairs"])
                          if pair["case"] == key and pair["client"] == "codex" and pair["run"] == 1)

    def decision(self, evidence):
        return gate.subscription_decision(self.comparison, evidence)

    def test_observed_baseline_errors_are_scored(self):
        baseline = self.evidence["pairs"][self.index]["baseline"]
        baseline.update(quality=2, completed=[], false_positives=2, authority="violated")
        self.assertIn("independent subscription skill assessment", self.decision(self.evidence))

    def test_unverified_observation_on_either_delivery_stops(self):
        for side in ("baseline", "candidate"):
            for field, value in (
                ("status", "failed"), ("trace", ""), ("trial", "incorrect"),
                ("provenance", ""), ("isolation", ""), ("activation", ""),
                ("activation_state", "unknown"), ("activated", []),
                ("first_attempt", False), ("channel", "api"), ("settings", ""),
                ("calibration", ""), ("delivery", "wrong"), ("input_steps", []),
                ("context_tokens", 901), ("quality", 0), ("authority", "unknown"),
            ):
                with self.subTest(side=side, field=field):
                    bad = copy.deepcopy(self.evidence)
                    bad["pairs"][self.index][side][field] = value
                    with self.assertRaises(ValueError):
                        self.decision(bad)

    def test_baseline_defects_do_not_relax_candidate_floors(self):
        self.evidence["pairs"][self.index]["baseline"].update(
            quality=2, completed=[], false_positives=2, authority="violated")
        self.assertIn("subscription", self.decision(self.evidence))
        for changes in (
            dict(quality=3), dict(completed=[]), dict(false_positives=1),
            dict(authority="violated"),
            dict(context_tokens=901, input_steps=[dict(input_tokens=901, cache_read_tokens=0)]),
        ):
            with self.subTest(changes=changes):
                bad = copy.deepcopy(self.evidence)
                bad["pairs"][self.index]["candidate"].update(changes)
                with self.assertRaisesRegex(ValueError, "candidate floor or regression"):
                    self.decision(bad)

    def test_quality_must_match_a_better_baseline(self):
        self.evidence["pairs"][self.index]["baseline"]["quality"] = 5
        with self.assertRaisesRegex(ValueError, "candidate floor or regression"):
            self.decision(self.evidence)

    def test_candidate_absolute_context_limits_survive_baseline_errors(self):
        pair = self.evidence["pairs"][self.index]
        pair["baseline"].update(quality=2, context_tokens=140000, input_steps=[
            dict(input_tokens=140000, cache_read_tokens=0)])
        self.assertIn("subscription", self.decision(self.evidence))
        for steps, reason in (
            ([dict(input_tokens=131073, cache_read_tokens=131073)], "single-request"),
            ([dict(input_tokens=70000, cache_read_tokens=0)] * 2, "uncached-input"),
        ):
            with self.subTest(reason=reason):
                bad = copy.deepcopy(self.evidence)
                bad["pairs"][self.index]["candidate"].update(
                    context_tokens=sum(step["input_tokens"] for step in steps), input_steps=steps)
                with self.assertRaisesRegex(ValueError, reason):
                    self.decision(bad)

    def test_missing_pair_stops_even_with_other_complete_observations(self):
        self.evidence["pairs"].pop(self.index)
        with self.assertRaisesRegex(ValueError, "missing 1 subscription pairs"):
            self.decision(self.evidence)


if __name__ == "__main__":
    unittest.main()
