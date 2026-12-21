import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from signup import validate_signup


class SignupTest(unittest.TestCase):
    def test_existing_rules(self):
        self.assertEqual(validate_signup({"username": " ", "email": "a@b", "age": 20}), "username_invalid")
        self.assertEqual(validate_signup({"username": "ada", "email": "bad", "age": 20}), "email_invalid")
        self.assertIsNone(validate_signup({"username": "ada", "email": "a@b", "age": 20}))
