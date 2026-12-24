"""Offline contract checks and paired examples, not model evaluations."""

import unittest
from pathlib import Path


SKILLS = Path(__file__).resolve().parents[1] / "agent-plugins" / "skills"
REFS = SKILLS / "code-review" / "references"


class ReviewProposals(unittest.TestCase):
    def test_decisions_and_limits_are_in_the_triggered_sections(self):
        cases = (
            (REFS / "conditional-checks.md", "Classification boundaries",
             ("success", "every producer", "unavailable", "cosmetic")),
            (REFS / "finder-and-verifier.md", "Finder ledger",
             ("each call site", "earlier results", "required failure")),
            (REFS / "finder-and-verifier.md", "Finder ledger",
             ("getter", "snapshot", "overrides", "non-blocking")),
            (REFS / "conditional-ui-and-advice.md", "Web UI and accessibility",
             ("sticky", "paint order", "keyboard", "scroll-padding")),
            (SKILLS / "review-spec" / "SKILL.md", "Compare the user's request with the proposed solution",
             ("after review", "pending decision", "explicit question", "revise", "before implementation")),
        )
        for path, heading, terms in cases:
            with self.subTest(path=path, terms=terms):
                text = path.read_text(encoding="utf-8")
                section = text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0].lower()
                self.assertEqual([term for term in terms if term not in section], [])

    def test_success_for_a_shared_code_depends_on_the_producer(self):
        events = [("sent", "done"), ("skipped", "done"), ("cancelled", "closed")]
        by_code = [code in {"done", "closed"} for _, code in events]
        by_outcome = [event == ("sent", "done") for event in events]
        self.assertEqual(by_code, [True, True, True])
        self.assertEqual(by_outcome, [True, False, False])

    def test_optional_call_failure_can_erase_a_successful_page(self):
        def fetch(status):
            if status != 200:
                raise ConnectionError(status)
            return ["row"]

        def collect(required, optional, preserve):
            rows = fetch(required)
            try:
                rows.extend(fetch(optional))
            except ConnectionError:
                if not preserve:
                    raise
            return rows

        with self.assertRaises(ConnectionError):
            collect(200, 502, False)
        self.assertEqual(collect(200, 502, True), ["row"])
        with self.assertRaises(ConnectionError):
            collect(502, 200, True)

    def test_equivalent_output_can_hide_an_extra_format_call(self):
        from datetime import datetime

        calls = []

        def render(stamp, pattern):
            calls.append(pattern)
            return stamp.strftime(pattern)

        stamp = datetime(2026, 1, 1, 12, 30, 45, 42)
        separate = render(stamp, "%S") + "." + render(stamp, "%f")
        self.assertEqual(calls, ["%S", "%f"])
        calls.clear()
        together = render(stamp, "%S.%f")
        self.assertEqual(calls, ["%S.%f"])
        self.assertEqual(separate, "45.000042")
        self.assertEqual(together, separate)
        changed = stamp.replace(microsecond=43)
        self.assertNotEqual(render(stamp, "%S") + "." + render(changed, "%f"), together)
