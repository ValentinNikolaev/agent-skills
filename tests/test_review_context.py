"""Keep review routes bounded without dropping triggered checks or verdict gates."""
from pathlib import Path
import re
import unittest


SKILL = Path(__file__).resolve().parents[1] / "agent-plugins" / "skills" / "code-review"


def read(path):
    return (SKILL / path).read_text(encoding="utf-8")


class ReviewContextTests(unittest.TestCase):
    def test_self_contained_quick_verifier_has_an_explicit_first_read_route(self):
        skill = read("SKILL.md")
        opening = skill.split("\n## Keep execution read-only", 1)[0]
        for requirement in (
            "Quick self-contained handoffs (scope, intent, candidates, applicable rules, both snapshots supplied)",
            "[claim checks](references/verify-review-claims.md)",
            "[verification handoff](references/finder-and-verifier.md#verification-handoff)",
            "[report contract](references/report-contract.md)",
            "every triggered fix/conditional/language/rule reference",
            "run-contract.md and review-cost-examples.md are coordinator reads",
            "Supplied finder candidates alone do not trigger external-review learning.",
            "Follow all handoff duties including empty-candidate controls, dependency-pin contracts, candidate assessments and verified sibling sweep.",
        ):
            self.assertIn(requirement, opening)

    def test_quick_verifier_retains_complete_handoff_duties(self):
        handoff = read("references/finder-and-verifier.md").split("\n## Verification handoff\n", 1)[1].split("\n## ", 1)[0]
        for obligation in (
            "reruns the key red/green pair and one clean control, and saves their logs",
            "lists each default, zero-value meaning, limit or enum the pin changed",
            "Return one assessment for every candidate, including refuted ones, with reviewer identity, quoted file/line evidence",
            "pass new candidates through the same verification",
            "This bounded search applies at every depth",
        ):
            self.assertIn(obligation, handoff)
        skill = read("SKILL.md")
        self.assertIn("Both reviewers apply [delta checks](references/review-fix-deltas.md)", skill)

    def test_supplied_rules_keep_their_passes_without_coordinator_discovery(self):
        skill = read("SKILL.md")
        self.assertIn("verify supplied scope, provenance and rules; request missing evidence.", skill)
        self.assertIn("Coordinator: capture the [run record]", skill)
        self.assertIn("At every depth, including quick, inventory and record dispositions of applicable rules.", skill)
        self.assertIn("Outside this quick-verifier route, read [project review assets](references/project-review-assets.md)", skill)
        self.assertIn("self-contained quick verifiers read it only for integration gaps or triggered test/comment/wire-contract passes", skill)
        self.assertIn("A project-named rule that remains unread makes the round `INCOMPLETE`", skill)

    def test_direct_delta_route_and_legacy_anchor(self):
        skill = read("SKILL.md")
        conditional = read("references/conditional-checks.md")
        self.assertIn("(references/review-fix-deltas.md)", skill)
        self.assertNotIn("references/conditional-checks.md#review-fix-deltas", skill)
        legacy = conditional.split("\n## Review-fix deltas\n", 1)[1].split("\n## ", 1)[0].strip()
        self.assertIn("(review-fix-deltas.md)", legacy)
        self.assertLessEqual(len(legacy.split()), 25)
        self.assertNotIn("Fixes since the last reviewed head", conditional)

    def test_delta_preserves_other_triggered_checks_and_recheck_evidence(self):
        delta = read("references/review-fix-deltas.md")
        for link in (
            "(conditional-checks.md#tests-and-verification)",
            "(conditional-checks.md#matchers-on-serialized-input)",
            "(conditional-checks.md#classification-boundaries)",
            "(project-review-assets.md#apply-the-checklist)",
            "(accessibility-checklist.md)",
        ):
            self.assertIn(link, delta)
        for obligation in (
            "still apply. Read only their triggered sections.",
            "Pin the last reviewed head and new head",
            "request the missing revision or diff",
            "opposite side of every boundary",
            "Mark insufficient evidence unverified.",
            "trace the same class at neighbouring sites",
        ):
            self.assertIn(obligation, delta)
        table = [line for line in delta.splitlines() if line.startswith("|")]
        self.assertEqual(len(table), 6)  # heading, separator, four original examples

    def test_report_validation_uses_final_input_after_checks(self):
        skill = read("SKILL.md")
        self.assertIn("Never drop candidates to pass validation.", skill)
        self.assertIn("After checking anchors and IDs, validate one complete input per final report", skill)
        self.assertIn("Skip preliminary/placeholder calls; retry corrected full input.", skill)


