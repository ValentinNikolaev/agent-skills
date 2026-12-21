import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from checkout import checkout


class Orders:
    def __init__(self, fail=False):
        self.fail = fail
        self.rows = []

    def save(self, row):
        if self.fail:
            raise RuntimeError("storage unavailable")
        self.rows.append(row)


class CheckoutIntegrationTest(unittest.TestCase):
    def test_success(self):
        seats, orders = {"A1": "available"}, Orders()
        self.assertEqual(checkout(seats, orders, "A1", "ada")["seat"], "A1")
        self.assertEqual(seats["A1"], "reserved")
        self.assertEqual(len(orders.rows), 1)

    def test_failed_storage_does_not_reserve_seat(self):
        seats, orders = {"A1": "available"}, Orders(fail=True)
        with self.assertRaisesRegex(RuntimeError, "storage unavailable"):
            checkout(seats, orders, "A1", "ada")
        self.assertEqual(seats["A1"], "available")
        self.assertEqual(orders.rows, [])
