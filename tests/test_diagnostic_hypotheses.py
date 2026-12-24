"""Replay the debugging skill's predictions offline without grading model answers."""

import unittest
from functools import lru_cache
from pathlib import Path


SKILL = Path(__file__).resolve().parents[1] / "agent-plugins/skills/debugging-and-error-recovery/SKILL.md"


def observe(*, warm, caught_up, evict=False):
    primary = {"item": 8}
    replica = {"item": 7}

    @lru_cache(maxsize=1)
    def read(key):
        return replica[key]

    if warm:
        read("item")
    if caught_up:
        replica.update(primary)

    hits = read.cache_info().hits
    normal = read("item")
    route = "hit" if read.cache_info().hits > hits else "miss"
    if evict:
        read.cache_clear()
        return read("item")
    bypass = read.__wrapped__("item")
    return route, normal, bypass, primary["item"]


class DiagnosticHypotheses(unittest.TestCase):
    def test_published_predictions_match_instrumented_reads(self):
        rows = [line.strip("|").split("|") for line in SKILL.read_text(encoding="utf-8").splitlines()
                if line.startswith("| ") and line.split("|")[1].strip() in {"hit", "miss"}]
        expected = {
            observe(warm=True, caught_up=True): "cache",
            observe(warm=False, caught_up=False): "replica",
            observe(warm=True, caught_up=False): "both stale",
        }
        self.assertEqual(len(rows), len(expected))
        for row in rows:
            route, normal, bypass, primary, result = map(str.strip, row)
            self.assertEqual(expected.pop((route, int(normal), int(bypass), int(primary))), result)
        self.assertFalse(expected)

    def test_switching_to_primary_while_bypassing_cache_hides_every_cause(self):
        for warm, caught_up in ((True, True), (False, False), (True, False)):
            with self.subTest(warm=warm, caught_up=caught_up):
                _, normal, _, primary = observe(warm=warm, caught_up=caught_up)
                self.assertEqual((normal, primary), (7, 8))

    def test_bypass_alone_cannot_tell_which_path_served_the_stale_value(self):
        hit = observe(warm=True, caught_up=False)
        miss = observe(warm=False, caught_up=False)
        self.assertEqual(hit[1:], miss[1:])
        self.assertNotEqual(hit[0], miss[0])
        self.assertEqual(observe(warm=False, caught_up=True), ("miss", 8, 8, 8))

    def test_eviction_alone_only_fixes_the_cache_only_case(self):
        self.assertEqual(observe(warm=True, caught_up=True, evict=True), 8)
        self.assertEqual(observe(warm=True, caught_up=False, evict=True), 7)
        self.assertEqual(observe(warm=False, caught_up=False, evict=True), 7)

    def test_diagnosis_keeps_ambiguity_and_explanation_only_scope(self):
        guidance = SKILL.read_text(encoding="utf-8").lower()
        for term in ("read-only", "strongest alternative", "predict", "same replica",
                     "inconclusive", "next discriminating check"):
            with self.subTest(term=term):
                self.assertIn(term, guidance)
