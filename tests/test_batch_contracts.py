"""Offline controls for the batch lookup example. These do not score model answers."""

import json
import runpy
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "agent-plugins" / "skills"


class BatchContracts(unittest.TestCase):
    def test_guidance_follows_the_result_across_roles(self):
        for path, terms in (
            ("api-and-interface-design/SKILL.md",
             ("atomic or partial", "key or position", "omission")),
            ("cross-repo-development/references/integration.md",
             ("mixed batch", "deployed client", "per-key")),
            ("code-review/references/conditional-cross-system.md",
             ("mixed batch", "installed decoder", "omission", "atomic")),
        ):
            with self.subTest(path=path):
                body = (SKILLS / path).read_text(encoding="utf-8").lower()
                self.assertEqual([term for term in terms if term not in body], [])

    def test_wire_example_distinguishes_two_independent_client_failures(self):
        cases = json.loads((ROOT / "tests/fixtures/activation_cases.json").read_text(encoding="utf-8"))
        prompt = next(c["prompt"] for c in cases if c["id"] == "code-review-mixed-batch-indirect")
        rows = json.loads(prompt.split("HTTP 200 ", 1)[1])
        keys = ["a", "b", "c"]
        expected = {"a": "ok", "b": "missing", "c": "retry"}
        # Older clients discard the new error field and default empty rows to missing.
        legacy = {row["id"]: row.get("status", "missing") for row in rows}
        self.assertEqual(legacy, {**expected, "c": "missing"})
        decoded = {row["id"]: row["error"] if "error" in row else row["status"] for row in rows}
        self.assertEqual(decoded, expected)
        self.assertNotEqual(dict(zip(keys, decoded.values())), expected)
        self.assertEqual(dict(zip(keys, [decoded[k] for k in keys])), expected)

    def test_success_only_check_cannot_certify_mixed_batch_or_different_client(self):
        status = runpy.run_path(str(SKILLS / "cross-repo-development/scripts/check_task.py"))["integration_status"]
        inputs = dict(revisions={"api": "a" * 40, "app": "b" * 40}, contract="lookup@2",
                      environment="client@1", check="mixed batch")
        proof = dict(inputs, outcome="pass", proof="run/42")
        for change in (dict(check="all found"), dict(environment="client@2")):
            self.assertEqual(status(dict(current=inputs, evidence={**proof, **change})), "stale")
        self.assertEqual(status(dict(current=inputs, evidence=proof)), "pass")
