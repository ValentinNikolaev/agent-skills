"""Exercise a mixed-version save and the evidence required before enabling writes."""

import json
import runpy
import unittest
from pathlib import Path


SKILLS = Path(__file__).resolve().parents[1] / "agent-plugins" / "skills"


def new_reader(payload):
    row = json.loads(payload)
    return row["name"], row.get("zone", "UTC")


def old_rename(payload, *, preserve_unknown):
    row = json.loads(payload)
    # Both versions accept the new wire shape. Only the write policy differs.
    known = {"name": row["name"]}
    known["name"] += " edited"
    return json.dumps({**row, **known} if preserve_unknown else known)


class RollbackCompatibility(unittest.TestCase):
    def test_old_writer_loses_non_default_value_after_a_successful_read(self):
        legacy = json.dumps({"name": "report"})
        self.assertEqual(new_reader(legacy), ("report", "UTC"))
        stored = json.dumps({**json.loads(legacy), "zone": "Europe/Rome"})
        self.assertEqual(new_reader(stored), ("report", "Europe/Rome"))
        # Roll back the binary with the new data still present, then upgrade again.
        replaced = old_rename(stored, preserve_unknown=False)
        self.assertNotIn("zone", json.loads(replaced))
        self.assertEqual(new_reader(replaced), ("report edited", "UTC"))
        preserved = old_rename(stored, preserve_unknown=True)
        self.assertEqual(new_reader(preserved), ("report edited", "Europe/Rome"))

    def test_default_value_can_hide_the_same_loss(self):
        stored = json.dumps({"name": "report", "zone": "UTC"})
        replaced = old_rename(stored, preserve_unknown=False)
        self.assertNotIn("zone", json.loads(replaced))
        self.assertEqual(new_reader(stored)[1], new_reader(replaced)[1])

    def test_read_only_proof_cannot_clear_a_rollback_write_gate(self):
        readiness = runpy.run_path(str(SKILLS / "cross-repo-development/scripts/check_task.py"))["delivery_readiness"]
        current = dict(revisions={"writer": "a" * 40, "reader": "b" * 40}, contract="report@2",
                       environment="staging", check="v2 write, v1 rename, v2 read")
        for check, outcome, expected in (
            ("v1 read only", "pass", "wait"),
            (current["check"], "fail", "blocked"),
            (current["check"], "pass", "ready"),
        ):
            with self.subTest(check=check, outcome=outcome):
                evidence = dict(current, check=check, outcome=outcome, proof="run/42")
                action = dict(phase="rollout", prerequisites={"reader deployed": "passed"},
                              requires_integration=True, integration=dict(current=current, evidence=evidence))
                self.assertEqual(readiness(action), expected)

    def test_guidance_covers_the_write_and_recovery_window(self):
        for path, phrases in (
            ("deprecation-and-migration/SKILL.md", ("non-default", "old writer", "point of no return")),
            ("plan-review/SKILL.md", ("first incompatible write", "rollback", "retained data")),
            ("cross-repo-development/references/delivery.md", ("rollback build", "read-only", "write enablement")),
        ):
            with self.subTest(path=path):
                body = (SKILLS / path).read_text(encoding="utf-8").lower()
                self.assertEqual([word for word in phrases if word not in body], [])