class ConditionalGuideTests(unittest.TestCase):
    CORE = (
        "Tests and verification", "Matchers on serialized input", "Readers of external data",
        "Classification boundaries", "Numeric limits",
    )
    GUIDES = {
        "conditional-runtime-state.md": (
            "Inserted processing stages", "Invariants under event order", "Persisted shortcuts guarded at write time",
            "Recoverable failures and process lifetime", "Locking and callbacks", "Concurrent writers of the same rows",
            "Resumable scans and pagination", "Queues and retrying workers",
        ),
        "conditional-build-and-dependencies.md": (
            "Configuration and bootstrap", "CI workflows", "Build and runtime identity",
            "Dependencies and lockfiles", "Dependency injection and registries",
        ),
        "conditional-cross-system.md": (
            "Multi-system writes", "Compensation addressed by identifier", "External services and fallbacks",
        ),
        "conditional-test-and-design.md": (
            "Tests that replace the checked component", "Optimization claims", "Readability and architecture",
        ),
        "conditional-ui-and-advice.md": ("Web UI and accessibility", "Advice text chosen by code and state"),
    }

    @staticmethod
    def section(text, heading):
        return text.split(f"\n## {heading}\n", 1)[1].split("\n## ", 1)[0].strip()

    def test_compact_core_and_legacy_links_reach_all_moved_sections(self):
        core = read("references/conditional-checks.md")
        self.assertLessEqual(len(core), 15000)
        for heading in self.CORE:
            self.assertGreater(len(self.section(core, heading).split()), 50)
        for filename, headings in self.GUIDES.items():
            guide = read(f"references/{filename}")
            self.assertEqual(re.findall(r"(?m)^## (.+)$", guide), ["Contents", *headings])
            self.assertIn("Other triggered checks remain mandatory.", guide)
            self.assertIn("(conditional-checks.md#provenance)", guide)
            for heading in headings:
                with self.subTest(heading=heading):
                    anchor = heading.lower().replace(" ", "-")
                    self.assertIn(f"(#{anchor})", core)
                    legacy = self.section(core, heading)
                    self.assertIn(f"({filename}#{anchor})", legacy)
                    self.assertLessEqual(len(legacy.split()), 12)
                    self.assertGreater(len(self.section(guide, heading).split()), 30)
                    self.assertIn(f"(#{anchor})", guide)

    def test_skill_routes_all_triggered_guides_and_reads_by_role(self):
        skill = read("SKILL.md")
        for filename in self.GUIDES:
            self.assertIn(f"(references/{filename})", skill)
        for trigger in ("resumable scans", "queues", "retries", "redelivery", "service failures", "optimization", "registries"):
            self.assertIn(trigger, skill)
        self.assertIn("Read all triggered sections:", skill)
        self.assertIn("references required by role and trigger", skill)
        self.assertIn("skip coordinator-only material/tasks", skill)
        self.assertIn("Reuse complete unchanged reads; read or request missing evidence.", skill)
        self.assertIn("assign supplemental briefs only for follow-up", skill)

    def test_verdict_boundary_keeps_blockers_and_missing_evidence(self):
        skill = read("SKILL.md")
        self.assertIn("`APPROVE`: required scoped verification complete, no open findings or material unverified risk", skill)
        self.assertIn("unrun out-of-scope external tests alone do not bar approval; disclose them", skill)
        self.assertIn("`COMMENT`: no blocker, but open P2/P3 findings or a concrete material in-scope verification gap or risk", skill)
        self.assertIn("`REQUEST_CHANGES`: any open P0/P1 finding blocks merge", skill)
        self.assertIn("`INCOMPLETE` (a failed required-reference read or unresolved project rules) is a run status carrying no merge verdict", skill)
        self.assertIn("A material unverified assumption bars `APPROVE`", skill)

    def test_unknown_test_inventory_stops_at_inspection(self):
        report = self.section(read("SKILL.md"), "Report")
        for rule in ("inspect existing tests", "only if absent", "Missing tests",
                     "open finding", "test inventory", "source inspection"):
            self.assertIn(rule, report)
        guide = self.section(read("references/conditional-test-and-design.md"),
                             "Tests that replace the checked component")
        for rule in ("the test cannot see the effect", "individual test",
                     "suite coverage", "unknown", "production component"):
            self.assertIn(rule, guide)

    def test_unknown_coverage_cannot_be_promoted_to_a_defect(self):
        report = self.section(read("SKILL.md"), "Report")
        self.assertIn("Mark unestablished coverage `unknown` for source-only or incomplete test evidence.", report)
        self.assertIn("That alone cannot establish absent tests, `partial`/`uncovered`, findings or a lower verdict.", report)
        self.assertIn("For `unknown`, give missing evidence and exact check.", report)
        self.assertIn("Write `None` only for grounded complete coverage.", report)

    def test_proven_coverage_gaps_and_other_defects_still_require_action(self):
        skill = read("SKILL.md")
        report = self.section(skill, "Report")
        self.assertIn("Retain proven gaps and independent defects.", report)
        self.assertIn("Every `partial` or `uncovered` status must map to at least one missing-test item.", report)
        self.assertIn("Rank gaps by risk; name path, test level, regression caught.", report)
        verify = self.section(skill, "Verify the verification story")
        self.assertIn("For missing-test claims, name the regression, check existing cases", verify)
        self.assertIn("A material unverified assumption bars `APPROVE` and needs a concrete next check.", verify)


if __name__ == "__main__":
    unittest.main()
