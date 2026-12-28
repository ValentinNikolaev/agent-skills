"""State-transition controls for the shipped scheduling decision table."""

from pathlib import Path
import json
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PLAN = (ROOT / "agent-plugins/skills/planning-and-task-breakdown/references/coordinated-scheduling.md").read_text(encoding="utf-8")


def decisions():
    rows = {}
    for line in PLAN.splitlines():
        if line.startswith("| ") and line.count("|") == 4:
            state, rule, decision = (part.strip() for part in line.strip("| ").split("|"))
            rows[state] = (rule, decision)
    return rows


class Coordinator:
    """Small offline actor that follows the published decision table."""

    def __init__(self, tasks, current, available=True):
        self.tasks = tasks
        self.current = current
        self.available = available
        self.workers_created = 0

    def snapshot(self):
        return json.dumps(dict(tasks=self.tasks, current=self.current, available=self.available))

    @classmethod
    def restore(cls, snapshot):
        state = json.loads(snapshot)
        return cls(**state)

    def choose(self):
        rows = decisions()
        current = self.tasks[self.current]
        if current["status"] == "running":
            return self.current if rows["Running"][0] == "STAY" else None
        if not self.available or any(t["status"] == "waiting" and not t["continuation"]
                                     for t in self.tasks.values()):
            rule = rows["Waiting; continuation unavailable or coordinator capability missing"][0]
            return self.current if rule == "STAY" else None
        ready = [(t["start_order"], key) for key, t in self.tasks.items()
                 if t["status"] == "ready" and t["authorised"]]
        if not ready:
            return None
        state = ("Waiting on CI, reviewer, or another external event; continuation saved"
                 if current["status"] == "waiting" else
                 "Multiple tasks ready after either completion order or an interruption")
        rule = rows[state][0]
        if rule == "OLDEST_READY":
            return min(ready)[1]
        if rule == "STAY":
            return self.current
        return None


def task(order, status):
    return dict(start_order=order, status=status, authorised=True,
                continuation=dict(authority="user", completion_condition="CI success",
                                  target="repo/run/head/attempt", last_action="observed pending",
                                  resume_evidence="required jobs"))


class SchedulingTests(unittest.TestCase):
    def test_wait_releases_capacity_without_new_agent(self):
        actor = Coordinator(dict(earlier=task(0, "waiting"), later=task(1, "ready")), "earlier")
        self.assertEqual(actor.choose(), "later")
        self.assertEqual(actor.workers_created, 0)
        self.assertIn("creates no agent", decisions()["Waiting on CI, reviewer, or another external event; continuation saved"][1])

    def test_reversed_completion_order_and_earlier_priority(self):
        actor = Coordinator(dict(earlier=task(0, "waiting"), later=task(1, "ready")), "earlier")
        self.assertEqual(actor.choose(), "later")
        actor.tasks["later"]["status"] = "done"  # Newer task finishes first.
        actor.tasks["earlier"]["status"] = "ready"
        self.assertEqual(actor.choose(), "earlier")
        actor.tasks["later"]["status"] = "ready"  # Both are ready after a delayed event.
        self.assertEqual(actor.choose(), "earlier")
        actor.tasks["earlier"]["status"] = "done"
        self.assertEqual(actor.choose(), "later")

    def test_priority_mutant_is_detected(self):
        actor = Coordinator(dict(earlier=task(0, "ready"), later=task(1, "ready")), "later")
        self.assertEqual(actor.choose(), "earlier")
        changed = PLAN.replace("| Multiple tasks ready after either completion order or an interruption | OLDEST_READY |",
                               "| Multiple tasks ready after either completion order or an interruption | LATEST_READY |")
        with patch.dict(globals(), PLAN=changed):
            self.assertNotEqual(actor.choose(), "earlier")

    def test_interruption_preserves_all_resume_fields(self):
        actor = Coordinator(dict(earlier=task(0, "waiting"), later=task(1, "ready")), "earlier")
        resumed = Coordinator.restore(actor.snapshot())
        self.assertEqual(resumed.choose(), "later")
        resumed.tasks["earlier"]["continuation"] = None
        self.assertEqual(resumed.choose(), "earlier")
        self.assertIn("authority and completion condition", PLAN)

    def test_missing_coordinator_and_standalone_monitoring(self):
        actor = Coordinator(dict(earlier=task(0, "waiting"), later=task(1, "ready")), "earlier", False)
        self.assertEqual(actor.choose(), "earlier")
        actor.tasks["earlier"]["status"] = "ready"
        self.assertEqual(actor.choose(), "earlier")
        monitor = (ROOT / "agent-plugins/skills/monitor-ci/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Without that policy or coordinator capability, continue observing", monitor)
