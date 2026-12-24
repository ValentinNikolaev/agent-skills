"""Offline witnesses for queue progress. These checks do not score model answers."""

import unittest
from pathlib import Path


SKILLS = Path(__file__).resolve().parents[1] / "agent-plugins" / "skills"


class QueueProgressTests(unittest.TestCase):
    def test_progress_checks_reach_the_relevant_workflow_step(self):
        cases = (
            ("plan-review", "Worst-case arithmetic",
             ("per class", "zero", "early stop", "healthy")),
            ("review-arch", "Capacity and lifecycle evidence",
             ("strict priority", "starvation", "plan-review")),
            ("test-driven-development", "Choose a discriminating observation",
             ("partial batch", "next pass", "attempted")),
        )
        for skill, heading, terms in cases:
            with self.subTest(skill=skill):
                text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
                section = text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]
                self.assertEqual([term for term in terms if term not in section], [])

    def test_priority_cap_removal_can_eliminate_service(self):
        # One old item remains due. Each pass brings four new urgent items.
        def first_attempt(order, urgent_cap):
            urgent = []
            for tick in range(1, 4):
                urgent.extend([(tick, "urgent")] * 4)
                batch = sorted([(0, "ordinary"), *urgent[:urgent_cap]], key=order)[:4]
                for item in batch:
                    if item[1] == "ordinary":
                        return tick
                    urgent.remove(item)
            return None

        def priority(item):
            return item[1] != "urgent", item[0]

        self.assertIsNone(first_attempt(priority, 4))
        self.assertEqual(first_attempt(priority, 3), 1)
        self.assertEqual(first_attempt(lambda item: item[0], 4), 1)

    def test_reservation_can_hide_skipped_items_across_passes(self):
        # Recurring jobs. Claim two, attempt one, stop. The renewed jobs go last.
        def attempts(renew_reserved):
            queue = list("ABCD")
            seen = []
            for _ in range(4):
                batch = queue[:2]
                seen.append(batch[0])
                renewed = batch if renew_reserved else batch[:1]
                queue = queue[len(renewed):] + renewed
            return seen

        self.assertEqual(attempts(True), list("ACAC"))
        self.assertEqual(attempts(False), list("ABCD"))
