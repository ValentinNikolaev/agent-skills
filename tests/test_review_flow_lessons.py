"""Check that the lessons from the sa/pkg library move stay written into the skills.

These are text-contract checks: they verify that each rule, its link target and
its guard clauses exist, not that a model follows them. The docstrings name the
cases the rules come from.
"""

from __future__ import annotations

import re
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / "agent-plugins" / "skills"
REFERENCES = SKILLS / "code-review" / "references"


def read(*parts: str) -> str:
    return SKILLS.joinpath(*parts).read_text(encoding="utf-8")


def section(text: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not match:
        raise AssertionError(f"missing heading: {heading}")
    return match.group(1)


def slug(heading: str) -> str:
    return re.sub(r"[^a-z0-9 -]", "", heading.lower()).replace(" ", "-")


def links_to_heading(source: str, target: Path, heading: str) -> bool:
    """True when `source` links to `target#slug` and `target` has that heading."""
    headings = {slug(h) for h in re.findall(r"^#+ (.+)$", target.read_text(encoding="utf-8"), re.M)}
    anchor = slug(heading)
    return anchor in headings and f"{target.name}#{anchor})" in source


class ArchitectureFindingTests(unittest.TestCase):
    def test_branch_outcomes_and_conflicts_need_their_own_witnesses(self):
        skill = read("review-arch", "SKILL.md")
        walk = section(skill, "Walk operator scenarios for screen changes")
        for rule in ("Sent", "Outcome", "unknown", "both retry rows",
                     "per branch", "response", "commit", "confirmation"):
            self.assertIn(rule, walk)
        decisions = section(skill, "Evaluate decisions")
        for rule in ("write before the read", "write after the read",
                     "conflict handling", "observations"):
            self.assertIn(rule, decisions)

    def test_screen_trace_uses_the_shared_walkthrough_and_single_field_retry(self):
        skill = read("review-arch", "SKILL.md")
        trace = section(skill, "Trace the decision")
        walk = section(skill, "Walk operator scenarios for screen changes")
        ref = "plan-review/references/operator-walkthrough.md"
        self.assertIn(f"](../{ref})", walk)
        shared = read(*ref.split("/"))
        self.assertNotRegex(trace + walk, r"(?m)^ *[|].*[|]")
        self.assertIn("one row per transition", trace)
        self.assertIn("only the shared walkthrough table", walk)
        for rule, heading in (("Step → Plan/design/spec section → Verdict", "Table"),
                              ("correct only the bad field", "Shared save and retry")):
            self.assertIn(rule, section(shared, heading))
            self.assertIn(rule, walk)
        self.assertIn("same post-recovery draft", walk)
        self.assertIn("leave every sibling as it stands", walk)
        self.assertIn("each branch", walk)
        self.assertIn("unknown", walk)

    def test_decision_review_uses_one_trace_before_evaluating_findings(self):
        skill = read("review-arch", "SKILL.md")
        route = section(skill, "Build a bounded model")
        self.assertIn("one decision", route)
        self.assertIn("system review", route)
        headings = ["Build a bounded model", "Trace the decision",
                    "Walk operator scenarios for screen changes", "Evaluate decisions", "Report"]
        offsets = [skill.index(f"## {heading}\n") for heading in headings]
        self.assertEqual(offsets, sorted(offsets))
        trace = section(skill, "Trace the decision")
        for rule in ("one row per transition", "first broken guarantee",
                     "request sent", "response received", "state committed", "feedback shown",
                     "unknown", "independent evidence"):
            self.assertIn(rule, trace)
        report = section(skill, "Report")
        self.assertIn("Use the walkthrough as the trace", report)
        self.assertIn("same cause and correction", report)
        self.assertIn("End the focused answer here", report)

    def test_focused_decision_filters_extras_without_hiding_proven_risks(self):
        skill = read("review-arch", "SKILL.md")
        model = section(skill, "Build a bounded model")
        self.assertIn("decision and success criterion", model)
        report = section(skill, "Report")
        for rule in ("change the answer or the correction", "new actor or failure",
                     "Omit unrelated hypotheses", "demonstrated critical risks",
                     "Keep required walkthrough rows", "last evidenced state"):
            self.assertIn(rule, report)

    def test_findings_require_a_replay_before_reporting(self):
        skill = read("review-arch", "SKILL.md")
        report = section(skill, "Report")
        for rule in ("before assigning IDs", "including observations",
                     "before → event → after", "drop the claim",
                     "open question", "walkthrough rows"):
            self.assertIn(rule, report)
        decisions = section(skill, "Evaluate decisions")
        self.assertIn("show the field", decisions)
        self.assertIn("which stored value would be lost", decisions)
        walkthrough = section(skill, "Walk operator scenarios for screen changes")
        self.assertIn("separate branches", walkthrough)
        self.assertIn("apply the edit before deriving the retry payload", walkthrough)

    def test_lost_update_requires_a_conflicting_write(self):
        skill = read("review-arch", "SKILL.md")
        decisions = section(skill, "Evaluate decisions")
        for rule in ("last read", "value sent", "value just before the write",
                     "same value preserves", "stale value", "version check",
                     "unknown outcome"):
            self.assertIn(rule, decisions)

    def test_scenario_assumptions_do_not_establish_a_defect(self):
        skill = read("review-arch", "SKILL.md")
        decisions = section(skill, "Evaluate decisions")
        for rule in ("name the guarantee", "step that breaks it",
                     "keep the supported finding", "open question"):
            self.assertIn(rule, decisions)
        walkthrough = section(skill, "Walk operator scenarios for screen changes")
        for rule in ("persisted values", "draft", "visible feedback",
                     "atomic rejection", "retry payload", "retry succeeds"):
            self.assertIn(rule, walkthrough)


class SupervisionContractTests(unittest.TestCase):
    """Cases: external reviewers found fail-closed, redaction and index defects after reviewers finished."""

    def setUp(self):
        self.text = section(read("code-review", "references", "finder-and-verifier.md"), "Supervise repeat rounds")

    def test_the_controller_supervises_without_a_new_agent(self):
        self.assertIn("adds no agent and no delegation", self.text)

    def test_inputs_are_risk_and_budget(self):
        for term in ("`high`", "`ordinary`", "minutes, rounds, depth", "caller's budget"):
            self.assertIn(term, self.text)

    def test_deep_is_recommended_not_imposed(self):
        self.assertIn("used only when the caller selected or approved it", self.text)

    def test_a_round_with_no_new_blocker_or_warning_stops_after_the_fix_delta(self):
        self.assertIn("no earlier P0-P2 is still open and the latest fix delta has been reviewed once", self.text)
        self.assertIn("independent verifier on every retained P0-P2", self.text)

    def test_nits_and_repeats_are_not_forwarded_to_the_author(self):
        self.assertIn("Keep P3 items and repeats in the findings file", self.text)
        self.assertIn("an unfixed finding is open, not a repeat", self.text)

    def test_classes_with_a_high_cost_of_a_miss_are_never_cut(self):
        for term in ("fail-closed", "silent data loss", "security and privacy", "independent verifier"):
            self.assertIn(term, self.text)
        self.assertIn("never these checks", self.text)

    def test_unchecked_work_is_reported_in_a_fixed_format_and_blocks_approval(self):
        self.assertIn(
            "budget(risk=<high|ordinary>, rounds=<used>/<allowed>, stopped=<reason|none>, not_checked=<paths or checks>)",
            self.text,
        )
        self.assertIn("no `APPROVE`", self.text)

    def test_skill_links_to_an_existing_heading(self):
        target = REFERENCES / "finder-and-verifier.md"
        self.assertTrue(links_to_heading(read("code-review", "SKILL.md"), target, "Supervise repeat rounds"))


class QuoteFidelityContractTests(unittest.TestCase):
    """The review report must quote supplied evidence, including diff syntax."""

    def test_findings_and_coverage_keep_exact_supplied_anchors(self):
        claim_check = read("code-review", "references", "verify-review-claims.md")
        report = read("code-review", "references", "report-contract.md")
        for term in ("finding or coverage claim", "short verbatim single-line anchor",
                     "supplied text", "diff prefixes and whitespace", "exact substring",
                     "trace separately", "reconstructed code"):
            self.assertIn(term, claim_check)
        for term in ("findings and coverage", "exact substring", "supplied source, diff",
                     "diff prefixes and whitespace", "Give the trace separately", "reconstructed code"):
            self.assertIn(term, report)

    def test_claim_quotes_distinguish_observations_from_the_review_rules(self):
        # Bind the evidence obligation and its exception in the actual guidance.
        # Independent reversal controls showed that isolated keywords pass wrong-source rules.
        obligations = {
            "verify-review-claims.md": (
                "For each finding or coverage claim, choose a short verbatim single-line anchor "
                "in supplied text for the observed fact from the correct artifact and revision."
            ),
            "report-contract.md": (
                "For findings and coverage, anchor each observed fact with a short exact substring "
                "of supplied source, diff or named before-image, matching artifact and revision."
            ),
        }
        criteria = "Review instructions supply only criteria unless themselves under review."
        for filename, obligation in obligations.items():
            with self.subTest(reference=filename):
                paragraphs = read("code-review", "references", filename).split("\n\n")
                guidance = next(paragraph for paragraph in paragraphs if paragraph.startswith(
                    "**Witness and quote fidelity:**" if filename == "verify-review-claims.md"
                    else "For findings and coverage,"
                ))
                self.assertIn(f"{obligation} {criteria}", guidance)


class FullRunContractTests(unittest.TestCase):
    """Case: a wire test pinned that a loopback-style address downloads; only touched packages were run."""

    def test_reviewer_and_author_rules_name_the_full_run_and_the_grep(self):
        checks = read("code-review", "references", "conditional-checks.md")
        self.assertIn("full CI test command, not only the touched packages", checks)
        self.assertIn("repeats the full run once before the verdict", checks)
        self.assertIn("static-only and caller restrictions win", checks)
        self.assertIn("never as a pass", checks)
        for skill in ("fix-pr", "test-driven-development"):
            with self.subTest(skill=skill):
                self.assertIn("`git grep` the tests for literals", read(skill, "SKILL.md"))
        self.assertIn("full CI test command", read("fix-pr", "SKILL.md"))
        self.assertIn("run the full suite", read("test-driven-development", "SKILL.md"))

    def test_the_high_cost_gate_exempts_the_ci_equivalent_run(self):
        skill = read("code-review", "SKILL.md")
        self.assertTrue(links_to_heading(skill, REFERENCES / "conditional-checks.md", "Tests and verification"))
        self.assertIn("(except the [CI-equivalent run]", skill)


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
        target = REFERENCES / "conditional-checks.md"
        self.assertTrue(links_to_heading(read("code-review", "SKILL.md"), target, "Readers of external data"))

    def test_the_tdd_skill_carries_the_per_field_cases(self):
        self.assertIn("other-case-key", read("test-driven-development", "SKILL.md"))


class UserDeletionReviewMissTests(unittest.TestCase):
    """Cases: a restore keyed by user ID, status hints picked by error code, a test with its own error handler."""

    CHECKS = {
        "Compensation addressed by identifier": (
            "still the same and current", "newer request for the same identifier", "retry after a crash or timeout",
            "two overlapping compensations", "[multi-system write checks](#multi-system-writes)",
            "two requests on one identifier", "is the control",
        ),
        "Advice text chosen by code and state": (
            "(code, state) pairs, not the codes alone", "terminal state", "contradict the label",
            "only a log", "against the service code that performs it", "(code × state → text) table",
        ),
        "Tests that replace the checked component": (
            "error handler, logger or middleware", "redaction of personal data", "production component",
            "the test cannot see the effect", "query string",
        ),
    }

    LOCATIONS = {
        "Compensation addressed by identifier": "conditional-cross-system.md",
        "Advice text chosen by code and state": "conditional-ui-and-advice.md",
        "Tests that replace the checked component": "conditional-test-and-design.md",
    }

    def test_each_section_names_its_trigger_checks_and_evidence(self):
        for heading, terms in self.CHECKS.items():
            checks = read("code-review", "references", self.LOCATIONS[heading])
            text = section(checks, heading)
            for term in terms:
                with self.subTest(heading=heading, term=term):
                    self.assertIn(term, text)

    def test_contents_and_skill_link_every_section(self):
        skill = read("code-review", "SKILL.md")
        legacy = (REFERENCES / "conditional-checks.md").read_text(encoding="utf-8")
        for heading in self.CHECKS:
            with self.subTest(heading=heading):
                target = REFERENCES / self.LOCATIONS[heading]
                checks = target.read_text(encoding="utf-8")
                self.assertTrue(links_to_heading(skill, target, heading))
                self.assertIn(f"(#{slug(heading)})", checks)
                self.assertIn(f"(#{slug(heading)})", legacy)
                self.assertIn(f"({target.name}#{slug(heading)})", section(legacy, heading))


class WaitingAndHungJobTests(unittest.TestCase):
    """Cases: a job ran far past its norm with no reaction; slots idled during CI and Copilot waits."""

    def test_monitor_ci_defines_a_hung_job_and_the_recovery(self):
        text = read("monitor-ci", "SKILL.md")
        for term in ("about five times the median duration", "over 15 minutes when that median is about 3 minutes",
                     "`started_at`", "last ~10 successful runs", "reports `completed`",
                     "gh api repos/<owner>/<repo>/actions/jobs/<job-id>", "gh run rerun <run-id> --failed",
                     "go mod download", "`timeout-minutes`", "With retries authorized"):
            self.assertIn(term, text)
        recovery = " ".join(text.split("### Recovery\n", 1)[1].split("When a coordinating workflow", 1)[0].split())
        self.assertIn("Before any cancellation or re-run, read [the recovery journal](references/recovery-journal.md)", recovery)
        self.assertIn("Without the caller's authority, only observe.", recovery)

    def test_coordination_has_one_owner_and_standalone_fallbacks(self):
        policy = read("planning-and-task-breakdown", "references", "coordinated-scheduling.md")
        self.assertIn("earliest-started task first", policy)
        self.assertIn("standalone wait", policy)
        self.assertIn("read [the scheduling policy](references/coordinated-scheduling.md) before switching",
                      section(read("planning-and-task-breakdown", "SKILL.md"), "Coordinated scheduling"))
        for skill in ("monitor-ci", "fix-pr"):
            self.assertIn("`planning-and-task-breakdown`", read(skill, "SKILL.md"))
            self.assertIn("without that policy or coordinator capability", read(skill, "SKILL.md").lower())
        self.assertIn("without that policy or coordinator capability", read("code-review", "references", "finder-and-verifier.md"))


class PullRequestCheckoutTests(unittest.TestCase):
    """A retargeted PR can advertise the new base on a run that tested the old one."""

    def test_merge_checkout_proves_the_base_and_head(self):
        skill = read("monitor-ci", "SKILL.md")
        guidance = section(skill, "Pin the target")
        for rule in (
            "PR association can show the current base after retargeting",
            "actual checkout SHA",
            "expected base and head, in that order",
            "rerun reuses the original event SHA and ref",
            "verification as `INCOMPLETE`",
            "credit it with testing the head",
        ):
            self.assertIn(rule, guidance)
        command = re.search(r"`(git show [^`]+ <checkout-sha>)`", guidance)
        self.assertIsNotNone(command)

        with tempfile.TemporaryDirectory() as repo:
            def git(*args: str, stdin: str | None = None) -> str:
                return subprocess.run(
                    ["git", "-C", repo, "-c", "user.name=CI fixture",
                     "-c", "user.email=ci@example.test", *args],
                    check=True, text=True, input=stdin, capture_output=True,
                ).stdout.strip()

            git("init", "--quiet")
            tree = git("mktree", stdin="")
            old_base = git("commit-tree", tree, "-m", "Original base")
            new_base = git("commit-tree", tree, "-p", old_base, "-m", "Updated base")
            head = git("commit-tree", tree, "-p", old_base, "-m", "Same PR head")
            old_checkout = git("commit-tree", tree, "-p", old_base, "-p", head, "-m", "Old run")
            new_checkout = git("commit-tree", tree, "-p", new_base, "-p", head, "-m", "Fresh run")
            checkout_args = shlex.split(command.group(1))[1:-1]
            for checkout, expected, validates_new_base in (
                (old_checkout, [old_base, head], False),
                (new_checkout, [new_base, head], True),
                (head, [old_base], False),
            ):
                with self.subTest(checkout=checkout):
                    parents = git(*checkout_args, checkout).split()
                    self.assertEqual(parents, expected)
                    self.assertEqual(parents == [new_base, head], validates_new_base)


class RepinDefaultsTests(unittest.TestCase):
    """Case: a repin changed a backfill default from "all history" to 180 days and an admin "all history" caller kept
    passing nil; the reviewer saw the changed doc comment and filed it as open, not as a finding."""

    def setUp(self):
        self.dependencies = section(read("code-review", "references", "conditional-build-and-dependencies.md"), "Dependencies and lockfiles")

    def test_a_pin_change_compares_defaults_against_each_caller_contract(self):
        for phrase in ("When a pin changes", "changed default", "zero, nil or omitted argument", "its own contract",
                       "P2 when behavior or data scope shrinks silently", "not an open question for the author",
                       "A test that fakes the dependency cannot show it"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.dependencies)

    def test_the_example_names_the_changed_default_and_the_control(self):
        self.assertIn("180 days when no window, from or period is given", self.dependencies)
        self.assertIn("sending the period that means all history is the control", self.dependencies)

    def test_a_clean_result_makes_the_verifier_list_the_changed_defaults(self):
        text = read("code-review", "references", "finder-and-verifier.md")
        self.assertRegex(text, r"changes a dependency pin, it also lists each default, zero-value meaning, limit or enum")


class HelperLauncherTests(unittest.TestCase):
    """Case: a reviewer skipped prepare_review_report.py because `python3` on Windows was a hanging Store stub."""

    def test_the_skill_names_the_launcher_and_forbids_python3_on_windows(self):
        text = read("code-review", "references", "report-contract.md")
        self.assertIn("launch it as `python -I`, or `py -3 -I` when `python` is missing", text)
        self.assertIn("`python3` name can be a Microsoft Store stub that hangs", text)

    def test_no_code_review_instruction_invokes_python3(self):
        invoked = re.compile(r"\bpython3(?:\s+-\S+)*\s+[\"']?[^\s\"']*scripts/")
        for path in (SKILLS / "code-review").rglob("*.md"):
            with self.subTest(path=path.name):
                self.assertIsNone(invoked.search(path.read_text(encoding="utf-8")))


class ReviewInputTests(unittest.TestCase):
    """PR 174 (support-legacy): two review rounds could not read the PR body, and a plan
    review caught a project "ask before adding tests" rule only as a late finding."""

    def test_an_unreadable_pr_description_is_a_recorded_limit(self):
        skill = read("code-review", "SKILL.md")
        reference = REFERENCES / "project-review-assets.md"
        self.assertTrue(links_to_heading(skill, reference, "PR description source"))
        text = section(reference.read_text(encoding="utf-8"), "PR description source")
        self.assertIn("caller-supplied file", text)
        self.assertIn("`PR description unavailable` in `limits:`", text)
        self.assertIn("do not reconstruct it from the diff", text)

    def test_plan_review_lists_the_ask_before_rules_and_the_decisions(self):
        text = read("plan-review", "SKILL.md")
        self.assertIn("requires asking the user or getting approval before an action the plan includes", text)
        self.assertIn("a missing decision is a finding, not a limit", text)


if __name__ == "__main__":
    unittest.main()
