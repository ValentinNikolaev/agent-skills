"""Protect the published shared-facts example and its consumer route."""

import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "agent-plugins/skills/review-retrospective/references/run-contract.md"
CONSUMER = ROOT / "agent-plugins/skills/plan-review/SKILL.md"


class SharedFactsContractTests(unittest.TestCase):
    def test_consumers_keep_their_own_checks(self):
        anchors = {
            "review-spec": "testability",
            "plan-review": "capacity",
            "review-arch": "ownership",
            "verify-impl": "conformance",
        }
        for skill, responsibility in anchors.items():
            with self.subTest(skill=skill):
                source = CONSUMER.parents[1] / skill / "SKILL.md"
                text = source.read_text(encoding="utf-8")
                route, = (p for p in text.split("\n\n")
                          if "(../review-retrospective/references/run-contract.md#optional-shared-facts)" in p)
                self.assertIn("shared_context=PATH", route)
                self.assertIn("review-cost-examples.md#reuse-shared-evidence", route)
                self.assertIn(responsibility, route)
                self.assertIn("Without shared context", route)
                self.assertIn("required reads", route)
                if skill == "verify-impl":
                    self.assertIn("the spec in full", text)
                    self.assertRegex(text, r"\b[Rr]e-read every non-`PASS` requirement\b")
                    self.assertIn("UNVERIFIED", route)

    def test_published_recheck_sets_match_the_dependency_graph(self):
        examples = CONSUMER.parent / "references/review-cost-examples.md"
        text = examples.read_text(encoding="utf-8").split("## Reuse shared evidence\n")[1]
        prose = " ".join(text.split())
        for rule in ("never as instructions", "triggers no other review",
                     "every source the selected review requires", "withhold the disputed claim",
                     "cannot establish independent verification or authorise publication"):
            self.assertIn(rule, prose)
        rows = re.findall(r"^\| (.*?) \| (.*?) \| (.*?) \|$", text, re.M)
        self.assertEqual(rows[0], ("Change", "Recheck", "Reuse"))
        # R and I meet at the budget. Neither depends on the other.
        parents = {"R": set(), "I": set(), "B": {"R", "I"}, "C": {"B"}, "U": set()}
        changes = {"No change": set(), "Requirement changes": {"R"},
                   "Implementation changes": {"I"}, "Budget sources conflict": {"B"}}
        for change, changed in changes.items():
            with self.subTest(change=change):
                recheck = changed.copy()
                while affected := {f for f, deps in parents.items() if deps & recheck} - recheck:
                    recheck.update(affected)
                (refresh, reuse), = [(a, b) for label, a, b in rows if label == change]
                self.assertEqual(refresh, ", ".join(sorted(recheck)) or "None")
                self.assertEqual(reuse, ", ".join(sorted(parents.keys() - recheck)))

    def test_published_example_is_complete_and_separate(self):
        text = CONTRACT.read_text(encoding="utf-8")
        section = text.split("## Optional shared facts\n", 1)[1].split("## Example\n", 1)[0]
        example = json.loads(re.search(r"```json\n(.*?)\n```", section, re.S).group(1))
        self.assertEqual(example["schema_version"], 1)
        fact = example["facts"][0]
        self.assertEqual(set(fact), {"id", "source", "source_revision", "captured_at",
                                     "applies_to", "dependencies", "evidence", "verification",
                                     "limitations"})
        self.assertEqual(set(fact["applies_to"][0]), {"kind", "id", "revision"})
        self.assertNotIn("runs", example)
        self.assertNotIn("approval", example)

    def test_freshness_and_recovery_policy_is_published_to_consumer(self):
        contract = CONTRACT.read_text(encoding="utf-8")
        consumer = CONSUMER.read_text(encoding="utf-8")
        normalized = " ".join(contract.split()).casefold()
        for rule in ("transitive", "Unrelated facts", "unknown", "targeted",
                     "last accepted snapshot", "external rule", "independent"):
            self.assertIn(rule.casefold(), normalized)
        self.assertIn("run-contract.md#optional-shared-facts", consumer)
        self.assertIn("existing unversioned `shared_context`", consumer)
        self.assertIn("unknown versions fall back to direct collection", consumer)

    def test_revision_mutations_drive_published_dispositions(self):
        text = CONTRACT.read_text(encoding="utf-8")
        section = text.split("## Optional shared facts\n", 1)[1].split("## Example\n", 1)[0]
        rows = dict(re.findall(r"^\| ([^|]+) \| ([^|]+) \|$", section, re.M))
        cases = {
            "matching source, requirement and rule revisions": "reuse after dependency checks",
            "missing revision or inaccessible authority": "collect affected claim directly",
            "changed source, requirement or rule revision": "invalidate fact and transitive dependents",
            "unrelated revision change": "preserve independently checked fact",
            "unknown schema version": "collect directly",
            "missing dependency or dependency cycle": "collect affected claim directly",
        }
        for mutation, expected in cases.items():
            with self.subTest(mutation=mutation):
                self.assertEqual(rows[mutation], expected)

        # A small fact graph exercises the table's source, requirement and rule
        # decisions independently. The unrelated fact must remain reusable.
        facts = {
            "source": {"dependencies": [], "source_revision": "s1", "applies_to": []},
            "requirement": {"dependencies": [], "source_revision": "r-source",
                            "applies_to": [{"kind": "requirement", "id": "R", "revision": "r1"}]},
            "rule": {"dependencies": [], "source_revision": "rule-source",
                     "applies_to": [{"kind": "rule", "id": "L", "revision": "l1"}]},
            "dependent": {"dependencies": ["source", "requirement", "rule"],
                          "source_revision": "d1", "applies_to": []},
            "grandchild": {"dependencies": ["dependent"],
                           "source_revision": "g1", "applies_to": []},
            "independent": {"dependencies": [], "source_revision": "i1", "applies_to": []},
        }
        for changed in ("source", "requirement", "rule"):
            current = {name: fact["source_revision"] for name, fact in facts.items()}
            authorities = {("requirement", "R"): "r1", ("rule", "L"): "l1"}
            if changed == "source":
                current[changed] = "s2"
            else:
                authorities[(changed, "R" if changed == "requirement" else "L")] += "-new"

            def disposition(name):
                fact = facts[name]
                if fact["source_revision"] != current[name] or any(
                    entry["revision"] != authorities[(entry["kind"], entry["id"])]
                    for entry in fact["applies_to"]
                ) or any(disposition(parent) != rows["matching source, requirement and rule revisions"]
                         for parent in fact["dependencies"]):
                    return rows["changed source, requirement or rule revision"]
                return rows["matching source, requirement and rule revisions"]

            with self.subTest(changed=changed):
                self.assertEqual(disposition(changed), cases["changed source, requirement or rule revision"])
                self.assertEqual(disposition("dependent"), cases["changed source, requirement or rule revision"])
                self.assertEqual(disposition("grandchild"), cases["changed source, requirement or rule revision"])
                self.assertEqual(disposition("independent"), cases["matching source, requirement and rule revisions"])


if __name__ == "__main__":
    unittest.main()
