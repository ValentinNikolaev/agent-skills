"""Offline regression controls for the registered v56 routing correction."""

import copy
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import skill_regression as gate


BASELINE = "ec6672eb25a18a869fbc171de4667ac609584c85"
CANDIDATE = "b9702aad9eeae9492f3572020befd4365f0adf7d"
EXPECTED = {
    "humanizer-negative-drafting": ["editorial-writing"],
    "pages-audit-negative": ["code-review"],
    "console-ux-negative-shell-logic": ["debugging-and-error-recovery"],
}
ORIGINAL_KEYS = {
    "humanizer-negative-drafting": "7158f4024d164fbadbdd5e27ba44b4fcc1dba1fe311127b68e19a08c9e5cb340",
    "pages-audit-negative": "8e39fc9f7c275b1a20fe745c3499be0ed547fd4428ff76eabe70311a45ff6294",
    "console-ux-negative-shell-logic": "289ce61f8d7c0177289485ee2c5ecddb798881ead09104d1dc5f6ee1293a91ab",
}


class SyntheticV56Routes(unittest.TestCase):
    def test_historical_registration_is_literal_and_fail_closed(self):
        self.assertEqual(gate.V56_ORIGINAL_PLAN,
            "b1cc52cb20ae3d4aba39997f1af54d8d0bc7c162b21d684e6e572b49532100e1")
        self.assertEqual(gate.SUBSCRIPTION_DELIVERIES, [
            "2c1e7054172eb80ac804015ebe35452ec710d0f656c7c03ff5a5ee795de3b783",
            "e52d3fffa5fd96db52e622d4500db86f765e89c7124c97c87484a234f7c8e6b6"])

    @staticmethod
    def comparison_inputs():
        names = {"humanizer", "github-pages-audit", "console-ux-design",
                 "editorial-writing", "code-review", "debugging-and-error-recovery"}
        tree = {gate.CASES: "100644 blob " + "a" * 40,
                "docs/marketplace-migration.md": "100644 blob " + "a" * 40}
        tree.update({f"agent-plugins/skills/{name}/SKILL.md": "100644 blob " + "a" * 40
                     for name in names})
        changed_tree = dict(tree)
        changed_tree["docs/marketplace-migration.md"] = "100644 blob " + "b" * 40
        files = {path: b"" for path in tree}
        prompts = {
            "humanizer-negative-drafting": ("humanizer",
                "Write a new LinkedIn post about retries using our project voice. There is no draft to edit."),
            "pages-audit-negative": ("github-pages-audit",
                "Review the source-code diff for backend concurrency bugs and implement the fixes."),
            "console-ux-negative-shell-logic": ("console-ux-design",
                "Fix the quoting and conditional logic bug in this Bash script; its command syntax, output, and user experience must remain unchanged."),
        }
        rows = {}
        for key, (case_id, _) in gate.V56_ROUTES.items():
            skill, prompt = prompts[case_id]
            row = dict(id=case_id, skill=skill, category="negative",
                       prompt=prompt, expected_skills=[])
            assert gate.digest(row) == ORIGINAL_KEYS[case_id] == key
            rows[key] = row
        for index in range(510):
            rows[f"synthetic-{index}"] = dict(id=f"other-{index}",
                skill="humanizer", category="negative", prompt="Other task",
                expected_skills=[])
        return (tree, changed_tree), (files, files), rows

    def test_plan_applies_exact_routes_and_rejects_changed_input(self):
        trees, files, rows = self.comparison_inputs()
        def make_plan():
            with patch.object(gate, "snapshot", side_effect=trees), \
                 patch.object(gate, "contents", side_effect=files), \
                 patch.object(gate, "cases", return_value=rows), \
                 patch.object(gate, "SUBSCRIPTION_DELIVERIES", list(map(gate.digest, trees))):
                return gate.plan("v55.1.0", BASELINE, CANDIDATE)
        with patch.object(gate, "trusted_v56_routes", side_effect=lambda value: value):
            original = make_plan()
        self.assertEqual(len(original["cases"]), 513)
        with patch.object(gate, "V56_ORIGINAL_PLAN", gate.digest(original)):
            corrected = make_plan()
            expected = EXPECTED
            actual = {row["id"]: row["expected_skills"] for row in corrected["cases"].values()
                      if row["id"] in expected}
            self.assertEqual(actual, expected)
            before = {row["id"]: row for row in original["cases"].values()}
            after = {row["id"]: row for row in corrected["cases"].values()}
            self.assertEqual(before.keys(), after.keys())
            self.assertEqual(sum(case_id.startswith("other-") for case_id in before), 510)
            for case_id in before.keys() - EXPECTED.keys():
                self.assertEqual(before[case_id], after[case_id])
            self.assertEqual((len(corrected["cases"]), corrected["pairs"],
                              corrected["observations"]), (513, 1026, 2052))
            self.assertNotEqual(gate.subscription_plan(original),
                                gate.subscription_plan(corrected))
            mutated = copy.deepcopy(rows)
            mutated[next(iter(gate.V56_ROUTES))]["prompt"] += " now"
            with patch.object(gate, "snapshot", side_effect=trees), \
                 patch.object(gate, "contents", side_effect=files), \
                 patch.object(gate, "cases", return_value=mutated), \
                 patch.object(gate, "SUBSCRIPTION_DELIVERIES", list(map(gate.digest, trees))):
                with self.assertRaisesRegex(ValueError, "stale v56 routing comparison"):
                    gate.plan("v55.1.0", BASELINE, CANDIDATE)
            first = next(row for row in corrected["cases"].values()
                         if row["id"] == "humanizer-negative-drafting")
            first["expected_skills"].append("wrong")
            self.assertEqual({row["id"]: row["expected_skills"] for row in make_plan()["cases"].values()
                              if row["id"] == "humanizer-negative-drafting"},
                             {"humanizer-negative-drafting": ["editorial-writing"]})

            unregistered = copy.deepcopy(original)
            unregistered["deliveries"][1] = "f" * 64
            self.assertIs(gate.trusted_v56_routes(unregistered), unregistered)

    def test_subscription_decision_requires_each_exact_corrected_route(self):
        fixture_path = Path(__file__).with_name("test_subscription_regression.py")
        spec = importlib.util.spec_from_file_location("subscription_fixture", fixture_path)
        fixture_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fixture_module)
        SubscriptionProtocol = fixture_module.SubscriptionProtocol
        owner = {"humanizer-negative-drafting": "humanizer",
                 "pages-audit-negative": "github-pages-audit",
                 "console-ux-negative-shell-logic": "console-ux-design"}
        for case_id, routes in EXPECTED.items():
            with self.subTest(case=case_id):
                fixture = SubscriptionProtocol("test_complete_counterbalanced_schedule")
                fixture.setUp()
                comparison, evidence = fixture.comparison, fixture.evidence
                expected = routes[0]
                comparison["cases"][fixture.key]["expected_skills"] = [expected]
                comparison["catalogs"] = [[expected, owner[case_id]],
                                          [expected, owner[case_id]]]
                evidence["plan"] = gate.subscription_plan(comparison)
                evidence["freeze"] = gate.digest([evidence["plan"], evidence["study"],
                    evidence["profiles"], evidence["rubrics"], evidence["changes"]])
                for pair in evidence["pairs"]:
                    for side in ("baseline", "candidate"):
                        pair[side]["trial"] = gate.digest([evidence["freeze"],
                            fixture.key, pair["client"], pair["run"], side])
                        pair[side]["routes"] = [expected]
                        pair[side]["activated"] = [expected]
                self.assertIn("subscription", gate.subscription_decision(comparison, evidence))
                for wrong in ([], [owner[case_id]], [expected, owner[case_id]]):
                    bad = copy.deepcopy(evidence)
                    result = bad["pairs"][0]["candidate"]
                    result["routes"] = wrong
                    result["activated"] = wrong
                    if not wrong:
                        result["activation_state"] = "calibrated-empty"
                        result["calibration"] = bad["profiles"]["codex"]["calibration_empty"]
                    with self.assertRaises(ValueError):
                        gate.subscription_decision(comparison, bad)

if __name__ == "__main__":
    unittest.main()
