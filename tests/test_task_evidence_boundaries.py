"""Offline checks for evidence boundaries in multi-step tasks."""
import json
from pathlib import Path
import unittest


SKILLS = Path(__file__).resolve().parents[1] / "agent-plugins" / "skills"


class EvidenceBoundaries(unittest.TestCase):
    def test_decisions_have_an_observable_basis(self):
        for skill, requirements in (
            ("cross-repo-development", ("plan before the first edit", "omitted values", "both revisions together")),
            ("monitor-ci", ("repository and revision", "provider exports", "last observed outcome",
                            "preserve the pending request", "cannot authorize")),
            ("review-spec", ("conditions true at that step", "fresh read", "alternatives the spec explicitly allows",
                             "schema identifier", "revision history")),
            ("code-review", ("project documentation", "path and exact words", "findings-only reply")),
        ):
            body = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8")
            for phrase in requirements:
                with self.subTest(skill=skill, phrase=phrase):
                    self.assertIn(phrase, body)

    def test_interpolated_json_can_be_invalid_or_change_the_value(self):
        guide = (SKILLS / "code-review/references/conditional-build-and-dependencies.md").read_text(encoding="utf-8")
        self.assertIn("Compare the decoded value with the original input", guide)
        for value in (r"a\nb", r"a\qb", "ordinary"):
            with self.subTest(value=value):
                self.assertEqual(json.loads(json.dumps(value)), value)
                interpolated = '"' + value + '"'
                if value == r"a\qb":
                    with self.assertRaises(json.JSONDecodeError):
                        json.loads(interpolated)
                else:
                    self.assertEqual(json.loads(interpolated), "a\nb" if value == r"a\nb" else value)
