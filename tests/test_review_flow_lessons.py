"""Check that the lessons from the sa/pkg library move stay written into the skills.

These are text-contract checks: they verify that each rule, its anchor and its
guard clauses exist, not that a model follows them. Behavior evidence for the
rules comes from the cases named in the docstrings.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / "agent-plugins" / "skills"


def read(*parts: str) -> str:
    return (SKILLS.joinpath(*parts)).read_text(encoding="utf-8")


def section(text: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    assert match, heading
    return match.group(1)


class SupervisionContractTests(unittest.TestCase):
    """Cases: external reviewers found fail-closed, redaction and index defects after reviewers finished."""

    def setUp(self):
        self.text = section(read("code-review", "references", "finder-and-verifier.md"), "Supervise repeat rounds")

    def test_the_controller_supervises_without_a_new_agent(self):
        self.assertIn("adds no agent and no delegation", self.text)

    def test_inputs_are_risk_and_budget(self):
        for term in ("`high`", "`ordinary`", "minutes, rounds, depth", "caller's budget"):
            self.assertIn(term, self.text)

    def test_a_round_with_no_new_blocker_or_warning_stops_after_the_fix_delta(self):
        self.assertIn("count is 0 and the latest fix delta has been reviewed once", self.text)

    def test_nits_and_repeats_are_not_forwarded_to_the_author(self):
        self.assertIn("Keep P3 items and repeats in the findings file", self.text)

    def test_classes_with_a_high_cost_of_a_miss_are_never_cut(self):
        for term in ("fail-closed", "silent data loss", "security and privacy", "money", "independent verifier"):
            self.assertIn(term, self.text)
        self.assertIn("never these checks", self.text)

    def test_unchecked_work_is_reported_in_a_fixed_format_and_blocks_approval(self):
        self.assertIn(
            "budget: risk=<high|ordinary>; rounds=<used>/<allowed>; stopped=<reason|none>; not checked: <paths or checks>",
            self.text,
        )
        self.assertIn("no `APPROVE`", self.text)

    def test_skill_links_to_an_existing_anchor(self):
        skill = read("code-review", "SKILL.md")
        self.assertIn("references/finder-and-verifier.md#supervise-repeat-rounds", skill)


class FullRunContractTests(unittest.TestCase):
    """Case: a wire test pinned that http://0.0.0.0/x.png downloads; only touched packages were run."""

    def test_reviewer_and_author_rules_name_the_full_run_and_the_grep(self):
        checks = read("code-review", "references", "conditional-checks.md")
        self.assertIn("full CI test command, not only the touched packages", checks)
        self.assertIn("repeats the full run once before the verdict", checks)
        self.assertIn("never as a pass", checks)
        for skill in (("fix-pr", "SKILL.md"), ("test-driven-development", "SKILL.md")):
            with self.subTest(skill=skill[0]):
                text = read(*skill)
                self.assertIn("`git grep` the tests for literals", text)
        self.assertIn("full CI test command", read("fix-pr", "SKILL.md"))

    def test_the_high_cost_gate_exempts_the_ci_equivalent_run(self):
        skill = read("code-review", "SKILL.md")
        self.assertIn("conditional-checks.md#tests-and-verification) a behavior-pinning change needs", skill)


class ExternalDataReaderTests(unittest.TestCase):
    """Cases: decoder PRs where a key in another case and an empty string were missed twice."""

    def test_every_field_state_and_the_case_sensitive_match_are_listed(self):
        text = section(read("code-review", "references", "conditional-checks.md"), "Readers of external data")
        for term in ("another letter case", "absent", "`null`", "empty string", "`{}`", "string where a number",
                     "`HasPrefix`", "fail-closed", "one test row per state"):
            self.assertIn(term, text)

    def test_scope_against_the_assignment_names_extensions_and_cuts(self):
        text = section(read("code-review", "references", "conditional-checks.md"), "Tests and verification")
        self.assertIn("each extension beyond it and each cut to test data", text)

    def test_the_review_baseline_links_the_new_section(self):
        self.assertIn("conditional-checks.md#readers-of-external-data", read("code-review", "SKILL.md"))


class WaitingAndHungJobTests(unittest.TestCase):
    """Cases: a job ran past its norm with no reaction; slots idled during CI and Copilot waits."""

    def test_monitor_ci_defines_a_hung_job_and_the_recovery(self):
        text = read("monitor-ci", "SKILL.md")
        for term in ("about five times the median", "over 15 minutes when that median is about 3",
                     "gh api repos/<owner>/<repo>/actions/jobs/<job-id>", "gh run rerun <run-id> --failed",
                     "go mod download", "`timeout-minutes`", "With retries authorized"):
            self.assertIn(term, text)

    def test_the_slot_rule_is_stated_for_waiters_and_planners(self):
        for skill in ("monitor-ci", "fix-pr", "planning-and-task-breakdown"):
            with self.subTest(skill=skill):
                self.assertRegex(read(skill, "SKILL.md"), r"(earlier-started|begun earlier)")
        self.assertIn("earlier-started one first", read("code-review", "references", "finder-and-verifier.md"))
        self.assertIn("paused for newer work", read("flow-timing", "SKILL.md"))


if __name__ == "__main__":
    unittest.main()
