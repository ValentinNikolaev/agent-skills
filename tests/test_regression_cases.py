from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "agent-plugins" / "skills" / "review-retrospective" / "scripts" / "regression_cases.py"

COMPLETE = """# {id}: comment contradicts the code
Visibility: {visibility}
Source: example repository, change 12, base abc1234, head def5678
Found by: a later human review
Missed by: code-review rounds 1-3
Acceptance: the changed skill reports the finding on the original diff and stays silent on the control
- Rule: a comment must describe the behavior the code has
- Location: api/service.proto:65
- Expected finding: the comment lists three reasons but the mapper returns a fourth
- Violating fragment: `// Reasons: A, B, C`
- Control: the same comment after the fix lists D
- Cause: the rule exists but compared only the comment length
- Skill prompt: diff every enumerated list in a comment against its producer
{extra}"""


class RegressionCasesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name) / "cases"
        self.folder.mkdir()

    def run_script(self, *args, env=None):
        full = {k: v for k, v in os.environ.items() if k != "REGRESSION_CASES_DENYLIST"}
        full.update(env or {})
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True,
                              encoding="utf-8", env=full)

    def write_case(self, case_id="CASE-1", visibility="private", extra=""):
        path = self.folder / f"{case_id}.md"
        path.write_text(COMPLETE.format(id=case_id, visibility=visibility, extra=extra), encoding="utf-8")
        return path

    def test_new_creates_a_scaffold_that_fails_validation_until_filled(self):
        created = self.run_script("new", str(self.folder), "CASE-7", "--title", "a missed bug")
        self.assertEqual(created.returncode, 0, created.stderr)
        again = self.run_script("new", str(self.folder), "CASE-7", "--title", "other")
        self.assertEqual(again.returncode, 1)
        self.assertIn("a missed bug", (self.folder / "CASE-7.md").read_text(encoding="utf-8"))
        result = self.run_script("validate", str(self.folder / "CASE-7.md"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("still a placeholder", result.stdout)

    def test_a_complete_case_validates_and_lists(self):
        self.write_case()
        self.assertEqual(self.run_script("validate", str(self.folder)).returncode, 0)
        listing = self.run_script("list", str(self.folder)).stdout.strip()
        self.assertEqual(listing, "CASE-1 | private | code-review rounds 1-3 | a comment must describe the behavior the code has")

    def test_validation_names_each_problem(self):
        path = self.folder / "WRONG.md"
        path.write_text("# CASE-2: title\nVisibility: secret\n", encoding="utf-8")
        out = self.run_script("validate", str(path)).stdout
        self.assertIn("file name must be CASE-2.md", out)
        self.assertIn("missing Source", out)
        self.assertIn("Visibility must be private or public", out)
        self.assertEqual(self.run_script("validate", str(self.folder / "absent")).returncode, 1)

    def test_a_public_case_is_scanned_for_personal_and_local_details(self):
        for extra, label in (("Contact: dev@example.com\n", "email address"),
                             ("Path: C:\\Work\\repo\\file.py\n", "local path"),
                             ("Token: ghp_abcdefghijklmnop12345678\n", "secret-like token")):
            with self.subTest(label=label):
                path = self.write_case("PUB-1", "public", extra)
                out = self.run_script("validate", str(path)).stdout
                self.assertIn(label, out)
        self.write_case("PUB-2", "private", "Contact: dev@example.com\n")
        self.assertEqual(self.run_script("validate", str(self.folder / "PUB-2.md")).returncode, 0)

    def test_the_denylist_applies_to_public_cases(self):
        deny = self.folder.parent / "deny.txt"
        deny.write_text("Acme Corp\n\n", encoding="utf-8")
        path = self.write_case("PUB-3", "public", "Note: found at Acme Corp\n")
        result = self.run_script("validate", str(path), env={"REGRESSION_CASES_DENYLIST": str(deny)})
        self.assertEqual(result.returncode, 1)
        self.assertIn("denied term", result.stdout)

    def test_export_copies_only_a_valid_public_case(self):
        private = self.write_case("PRIV-1", "private")
        out = self.folder.parent / "export" / "PRIV-1.md"
        refused = self.run_script("export", str(private), "--out", str(out))
        self.assertEqual(refused.returncode, 1)
        self.assertIn("only a public case", refused.stdout)
        self.assertFalse(out.exists())
        public = self.write_case("PUB-4", "public")
        out = self.folder.parent / "export" / "PUB-4.md"
        self.assertEqual(self.run_script("export", str(public), "--out", str(out)).returncode, 0)
        self.assertEqual(out.read_bytes(), public.read_bytes())

    def test_a_case_id_cannot_escape_the_folder(self):
        result = self.run_script("new", str(self.folder), "../evil", "--title", "x")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(list(self.folder.parent.glob("evil*")), [])


    def test_more_paths_and_token_shapes_are_caught_in_public_cases(self):
        samples = ("/var/lib/app", "/root/.ssh/id", "~/work/proj", "/users/bob", "ghs_abcdefghijklmnop12345678",
                   "github_pat_" + "a" * 30, "AKIA" + "A" * 16)
        for index, sample in enumerate(samples):
            with self.subTest(sample=sample):
                path = self.write_case(f"LEAK-{index}", "public", f"Note: {sample}\n")
                self.assertEqual(self.run_script("validate", str(path)).returncode, 1, sample)

    def test_a_placeholder_in_an_optional_field_blocks_validation(self):
        path = self.write_case("TODO-1", "public")
        path.write_text(path.read_text(encoding="utf-8").replace("Found by: a later human review", "Found by: TODO who"),
                        encoding="utf-8")
        out = self.run_script("validate", str(path))
        self.assertEqual(out.returncode, 1)
        self.assertIn("Found by is still a placeholder", out.stdout)

    def test_export_never_overwrites_and_keeps_the_case_file_name(self):
        public = self.write_case("PUB-5", "public")
        taken = self.folder.parent / "taken" / "PUB-5.md"
        taken.parent.mkdir()
        taken.write_text("keep", encoding="utf-8")
        refused = self.run_script("export", str(public), "--out", str(taken))
        self.assertEqual(refused.returncode, 1)
        self.assertEqual(taken.read_text(encoding="utf-8"), "keep")
        renamed = self.run_script("export", str(public), "--out", str(self.folder.parent / "x" / "other.md"))
        self.assertEqual(renamed.returncode, 1)
        self.assertIn("must be named PUB-5.md", renamed.stdout)

    def test_missing_targets_and_empty_folders_give_messages_not_tracebacks(self):
        empty = self.folder.parent / "empty"
        empty.mkdir()
        out = self.run_script("validate", str(empty))
        self.assertEqual((out.returncode, out.stdout.strip()), (1, "no cases found"))
        missing = self.run_script("list", str(self.folder.parent / "nowhere"))
        self.assertNotIn("Traceback", missing.stderr)
        bad = self.run_script("validate", str(self.write_case()),
                              env={"REGRESSION_CASES_DENYLIST": str(self.folder / "absent.txt")})
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn("Traceback", bad.stderr)

    def test_non_ascii_text_prints_under_a_legacy_console_encoding(self):
        path = self.write_case("UNI-1", "private")
        path.write_text(path.read_text(encoding="utf-8").replace("Rule: a comment", "Rule: → a comment"),
                        encoding="utf-8")
        result = self.run_script("list", str(self.folder), env={"PYTHONIOENCODING": "cp1251"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("UNI-1", result.stdout)


if __name__ == "__main__":
    unittest.main()
