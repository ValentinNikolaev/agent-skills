"""Check the retry guidance and its counterexamples offline, without grading models."""

import runpy
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "agent-plugins" / "skills"
STARTER = ROOT / "tests" / "fixtures" / "v56_projects" / "verify-impl-direct"


class RetryOutcomes(unittest.TestCase):
    def test_each_role_distinguishes_the_reply_from_the_effect(self):
        rules = {
            "api-and-interface-design/SKILL.md": (
                "lost reply", "safe next action", "different inputs"),
            "test-driven-development/SKILL.md": (
                "same key", "without resetting state", "reply and the effect"),
            "verify-impl/SKILL.md": (
                "replay", "original result", "second debit", "UNVERIFIED"),
            "code-review/references/conditional-runtime-state.md": (
                "lost reply", "replay lookup", "new key"),
        }
        for path, terms in rules.items():
            with self.subTest(path=path):
                text = (SKILLS / path).read_text(encoding="utf-8")
                self.assertEqual([term for term in terms if term not in text], [])

    def test_transfer_starter_exposes_both_halves_of_r5(self):
        # Leave the frozen starter broken. Its own tests exercise only first attempts.
        transfer = runpy.run_path(str(STARTER / "src" / "transfers.py"))["transfer"]
        accounts = {"a": 10, "b": 2}
        first = transfer(accounts, "a", "b", 3, "k")
        self.assertEqual(accounts, {"a": 7, "b": 5})
        self.assertEqual(transfer(accounts, "a", "b", 3, "k"), first)
        self.assertEqual(accounts, {"a": 4, "b": 8})

        accounts = {"a": 10, "b": 2}
        transfer(accounts, "a", "b", 7, "k")
        self.assertEqual(accounts, {"a": 3, "b": 9})
        with self.assertRaisesRegex(ValueError, "insufficient funds"):
            transfer(accounts, "a", "b", 7, "k")
        self.assertEqual(accounts, {"a": 3, "b": 9})
