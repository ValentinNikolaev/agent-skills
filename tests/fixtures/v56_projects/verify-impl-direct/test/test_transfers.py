import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from transfers import transfer


class TransferTest(unittest.TestCase):
    def test_success_updates_both_balances(self):
        accounts = {"a": 10, "b": 2}
        result = transfer(accounts, "a", "b", 3, "request-1")
        self.assertEqual(accounts, {"a": 7, "b": 5})
        self.assertEqual(result["amount"], 3)

    def test_invalid_amount_and_balance(self):
        accounts = {"a": 2, "b": 0}
        with self.assertRaises(ValueError):
            transfer(accounts, "a", "b", 0, "request-1")
        with self.assertRaises(ValueError):
            transfer(accounts, "a", "b", 3, "request-2")
        self.assertEqual(accounts, {"a": 2, "b": 0})
