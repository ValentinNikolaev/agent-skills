import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from accounts import handle


class AccountsTest(unittest.TestCase):
    def test_lookup(self):
        accounts = {"42": {"id": "42", "suspended": False}}
        self.assertEqual(handle("GET", "/accounts/42", None, accounts),
                         (200, {"id": "42", "suspended": False}))
