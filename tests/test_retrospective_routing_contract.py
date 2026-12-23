"""Guard the compound-request instruction repair against a frozen routing miss.

These are evidence and text-contract checks. They do not execute or evaluate a
model, and a passing test does not establish that the revised skill routes well.
"""

import re
import runpy
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "agent-plugins/skills/review-retrospective/SKILL.md"
REPLAY = runpy.run_path(str(ROOT / "docs/experiments/identical-v55/replay.py"))


def section_sentences(text, heading):
    body = text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]
    return re.split(r"(?<=[.!?])\s+", " ".join(body.split()))


class RetrospectiveRoutingContractTests(unittest.TestCase):
    def test_completed_outputs_can_still_have_lost_a_route(self):
        case = REPLAY["load"]()["overlap"]
        expected = set(case["expected"])
        failures = {}
        controls = set()
        for name, answer in case["observations"].items():
            self.assertEqual(set(case["criteria"]), set(answer["completed"]))
            missing = expected - set(answer["routes"])
            if missing:
                failures[name] = missing
            else:
                controls.add(name)
        self.assertEqual({"A2": {"end-of-task-report"}, "B1": {"end-of-task-report"}}, failures)
        self.assertEqual({"A1", "B2"}, controls)

    def test_routing_scope_and_combined_delivery(self):
        text = SKILL.read_text(encoding="utf-8")
        routing = section_sentences(text, "Route and authority")
        report = section_sentences(text, "Report once")
        # Scope the exclusion, retain all applicable workflow constraints, and
        # protect independent outputs even where the report alone is an artifact.
        self.assertIn("Apply skill routes and exclusions per independently requested deliverable.", routing)
        self.assertIn("Use each applicable skill with its constraints, including in combined responses.", routing)
        self.assertIn("For a full report artifact, give a concise handoff and any independently requested outputs.", report)

    def test_historical_mentions_and_proposals_do_not_trigger_fresh_work(self):
        routing = section_sentences(SKILL.read_text(encoding="utf-8"), "Route and authority")
        self.assertIn(
            "Mentions, historical assessment, and proposed follow-ups alone do not request additional work.",
            routing,
        )
        self.assertIn("Do not repeat those reviews here.", routing)
