"""Reproduce the last-copy race with explicit request ordering and real commits."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path


SKILLS = Path(__file__).resolve().parents[1] / "agent-plugins" / "skills"


def copies(db):
    return db.execute("SELECT id FROM copies ORDER BY id").fetchall()


def remove(db, key, observed, *, recheck):
    if len(observed) <= 1:
        return "refused"
    with db:
        db.execute("BEGIN IMMEDIATE")
        if recheck and len(copies(db)) <= 1:
            return "refused"
        changed = db.execute("DELETE FROM copies WHERE id = ?", (key,)).rowcount
        return "deleted" if changed else "absent"


class ConcurrentInvariants(unittest.TestCase):
    def test_design_and_test_guidance_cover_the_same_race(self):
        for path, terms in (
            ("write-spec/SKILL.md", ("shared invariant", "overlapping", "committed state")),
            ("review-spec/SKILL.md", ("different rows", "both replies", "final state")),
            ("review-arch/SKILL.md", ("different rows", "isolation", "commit order", "last copy")),
            ("test-driven-development/references/test-observations.md",
             ("two connections", "both reads", "both replies", "fresh connection")),
        ):
            with self.subTest(path=path):
                body = (SKILLS / path).read_text(encoding="utf-8").lower()
                self.assertEqual([term for term in terms if term not in body], [])

    def exercise(self, first, *, recheck, overlap=True):
        second = 3 - first
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "copies.db"
            with closing(sqlite3.connect(path)) as a, closing(sqlite3.connect(path)) as b:
                a.executescript("CREATE TABLE copies(id INTEGER PRIMARY KEY); INSERT INTO copies VALUES (1),(2);")
                seen_a = copies(a)
                seen_b = copies(b) if overlap else None
                left = remove(a, first, seen_a, recheck=recheck)
                if seen_b is None:
                    seen_b = copies(b)
                right = remove(b, second, seen_b, recheck=recheck)
            with closing(sqlite3.connect(path)) as observer:
                return left, right, copies(observer)

    def test_serial_writes_can_still_act_on_stale_decisions(self):
        for first in (1, 2):
            with self.subTest(first=first):
                self.assertEqual(self.exercise(first, recheck=False), ("deleted", "deleted", []))

    def test_recheck_under_write_lock_preserves_the_other_copy(self):
        for first in (1, 2):
            with self.subTest(first=first):
                self.assertEqual(self.exercise(first, recheck=True), ("deleted", "refused", [(3 - first,)]))

    def test_serial_requests_hide_the_bug(self):
        self.assertEqual(self.exercise(1, recheck=False, overlap=False), ("deleted", "refused", [(2,)]))
