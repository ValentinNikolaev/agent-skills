"""Exercise the offline checklist against committed synthetic deliveries."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

CLI = Path(__file__).resolve().parents[1] / "docs/experiments/recheck.py"


class Recheck(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.org")
        self.skill_path = "agent-plugins/skills/alpha/SKILL.md"
        self.original = "---\nname: alpha\ndescription: Handle requests for the specified fixture skill only.\n---\nBase\n"
        self.write(self.skill_path, self.original)
        self.fixture = "tests/fixtures/activation_cases.json"
        self.rows = [dict(id=kind, skill="alpha", category=kind, prompt="private-fixture-content",
                          expected_skills=[] if kind == "negative" else ["alpha"])
                     for kind in ("direct", "negative")]
        self.write(self.fixture, json.dumps(self.rows))
        self.base = self.commit("release")
        self.git("tag", "v1.0.0", self.base)

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false",
             "-c", "core.hooksPath=disabled", *args], cwd=self.root).decode().strip()

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data, encoding="utf-8")

    def commit(self, message):
        self.git("add", ".")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def run_cli(self, old, new, **overrides):
        pins = dict(release_tag="v1.0.0", release_sha=self.base,
                    old_base=self.base, old_head=old, new_base=self.base, new_head=new)
        pins.update(overrides)
        args = [item for key, value in pins.items() for item in ("--" + key.replace("_", "-"), value)]
        return subprocess.run([sys.executable, "-I", "-B", str(CLI), *args], cwd=self.root,
                              capture_output=True, text=True, encoding="utf-8", check=False)

    def report(self, old, new, **pins):
        result = self.run_cli(old, new, **pins)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("private-fixture-content", result.stdout)
        return json.loads(result.stdout)

    def status(self, report, name, expected):
        self.assertEqual(report["checks"][name]["status"], expected)

    def test_exact_and_empty_commit(self):
        unchanged = self.report(self.base, self.base)
        self.status(unchanged, "independent_review", "retain")
        self.status(unchanged, "paired_observations", "no_required_observations")
        new = self.commit("empty")
        report = self.report(self.base, new)
        self.assertFalse(report["changes"]["tree_changed"])
        self.status(report, "ci_revision", "recheck")
        self.status(report, "pr_approval", "recheck")
        self.assertNotEqual(report["old"]["review_digest"], report["new"]["review_digest"])

    def test_tests_only_with_pending_delivery(self):
        self.write(self.skill_path, self.original + "Candidate")
        old = self.commit("delivery")
        self.write("tests/test_fixture.py", "raise RuntimeError('private-fixture-content')")
        new = self.commit("test")
        report = self.report(old, new)
        self.assertEqual(report["changes"]["delivery_paths"], [])
        self.assertEqual(report["changes"]["non_delivery_paths"], ["tests/test_fixture.py"])
        self.assertEqual(report["old"]["plan_digest"], report["new"]["plan_digest"])
        self.status(report, "full_tests", "recheck")
        self.status(report, "independent_review", "recheck")
        self.status(report, "paired_observations", "retain")
        self.assertEqual(report["new"]["observations"], 8)

    def test_delivery_change_fixture_and_revert(self):
        self.write(self.skill_path, self.original + "Candidate")
        first = self.commit("delivery")
        report = self.report(self.base, first)
        self.assertEqual(report["changes"]["affected"], ["alpha"])
        self.status(report, "paired_observations", "recheck")
        self.status(report, "owner_confirmation", "recheck")
        self.rows[0]["prompt"] += " edited"
        self.write(self.fixture, json.dumps(self.rows))
        second = self.commit("fixture")
        report = self.report(first, second)
        self.assertEqual(report["changes"]["delivery_paths"], [self.fixture])
        self.assertEqual(report["new"]["observations"], 12)
        self.status(report, "independent_assessment", "recheck")
        self.git("restore", "--source", self.base, "--", self.skill_path, self.fixture)
        reverted = self.commit("revert")
        report = self.report(second, reverted)
        self.assertEqual(report["changes"]["affected"], ["alpha"])
        self.assertEqual(report["new"]["observations"], 0)
        self.status(report, "paired_observations", "no_required_observations")

    def test_base_drift_and_evidence_metadata(self):
        self.write(self.skill_path, self.original + "Candidate")
        head = self.commit("delivery")
        self.write("docs/notes.md", "another base")
        new_base = self.commit("base change")
        report = self.report(head, head, new_base=new_base)
        self.assertTrue(report["changes"]["base_changed"])
        self.status(report, "independent_review", "recheck")
        self.status(report, "ci_revision", "recheck")
        self.status(report, "paired_observations", "retain")
        self.write("skill-regression.json", "private-fixture-content")
        newer = self.commit("metadata")
        report = self.report(new_base, newer)
        self.assertTrue(report["changes"]["evidence_metadata_changed"])
        self.status(report, "paired_observations", "retain")
        self.status(report, "owner_confirmation", "recheck")
        self.status(report, "independent_assessment", "recheck")

    def test_base_delivery_drift_requires_actual_merge_plan(self):
        head = self.commit("test-only head")
        self.git("checkout", "-q", "--detach", self.base)
        self.write("docs/notes.md", "notes")
        docs_base = self.commit("docs-only base drift")
        report = self.report(head, head, new_base=docs_base)
        self.assertEqual(report["changes"]["missing_base_delivery_paths"], [])
        self.status(report, "paired_observations", "no_required_observations")
        self.write(self.skill_path, self.original + "New base delivery")
        delivery_base = self.commit("delivery base drift")
        report = self.report(head, head, new_base=delivery_base)
        self.assertEqual(report["new"]["observations"], 0)
        self.assertEqual(report["changes"]["missing_base_delivery_paths"], [self.skill_path])
        for name in ("paired_observations", "independent_assessment", "owner_confirmation"):
            self.status(report, name, "recheck")
        self.git("checkout", "-q", "--detach", head)
        repeated_head = self.commit("second head edit")
        report = self.report(head, repeated_head, old_base=delivery_base, new_base=delivery_base)
        self.assertEqual(report["changes"]["base_paths"], [])
        self.assertEqual(report["changes"]["missing_base_delivery_paths"], [self.skill_path])
        self.assertEqual(report["new"]["observations"], 0)
        for name in ("paired_observations", "independent_assessment", "owner_confirmation"):
            self.status(report, name, "recheck")
        report = self.report(head, delivery_base, new_base=delivery_base)
        self.assertEqual(report["changes"]["missing_base_delivery_paths"], [])
        self.assertEqual(report["new"]["observations"], 8)
        self.git("checkout", "-q", "--detach", head)
        self.rows[0]["prompt"] += " edited"
        self.write(self.fixture, json.dumps(self.rows))
        affected_head = self.commit("head fixture change")
        report = self.report(affected_head, affected_head, new_base=delivery_base)
        self.assertEqual(report["old"]["plan_digest"], report["new"]["plan_digest"])
        self.assertGreater(report["new"]["observations"], 0)
        for name in ("paired_observations", "independent_assessment", "owner_confirmation"):
            self.status(report, name, "recheck")

        self.git("checkout", "-q", "--detach", delivery_base)
        self.write(self.skill_path, self.original)
        reverted = self.commit("intentional revert of incorporated base delivery")
        report = self.report(delivery_base, reverted, old_base=delivery_base, new_base=delivery_base)
        self.assertEqual(report["changes"]["missing_base_delivery_paths"], [])
        self.assertEqual(report["new"]["observations"], 0)
        self.status(report, "paired_observations", "no_required_observations")

    def test_base_evidence_drift(self):
        self.write(self.skill_path, self.original + "Candidate")
        head = self.commit("delivery")
        self.git("checkout", "-q", "--detach", self.base)
        self.write("skill-regression.json", "private-fixture-content")
        base_with_evidence = self.commit("base evidence")
        report = self.report(head, head, new_base=base_with_evidence)
        self.assertTrue(report["changes"]["missing_base_evidence"])
        self.status(report, "paired_observations", "retain")
        self.status(report, "independent_assessment", "recheck")
        self.status(report, "owner_confirmation", "recheck")
        self.git("checkout", "-q", "--detach", head)
        repeated_head = self.commit("second head edit")
        report = self.report(head, repeated_head, old_base=base_with_evidence, new_base=base_with_evidence)
        self.assertEqual(report["changes"]["base_paths"], [])
        self.assertTrue(report["changes"]["missing_base_evidence"])
        self.status(report, "paired_observations", "retain")
        self.status(report, "independent_assessment", "recheck")
        self.status(report, "owner_confirmation", "recheck")

    def test_policy_changes_on_head_and_base(self):
        self.write(self.skill_path, self.original + "Candidate")
        head = self.commit("delivery")
        self.write("scripts/skill_regression.py", "raise RuntimeError('private-fixture-content')")
        head_with_policy = self.commit("head policy")
        self.git("checkout", "-q", "--detach", self.base)
        self.write("scripts/skill-regression.md", "different policy guidance")
        base_with_policy = self.commit("base policy")
        self.git("checkout", "-q", "--detach", head)
        repeated_head = self.commit("second head edit")
        fixed_base = self.report(head, repeated_head, old_base=base_with_policy, new_base=base_with_policy)
        self.assertEqual(fixed_base["changes"]["base_paths"], [])
        self.assertEqual(fixed_base["changes"]["missing_base_policy_paths"], ["scripts/skill-regression.md"])
        for report in (self.report(head, head_with_policy), self.report(head, head, new_base=base_with_policy), fixed_base):
            self.assertTrue(report["changes"]["policy_files_changed"])
            self.assertEqual(report["old"]["plan_digest"], report["new"]["plan_digest"])
            self.assertGreater(report["new"]["observations"], 0)
            for name in ("paired_observations", "independent_assessment", "owner_confirmation"):
                self.status(report, name, "recheck")

    def test_incomplete_or_unrelated_history_refuses_checklist(self):
        head = self.commit("candidate")
        unrelated = self.git("commit-tree", self.git("rev-parse", head + "^{tree}"), "-m", "unrelated history")
        result = self.run_cli(self.base, head, new_base=unrelated)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.write(".git/shallow", head + "\n")
        result = self.run_cli(self.base, head)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")

    def test_exact_tag_lookup(self):
        self.report(self.base, self.base)
        self.git("tag", "-d", "v1.0.0")
        self.git("branch", "refs/tags/v1.0.0", self.base)
        result = self.run_cli(self.base, self.base)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.git("tag", "-a", "v1.0.0", "-m", "Release", self.base)
        self.report(self.base, self.base)

    def test_invalid_missing_and_mismatched_pin(self):
        newer = self.commit("empty")
        for overrides in (dict(old_head="HEAD"), dict(new_head="a" * 40),
                          dict(release_sha=newer), dict(release_tag="not-a-tag"), dict(release_tag="v9.9.9")):
            with self.subTest(overrides=overrides):
                result = self.run_cli(self.base, self.base, **overrides)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
