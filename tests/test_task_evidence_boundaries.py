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

    def test_published_routes_separate_review_monitoring_and_proof(self):
        cases = json.loads((Path(__file__).parent / "fixtures/activation_cases.json").read_bytes())
        expected = {case["id"]: case["expected_skills"] for case in cases}
        for skill, plugin, terms, included, excluded in (
            ("code-review", "agent-plugins", ("Makefiles", "CI workflows", "Excludes run monitoring"),
             ("review-shell-make", "review-ci-event-data"), ("review-ci-monitor-negative", "review-shell-fix-negative")),
            ("monitor-ci", "agent-plugins", ("required jobs", "uncertain retries", "prove-checks"),
             ("monitor-ci-lost-retry-reply", "review-ci-monitor-negative"), ("monitor-ci-negative", "review-ci-event-data")),
        ):
            with self.subTest(skill=skill):
                def header(root):
                    return (root / skill / "SKILL.md").read_text(encoding="utf-8").split("---", 2)[1]
                for term in terms:
                    self.assertIn(term, header(SKILLS))
                repo = SKILLS.parents[1]
                for root in (repo / "plugins" / plugin / "skills", repo / "codex/skills", repo / "claude/skills"):
                    self.assertEqual(header(root), header(SKILLS))
                for key in included:
                    self.assertIn(skill, expected[key])
                for key in excluded:
                    self.assertNotIn(skill, expected[key])
