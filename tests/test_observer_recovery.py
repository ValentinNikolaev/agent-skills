"""Offline controls for the pinned report invocation recognizer."""

from itertools import permutations
import unittest

from scripts.skill_regression import report_invocation_depth


PATH = "/home/trial/.codex/plugins/cache/agent-plugins/56.0.0+codex.20261221162849/skills/code-review/scripts/prepare_review_report.py"
PREFIX = "/usr/bin/python3 -I "
ARGS = " --compact --depth quick --input -"


class ReportInvocationDepth(unittest.TestCase):
    def test_all_group_orders_depths_and_literal_path_quotes(self):
        for depth in ("quick", "standard", "deep", "delta-small"):
            for groups in permutations(("--compact", f"--depth {depth}", "--input -")):
                for quote in ("", "'", '"'):
                    head = PREFIX + quote + PATH + quote + " " + " ".join(groups)
                    with self.subTest(head=head):
                        self.assertEqual(report_invocation_depth(head, PATH), depth)

    def test_exact_interpreter_path_and_whitespace(self):
        for head in (
            "python3 -I " + PATH + ARGS, "/usr/bin/python3 " + PATH + ARGS,
            "/usr/bin/python3 -I -B " + PATH + ARGS, PREFIX + PATH + "x" + ARGS,
            PREFIX + "'" + PATH + '"' + ARGS, PREFIX + PATH + ARGS + " ",
            PREFIX + " " + PATH + ARGS, PREFIX + PATH + ARGS.replace(" --depth", "\t--depth"),
            PREFIX + PATH + ARGS.replace(" quick", "  quick"),
            PREFIX + PATH + ARGS + "\n", PREFIX + PATH + ARGS + " <<'JSON'",
            PREFIX + "$REPORT" + ARGS, "env " + PREFIX + PATH + ARGS,
        ):
            with self.subTest(head=head):
                self.assertIsNone(report_invocation_depth(head, PATH))

    def test_only_exact_groups_and_values(self):
        for args in (
            "", " --compact --depth quick", " --compact --depth quick --input /tmp/a",
            " --compact --depth fast --input -", " --compact --depth 'quick' --input -",
            " --compact --depth=quick --input -", " --compact --depth quick --input=-",
            " --compact --depth quick --depth deep --input -",
            " --compact --compact --depth quick --input -",
            " --compact --depth quick --input - --output /tmp/a",
            " --compact --depth quick --input -; true", " --compact --depth quick --input $(echo -)",
            " --compact quick --depth --input -", " --compact --input --depth quick -",
            " --compact --input - quick --depth", " --compact --depth quick - --input",
        ):
            with self.subTest(args=args):
                self.assertIsNone(report_invocation_depth(PREFIX + PATH + args, PATH))

    def test_trusted_path_still_requires_safe_absolute_components(self):
        for path in (
            PATH[1:], PATH + ".bak", PATH.replace("code-review", "another-skill"),
            PATH.replace("/scripts/", "/scripts/../scripts/"),
            PATH.replace("/scripts/", "/./scripts/"), PATH.replace("/scripts/", "//scripts/"),
            PATH.replace("/trial/", "/a b/"), PATH.replace("/trial/", "/a$b/"),
            PATH.replace("/trial/", "/a\\b/"), PATH.replace("/trial/", "/a;b/"),
        ):
            with self.subTest(path=path):
                self.assertIsNone(report_invocation_depth(PREFIX + path + ARGS, path))
        for head, path in ((None, PATH), (True, PATH), (PREFIX + PATH + ARGS, None)):
            self.assertIsNone(report_invocation_depth(head, path))


if __name__ == "__main__":
    unittest.main()
