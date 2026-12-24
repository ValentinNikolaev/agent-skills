"""Check which named assertions catch a repeated debit, without running a model."""

import runpy
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "agent-plugins" / "skills"
STARTER = ROOT / "tests/fixtures/v56_projects/verify-impl-direct/src/transfers.py"


def replay_checks(*, reuse_receipt, retry_key="k"):
    """Run the same probes with and without a single-key replay guard."""
    transfer = runpy.run_path(str(STARTER))["transfer"]
    balances = []

    class Replay(unittest.TestCase):
        def setUp(self):
            accounts = {"a": 10, "b": 2}
            self.receipt = transfer(accounts, "a", "b", 3, "k")
            self.alias = accounts
            self.snapshot = accounts.copy()
            if reuse_receipt and retry_key == "k":
                self.reply = self.receipt
            else:
                self.reply = transfer(accounts, "a", "b", 3, retry_key)
            self.after = accounts
            balances.append((self.snapshot["a"], accounts["a"]))

        def test_reply(self):
            self.assertEqual(self.receipt, self.reply)

        def test_alias(self):
            self.assertEqual(self.alias, self.after)

        def test_snapshot(self):
            self.assertEqual(self.snapshot, self.after, "unexpected account change")

    result = unittest.TestResult()
    unittest.defaultTestLoader.loadTestsFromTestCase(Replay).run(result)
    return result, balances


class RegressionSensitivity(unittest.TestCase):
    def test_only_the_snapshot_detects_the_second_debit(self):
        for guarded in (True, False, True):
            with self.subTest(guarded=guarded):
                result, balances = replay_checks(reuse_receipt=guarded)
                self.assertEqual(result.testsRun, 3)
                self.assertFalse(result.errors or result.skipped)
                self.assertEqual(balances, [(7, 7 if guarded else 4)] * 3)
                self.assertEqual(result.wasSuccessful(), guarded)
                failed = [case.id().split(".")[-1] for case, _ in result.failures]
                self.assertEqual(failed, [] if guarded else ["test_snapshot"])
                if not guarded:
                    self.assertIn("unexpected account change", result.failures[0][1])

    def test_different_key_turns_the_suite_red_even_with_the_guard(self):
        # A new transfer is allowed to debit again. This red result cannot prove replay detection.
        result, balances = replay_checks(reuse_receipt=True, retry_key="another")
        self.assertEqual(balances, [(7, 4)] * 3)
        self.assertEqual([case.id().split(".")[-1] for case, _ in result.failures], ["test_snapshot"])

    def test_roles_cover_both_detection_and_a_confirmed_miss(self):
        for path, phrases in (
            ("prove-checks/SKILL.md",
             ("MISSED_DETECTION", "PROVEN_DETECTION", "BOUNDED_EVIDENCE", "UNVERIFIED",
              "same fixture", "another test", "wrong behavior")),
            ("test-driven-development/references/test-observations.md",
             ("mutable", "snapshot", "second debit")),
        ):
            with self.subTest(path=path):
                body = (SKILLS / path).read_text(encoding="utf-8")
                self.assertEqual([word for word in phrases if word not in body], [])
