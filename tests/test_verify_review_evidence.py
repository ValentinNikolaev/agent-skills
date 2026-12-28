from __future__ import annotations

import ast
import copy
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "agent-plugins" / "skills" / "code-review" / "scripts" / "verify_review_evidence.py"
COLLECTOR = SCRIPT.with_name("collect_control_discovery.py")
GENERATOR = REPO_ROOT / "scripts/generate_skill_wrappers.py"
OVERLAY_MANIFEST = "agent-plugins/skills/code-review/references/shared-resource-overlays.json"
SHARED_RESOLVER = "agent-plugins/shared/model-routing/select_review_model.py"
CODE_REVIEW_ROOTS = ("claude/skills/code-review", "codex/skills/code-review",
                     "plugins/agent-plugins/skills/code-review")

STEPS = ["Validate packages", "Run tests"]
WORKFLOW = """name: Validate
jobs:
  validate:
    steps:
      - name: Check out repository
        uses: actions/checkout@v4
      - name: Validate packages
        run: echo validate
      - name: Run tests
        run: echo test
"""
RED_OK = """HEAD={base} test_only_patch_sha256={patch} git_status= M tests/test_mod.py > python -m unittest -v
test_new_case (test_mod.T.test_new_case) ... FAIL
test_control_case (test_mod.T.test_control_case) ... ok

======================================================================
FAIL: test_new_case (test_mod.T.test_new_case)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "tests/test_mod.py", line 9, in test_new_case
AssertionError: 'count=2' != 'count=1'

----------------------------------------------------------------------
Ran 2 tests in 0.01s

FAILED (failures=1)
exit=1
"""
RED_EXTRANEOUS = RED_OK.replace("FAIL: test_new_case", "ERROR: test_new_case").replace(
    "... FAIL", "... ERROR").replace("AssertionError: 'count=2' != 'count=1'", "NameError: name 'helper' is not defined")
GREEN_OK = """HEAD={head} git_status= > python -m unittest -v
test_new_case (test_mod.T.test_new_case) ... ok
test_control_case (test_mod.T.test_control_case) ... ok

----------------------------------------------------------------------
Ran 2 tests in 0.01s

OK
exit=0
"""
CONTROL_OK = """HEAD={sha} git_status= > python -m unittest -v test_mod.T.test_control_case
test_control_case (test_mod.T.test_control_case) ... ok
exit=0
"""
RED_TEST = "test_mod.T.test_new_case"
CONTROL_TEST = "test_mod.T.test_control_case"
CONTROL_SOURCE = '''import unittest

class T(unittest.TestCase):
    def test_control_case(self):
        """An ordinary passing test."""
'''
REGRESSION_SOURCE = """
    def test_new_case(self):
        pass
"""
EXPECT_RED = RED_TEST + "=count=2"
CANONICAL = "agent-plugins/hooks/tool/mod.py"
SHIPPED = "plugins/tool/hooks/mod.py"


def shown(test_id: str) -> str:
    """Return a test label as this interpreter prints it. Python 3.10 leaves out the method."""
    owner, method = test_id.rsplit(".", 1)
    return f"{method} ({test_id if sys.version_info >= (3, 11) else owner})"


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class Fixture:
    """A synthetic repository and a clean evidence package built from it."""

    def __init__(self, root: Path, base_files=None):
        self.root = root
        self.repo = root / "repo"
        self.pkg = root / "pkg"
        self.repo.mkdir(parents=True)
        self.pkg.mkdir()
        self.git("init", "-q")
        self.write("tests/test_mod.py", CONTROL_SOURCE)
        self.write("agent-plugins/hooks/tool/mod.py", "VALUE = 1\n")
        self.write("plugins/tool/hooks/mod.py", "VALUE = 1\n")
        self.write(".claude-plugin/plugin.json", json.dumps({"name": "tool", "version": "1.0.0"}))
        self.write(".github/workflows/validate.yml", WORKFLOW)
        for path, content in (base_files or {}).items():
            self.write(path, content)
        self.base = self.commit("base")
        self.write("tests/test_mod.py", CONTROL_SOURCE + REGRESSION_SOURCE)
        self.write("agent-plugins/hooks/tool/mod.py", "VALUE = 2\n")
        self.write("plugins/tool/hooks/mod.py", "VALUE = 2\n")
        self.write(".claude-plugin/plugin.json", json.dumps({"name": "tool", "version": "1.0.1"}))
        self.head = self.commit("head")
        test_patch = self.git("diff", self.base, self.head, "--", "tests/test_mod.py")
        full_patch = self.git("diff", self.base, self.head)
        self.write_pkg("test-only.patch", test_patch)
        self.test_patch_sha = sha256(test_patch)
        self.run = {
            "baseSha": self.base, "headSha": self.head, "testPatchSha256": self.test_patch_sha,
            "candidatePatchSha256": sha256(full_patch),
            "artifacts": {"testPatch": "test-only.patch", "red": "red.log", "green": "green.log",
                          "review": "review.md", "pr": "pr.json"},
            "publication": {"ci": {"id": 7, "attempt": 1, "expectedJob": "validate",
                                   "workflowFile": "validate.yml", "steps": list(STEPS), "evidence": "pr-ci.json"}},
        }
        self.pr = {"headRefOid": self.head, "number": 3}
        self.ci = self.ci_data()
        self.roles = {
            "schemaVersion": 2, "candidateSha": self.head, "candidates": 0,
            "roles": {
                "reviewer": {"depth": "standard", "model": "model-a", "effort": "high", "session": "session-1",
                             "sha": self.head, "report": "review.md"},
                "verifier": {"mode": "independent", "depth": "standard", "model": "model-a", "effort": "high",
                             "session": "session-2", "sha": self.head, "report": "verification.md",
                             "replay": {"red": {"log": "verifier-red.log", "runId": "replay-red"},
                                        "green": {"log": "verifier-green.log", "runId": "replay-green"},
                                        "control": {"log": "verifier-control.log", "test": CONTROL_TEST,
                                                    "baseRunId": "control-base", "candidateRunId": "control-head"}}}}}
        self.record_head(self.head)
        self.save()

    def copy_to(self, root: Path):
        fixture = copy.deepcopy(self)
        fixture.root = root
        fixture.repo = root / "repo"
        fixture.pkg = root / "pkg"
        # Copy the whole Git directory, including the index, refs and objects.
        # Each test may change any of them independently.
        shutil.copytree(self.repo, fixture.repo)
        shutil.copytree(self.pkg, fixture.pkg)
        return fixture

    def record_head(self, head):
        self.head = self.run["headSha"] = self.roles["candidateSha"] = self.pr["headRefOid"] = head
        self.ci = self.ci_data()
        self.run["candidatePatchSha256"] = sha256(self.git("diff", self.base, head))
        red = RED_OK.format(base=self.base, patch=self.test_patch_sha)
        green = GREEN_OK.format(head=head)
        self.write_pkg("red.log", red)
        self.write_pkg("green.log", green)
        self.write_replay("red", self.bind_run(red, "replay-red"))
        self.write_replay("green", self.bind_run(green, "replay-green"))
        self.write_replay("control", self.control_log())
        self.write_discovery(json.dumps({"schema": 1, "test": CONTROL_TEST,
                                         "revisions": [{"sha": sha, "gitStatus": "", "testIds": [CONTROL_TEST]}
                                                       for sha in (self.base, head)]}))
        self.review_text = f"Scope: base={self.base}; head={head}; depth=standard; verifier=independent; limits: none\n"
        for role, text in (("reviewer", self.review_text), ("verifier", f"Verifier report for head {head}.\n")):
            record = self.roles["roles"][role]
            record["sha"] = head
            self.write_report(role, text)

    def write_report(self, role, text):
        record = self.roles["roles"][role]
        content = f"Evidence: role={role}; session={record['session']}; sha={record['sha']}\n{text}"
        record["reportSha256"] = sha256(content)
        self.write_pkg(record["report"], content)
        return content

    def bind_run(self, text, run_id):
        sha, rest = text.split(" ", 1)
        session = self.roles["roles"]["verifier"]["session"]
        return f"{sha} session={session} run_id={run_id} {rest}"

    def write_replay(self, kind, text):
        record = self.roles["roles"]["verifier"]["replay"][kind]
        record["logSha256"] = sha256(text)
        self.write_pkg(record["log"], text)

    def control_log(self):
        return (self.bind_run(CONTROL_OK.format(sha=self.base), "control-base")
                + self.bind_run(CONTROL_OK.format(sha=self.head), "control-head"))

    def write_discovery(self, text):
        self.write_pkg("control-discovery.json", text)
        entry = self.roles["roles"]["verifier"]["replay"]["control"]
        entry.update(discovery="control-discovery.json", discoverySha256=sha256(text))

    def collect_discovery(self):
        return subprocess.run(
            [sys.executable, "-I", str(COLLECTOR), "--repo", str(self.repo), "--base-sha", self.base,
             "--candidate-sha", self.head, "--test", CONTROL_TEST, "--import-root", "tests"],
            capture_output=True, text=True, check=False)

    def record_test_patch(self, patch_head, *paths):
        patch = self.git("diff", self.base, patch_head, "--", *paths)
        self.write_pkg("test-only.patch", patch)
        self.run["testPatchSha256"] = self.test_patch_sha = sha256(patch)
        self.record_head(self.head)

    def ci_data(self, sha=None, attempt=1, outcomes=None):
        outcomes = outcomes or {name: "success" for name in ["Check out repository", *STEPS]}
        steps = [{"name": n, "conclusion": c} for n, c in outcomes.items()]
        return {"headSha": sha or self.head, "databaseId": 7, "attempt": attempt, "status": "completed",
                "path": ".github/workflows/validate.yml",
                "conclusion": "success",
                "jobs": [{"name": "validate", "conclusion": "success", "steps": steps}]}

    def git(self, *args):
        result = subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.test",
                                 "-c", "core.autocrlf=false", *args], capture_output=True, encoding="utf-8", check=True)
        return result.stdout

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")

    def write_pkg(self, name, text):
        (self.pkg / name).write_text(text, encoding="utf-8", newline="")

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD").strip()

    def save(self):
        self.write_pkg("run.json", json.dumps(self.run))
        self.write_pkg("pr.json", json.dumps(self.pr))
        self.write_pkg("pr-ci.json", json.dumps(self.ci))
        self.write_pkg("review-roles.json", json.dumps(self.roles))

    def check(self, phase="all", *extra, with_sha=True, with_expectation=True):
        options = list(extra)
        if phase != "post-publish":
            if with_sha and "--candidate-sha" not in options:
                options += ["--candidate-sha", self.head]
            if with_expectation and "--expect-red" not in options:
                options += ["--expect-red", EXPECT_RED]
            if "--tests" not in options:
                options += ["--tests", RED_TEST, CONTROL_TEST]
        result = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), phase, "--package", str(self.pkg), "--repo", str(self.repo), *options],
            capture_output=True, text=True, check=False)
        if not result.stdout:
            raise AssertionError(f"verifier produced no JSON (exit {result.returncode}): {result.stderr}")
        return result.returncode, json.loads(result.stdout)


class VerifyReviewEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls._fixture_template = Fixture(Path(temporary.name))

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.fx = self._fixture_template.copy_to(Path(temporary.name))

    def assertFails(self, code, *extra, phase="all", **options):
        self.fx.save()
        exit_code, data = self.fx.check(phase, *extra, **options)
        self.assertEqual(exit_code, 1, data)
        self.assertIn(code, data["failure_codes"])
        return data

    def load_generator(self):
        spec = importlib.util.spec_from_file_location("evidence_test_wrappers", GENERATOR)
        generator = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = generator
        self.addCleanup(sys.modules.pop, spec.name)
        spec.loader.exec_module(generator)
        return generator

    def test_a_clean_package_passes_both_phases(self):
        exit_code, data = self.fx.check()
        self.assertEqual(exit_code, 0, data)
        self.assertTrue(data["ok"])
        self.assertEqual(data["failure_codes"], [])
        names = {c["check"] for c in data["checks"]}
        self.assertTrue({"shas", "patches", "red", "green", "roles", "generated", "pr_head", "ci", "ci_steps"} <= names)

    def test_fixture_copies_isolate_repository_and_evidence_changes(self):
        sibling = self._fixture_template.copy_to(self.fx.root / "sibling")
        original_head = self.fx.head
        blob = self.fx.git("rev-parse", f"{original_head}:{CANONICAL}").strip()
        object_path = Path(".git/objects") / blob[:2] / blob[2:]
        for path in (Path(CANONICAL), Path(".git/index"), object_path):
            self.assertFalse((self.fx.repo / path).samefile(sibling.repo / path))

        self.fx.write(CANONICAL, "VALUE = 3\n")
        self.fx.git("add", CANONICAL)
        self.assertIn(CANONICAL, self.fx.git("diff", "--cached", "--name-only"))
        self.assertEqual(sibling.git("diff", "--cached", "--name-only"), "")
        newer = self.fx.commit("fixture isolation change")
        self.assertNotEqual(newer, original_head)
        self.fx.write_pkg("review.md", "damaged report\n")
        self.assertFails("REPORT_HASH_MISMATCH", phase="pre-publish")
        self.fx.run["publication"]["ci"]["steps"].clear()
        self.fx.roles["roles"]["reviewer"]["session"] = "changed"
        self.fx.ci["jobs"][0]["steps"].clear()
        self.fx.pr["number"] = 42
        self.fx.save()
        object_file = self.fx.repo / object_path
        object_file.chmod(0o600)
        object_file.unlink()

        fresh = self._fixture_template.copy_to(self.fx.root / "fresh")
        for fixture in (sibling, fresh):
            with self.subTest(root=fixture.root):
                self.assertEqual(fixture.git("rev-parse", "HEAD").strip(), original_head)
                self.assertEqual(fixture.git("status", "--porcelain"), "")
                self.assertEqual(fixture.git("show", f"{original_head}:{CANONICAL}"), "VALUE = 2\n")
                with self.assertRaises(subprocess.CalledProcessError):
                    fixture.git("cat-file", "-e", newer)
                self.assertEqual(fixture.run["publication"]["ci"]["steps"], STEPS)
                self.assertEqual(fixture.roles["roles"]["reviewer"]["session"], "session-1")
                self.assertEqual(fixture.ci, fixture.ci_data())
                self.assertEqual(fixture.pr["number"], 3)
                fixture.save()
                exit_code, data = fixture.check()
                self.assertEqual(exit_code, 0, data)

    def test_a_missing_independent_verifier_is_distinct_from_an_inline_one(self):
        del self.fx.roles["roles"]["verifier"]
        data = self.assertFails("VERIFIER_MISSING", phase="pre-publish")
        self.assertNotIn("VERIFIER_INLINE", data["failure_codes"])
        self.fx.roles["roles"]["verifier"] = {"mode": "inline"}
        data = self.assertFails("VERIFIER_INLINE", phase="pre-publish")
        self.assertNotIn("VERIFIER_MISSING", data["failure_codes"])

    def test_the_legacy_package_reports_only_an_inline_verifier(self):
        (self.fx.pkg / "review-roles.json").unlink()
        self.fx.review_text = self.fx.review_text.replace("verifier=independent", "verifier=inline")
        content = self.fx.write_report("reviewer", self.fx.review_text)
        self.fx.run["review"] = {"model": "model-a", "reviewedHead": self.fx.head,
                                 "reportSha256": sha256(content)}
        self.fx.run["orca"] = {"reviewSession": "session-1"}
        self.fx.save()
        (self.fx.pkg / "review-roles.json").unlink()
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 1)
        self.assertEqual(data["failure_codes"], ["VERIFIER_INLINE"])

    def test_both_roles_in_one_session_fail(self):
        self.fx.roles["roles"]["verifier"]["session"] = "SESSION-1"
        self.assertFails("ROLE_SESSION_COLLISION", phase="pre-publish")

    def test_a_candidate_that_changed_after_review_is_stale(self):
        self.fx.write(CANONICAL, "VALUE = 3\n")
        newer = self.fx.commit("later change")
        self.assertFails("STALE_SHA", "--candidate-sha", newer, phase="pre-publish")

    def test_pre_publish_requires_an_explicit_candidate_sha(self):
        data = self.assertFails("CANDIDATE_SHA_REQUIRED", phase="pre-publish", with_sha=False)
        self.assertEqual(data["failure_codes"], ["CANDIDATE_SHA_REQUIRED"])

    def test_a_role_that_examined_another_sha_is_stale(self):
        self.fx.roles["roles"]["verifier"]["sha"] = self.fx.base
        self.assertFails("STALE_SHA", phase="pre-publish")

    def test_verifier_mode_is_explicit_and_agrees_with_the_scope(self):
        verifier = self.fx.roles["roles"]["verifier"]
        del verifier["mode"]
        self.assertFails("VERIFIER_MODE_MISSING", phase="pre-publish")
        verifier["mode"] = "independent"
        text = self.fx.review_text.replace("verifier=independent", "verifier=inline")
        self.fx.write_report("reviewer", text)
        data = self.assertFails("VERIFIER_MODE_MISMATCH", phase="pre-publish")
        self.assertEqual(data["failure_codes"], ["VERIFIER_MODE_MISMATCH"])

    def test_both_report_hashes_must_be_present_and_match(self):
        for role, record in self.fx.roles["roles"].items():
            with self.subTest(role=role):
                original = record.pop("reportSha256")
                self.assertFails("REPORT_HASH_MISSING", phase="pre-publish")
                record["reportSha256"] = "0" * 64
                self.assertFails("REPORT_HASH_MISMATCH", phase="pre-publish")
                record["reportSha256"] = original

    def test_both_roles_require_sha_and_session(self):
        for role, record in self.fx.roles["roles"].items():
            for field in ("sha", "session"):
                with self.subTest(role=role, field=field):
                    original = record.pop(field)
                    self.assertFails("ROLE_FIELD_MISSING", phase="pre-publish")
                    record[field] = original

    def test_ci_for_another_sha_or_attempt_fails_separately(self):
        self.fx.ci = self.fx.ci_data(sha=self.fx.base)
        data = self.assertFails("CI_SHA_MISMATCH", phase="post-publish")
        self.assertNotIn("CI_ATTEMPT_MISMATCH", data["failure_codes"])
        self.fx.ci = self.fx.ci_data(attempt=2)
        data = self.assertFails("CI_ATTEMPT_MISMATCH", phase="post-publish")
        self.assertNotIn("CI_SHA_MISMATCH", data["failure_codes"])

    def test_a_skipped_required_step_is_not_a_missing_one(self):
        outcomes = {"Check out repository": "success", "Validate packages": "success", "Run tests": "skipped"}
        self.fx.ci = self.fx.ci_data(outcomes=outcomes)
        data = self.assertFails("CI_STEP_SKIPPED", phase="post-publish")
        self.assertNotIn("CI_STEP_MISSING", data["failure_codes"])
        del outcomes["Run tests"]
        self.fx.ci = self.fx.ci_data(outcomes=outcomes)
        data = self.assertFails("CI_STEP_MISSING", phase="post-publish")
        self.assertNotIn("CI_STEP_SKIPPED", data["failure_codes"])

    def test_a_workflow_step_missing_from_the_recorded_list_is_still_required(self):
        self.fx.run["publication"]["ci"]["steps"] = ["Validate packages"]
        outcomes = {"Check out repository": "success", "Validate packages": "success"}
        self.fx.ci = self.fx.ci_data(outcomes=outcomes)
        self.assertFails("CI_STEP_MISSING", phase="post-publish")

    def test_ci_requires_workflow_run_attempt_job_and_at_least_one_step(self):
        config = self.fx.run["publication"]["ci"]
        for key, code in (
            ("workflowFile", "CI_WORKFLOW_MISSING"), ("id", "CI_RUN_MISSING"),
            ("attempt", "CI_ATTEMPT_MISSING"), ("expectedJob", "CI_JOB_MISSING"),
            ("steps", "CI_REQUIRED_STEPS_MISSING"),
        ):
            with self.subTest(key=key):
                original = config.pop(key)
                self.assertFails(code, phase="post-publish")
                config[key] = original
        config["steps"] = []
        self.assertFails("CI_REQUIRED_STEPS_MISSING", phase="post-publish")
        self.fx.run["publication"]["ci"] = {}
        self.assertFails("CI_WORKFLOW_MISSING", phase="post-publish")
        self.fx.run["publication"]["ci"] = config
        config["steps"] = STEPS
        self.fx.ci["jobs"][0]["steps"] = []
        self.assertFails("CI_STEP_MISSING", phase="post-publish")

    def test_ci_workflow_path_must_match_even_at_the_same_sha(self):
        self.fx.ci["path"] = ".github/workflows/another.yml"
        self.assertFails("CI_WORKFLOW_MISMATCH", phase="post-publish")
        del self.fx.ci["path"]
        self.assertFails("CI_WORKFLOW_EVIDENCE_MISSING", phase="post-publish")

    def test_a_red_test_that_fails_for_an_unrelated_reason_is_rejected(self):
        self.fx.write_pkg("red.log", RED_EXTRANEOUS.format(base=self.fx.base, patch=self.fx.test_patch_sha))
        self.assertFails("RED_EXTRANEOUS_CAUSE", phase="pre-publish")

    def test_an_expected_cause_must_appear_in_the_base_failure(self):
        self.fx.save()
        exit_code, data = self.fx.check("pre-publish", "--expect-red", EXPECT_RED)
        self.assertEqual(exit_code, 0, data)
        self.assertFails("RED_WRONG_CAUSE", "--expect-red", RED_TEST + "=other text", phase="pre-publish")

    def test_an_unrelated_assertion_and_an_unspecified_reason_are_rejected(self):
        text = RED_OK.format(base=self.fx.base, patch=self.fx.test_patch_sha)
        self.fx.write_pkg("red.log", text.replace("AssertionError: 'count=2' != 'count=1'",
                                                  "AssertionError: an unrelated assertion"))
        self.assertFails("RED_WRONG_CAUSE", phase="pre-publish")
        self.assertFails("RED_EXPECTATION_MISSING", phase="pre-publish", with_expectation=False)

    def test_red_must_record_a_nonzero_exit(self):
        text = RED_OK.format(base=self.fx.base, patch=self.fx.test_patch_sha)
        self.fx.write_pkg("red.log", text.replace("exit=1\n", ""))
        self.assertFails("RED_EXIT_MISSING", phase="pre-publish")
        self.fx.write_pkg("red.log", text.replace("exit=1", "exit=0"))
        self.assertFails("RED_EXIT_ZERO", phase="pre-publish")

    def test_a_test_that_never_failed_on_the_base_is_not_red(self):
        passing = RED_OK.replace("... FAIL", "... ok").format(base=self.fx.base, patch=self.fx.test_patch_sha)
        self.fx.write_pkg("red.log", passing.split("=====")[0])
        self.assertFails("RED_NOT_RED", phase="pre-publish")

    def test_a_working_tree_run_needs_a_recorded_hash(self):
        text = RED_OK.format(base=self.fx.base, patch=self.fx.test_patch_sha).replace(
            f" test_only_patch_sha256={self.fx.test_patch_sha}", "")
        self.fx.write_pkg("red.log", text)
        self.assertFails("WORKTREE_HASH_MISSING", phase="pre-publish")

    def test_a_different_test_patch_is_detected(self):
        self.fx.write_pkg("test-only.patch", (self.fx.pkg / "test-only.patch").read_text() + "\n")
        self.assertFails("PATCH_HASH_MISMATCH", phase="pre-publish")

    def test_a_green_run_must_be_on_the_candidate(self):
        self.fx.write_pkg("green.log", GREEN_OK.format(head=self.fx.base))
        self.assertFails("GREEN_NOT_ON_CANDIDATE", phase="pre-publish")

    def test_a_failing_green_run_is_rejected(self):
        self.fx.write_pkg("green.log", GREEN_OK.format(head=self.fx.head).replace("exit=0", "exit=1"))
        self.assertFails("GREEN_NOT_GREEN", phase="pre-publish")

    def test_dirty_green_tree_must_match_the_candidate_tree(self):
        green = GREEN_OK.format(head=self.fx.head)
        for sha, code in ((self.fx.base, "GREEN_TREE_MISMATCH"), (self.fx.head, None)):
            tree = self.fx.git("rev-parse", f"{sha}^{{tree}}").strip()
            self.fx.write_pkg("green.log", green.replace("git_status=", f"tree={tree} git_status= M mod.py"))
            if code:
                self.assertFails(code, phase="pre-publish")
            else:
                exit_code, data = self.fx.check("pre-publish")
                self.assertEqual(exit_code, 0, data)

    def test_missing_evidence_names_the_file(self):
        (self.fx.pkg / "red.log").unlink()
        data = self.assertFails("EVIDENCE_MISSING", phase="pre-publish")
        self.assertIn("red.log", json.dumps(data["checks"]))

    def test_an_empty_candidate_list_requires_the_verifier_replay(self):
        del self.fx.roles["roles"]["verifier"]["replay"]
        self.assertFails("VERIFIER_REPLAY_MISSING", phase="pre-publish")

    def test_verifier_replay_opens_and_validates_each_log(self):
        for kind, code in (
            ("red", "RED_NOT_ON_BASE"), ("green", "GREEN_NOT_ON_CANDIDATE"),
            ("control", "VERIFIER_CONTROL_NOT_GREEN"),
        ):
            with self.subTest(kind=kind):
                path = self.fx.pkg / f"verifier-{kind}.log"
                original = path.read_bytes()
                path.unlink()
                data = self.assertFails("EVIDENCE_MISSING", phase="pre-publish")
                self.assertIn(f"verifier_{kind}", {c["check"] for c in data["checks"] if c["code"]})
                path.write_bytes(b"")
                self.assertFails(code, phase="pre-publish")
                path.write_bytes(original)
        one_side, head_side = self.fx.control_log().split(f"HEAD={self.fx.head}", 1)
        self.fx.write_replay("control", one_side + f"HEAD={self.fx.head}" + head_side.replace("exit=0", "exit=1"))
        self.assertFails("VERIFIER_CONTROL_NOT_GREEN", phase="pre-publish")
        self.fx.write_replay("control", one_side)
        self.assertFails("VERIFIER_CONTROL_NOT_GREEN", phase="pre-publish")
        self.fx.write_replay("control", self.fx.control_log())
        red = (self.fx.pkg / "verifier-red.log").read_text(encoding="utf-8")
        self.fx.write_replay("red", red.replace("count=2", "wrong reason"))
        self.assertFails("RED_WRONG_CAUSE", phase="pre-publish")
        self.fx.write_replay("red", red)
        green = (self.fx.pkg / "verifier-green.log").read_text(encoding="utf-8")
        self.fx.write_replay("green", green.replace("exit=0", "exit=1"))
        self.assertFails("GREEN_NOT_GREEN", phase="pre-publish")

    def test_a_shipped_copy_must_equal_the_canonical_blob(self):
        self.fx.write(SHIPPED, "VALUE = 99\n")
        self.fx.record_head(self.fx.commit("drift"))
        data = self.assertFails("GENERATED_COPY_DIFFERS", phase="pre-publish")
        self.assertIn(SHIPPED, json.dumps(data["checks"]))

    def test_a_deleted_shipped_copy_fails_while_its_canonical_file_exists(self):
        (self.fx.repo / SHIPPED).unlink()
        self.fx.record_head(self.fx.commit("delete shipped copy"))
        self.assertFails("GENERATED_COPY_MISSING", phase="pre-publish")
        (self.fx.repo / CANONICAL).unlink()
        self.fx.record_head(self.fx.commit("delete canonical file too"))
        self.fx.save()
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 0, data)

    def test_a_transformed_skill_copy_is_checked_against_generator_output(self):
        generator = self.load_generator()
        source_root = self.fx.repo / "agent-plugins/skills"
        directory = source_root / "demo"
        canonical = "agent-plugins/skills/demo/SKILL.md"
        original = "---\nname: demo\ndescription: Demo\n---\n\n# Demo\n"
        self.fx.write(canonical, original)
        source = generator.read_source_skill(directory)
        copies = {}
        for key, label in (("codex", "Codex"), ("claude", "Claude Code")):
            platform = generator.PlatformTarget(key=key, label=label, root=self.fx.repo / key / "skills")
            copies[f"{key}/skills/demo/SKILL.md"] = generator.render_skill_md(source, platform, source_root, self.fx.repo)
        self.fx = Fixture(self.fx.root / "transformed", {canonical: original, **copies})
        updated = original.replace("# Demo", "# Updated")
        self.fx.write(canonical, updated)
        self.fx.record_head(self.fx.commit("change canonical heading without regeneration"))
        self.assertFails("GENERATED_COPY_DIFFERS", phase="pre-publish")
        for copy, rendered in copies.items():
            self.fx.write(copy, rendered.replace("# Demo", "# Updated"))
        self.fx.record_head(self.fx.commit("regenerate wrapper"))
        self.fx.save()
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 0, data)

    def test_cr001_replay_requires_own_run_identity_and_no_author_log_alias(self):
        red = self.fx.roles["roles"]["verifier"]["replay"]["red"]
        replay_path = self.fx.pkg / red["log"]
        original_log = replay_path.read_text(encoding="utf-8")
        author = self.fx.pkg / "red.log"
        original_record = red.copy()
        red.update(log="red.log", logSha256=sha256(author.read_text(encoding="utf-8")))
        self.assertFails("VERIFIER_REPLAY_ALIAS", phase="pre-publish")
        red.update(original_record)
        replay_path.unlink()
        os.link(author, replay_path)
        self.assertFails("VERIFIER_REPLAY_ALIAS", phase="pre-publish")
        replay_path.unlink()
        self.fx.write_replay("red", author.read_text(encoding="utf-8"))
        self.assertFails("VERIFIER_REPLAY_BINDING_MISMATCH", phase="pre-publish")
        self.fx.write_replay("red", original_log.replace("run_id=replay-red", "run_id=replay-green"))
        self.assertFails("VERIFIER_REPLAY_BINDING_MISMATCH", phase="pre-publish")
        self.fx.write_replay("red", original_log)
        self.fx.save()
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 0, data)

    def test_cr002_control_requires_explicit_clean_status_and_the_declared_test(self):
        control = self.fx.control_log()
        for log in (control.replace("git_status=", "git_status= M product.py", 1),
                    control.replace("git_status= ", "", 1),
                    control.replace(self.fx.head, self.fx.base),
                    control.replace(CONTROL_TEST, "other_mod.T.test_control_case")):
            with self.subTest(log=log):
                self.fx.write_replay("control", log)
                self.assertFails("VERIFIER_CONTROL_NOT_GREEN", phase="pre-publish")

    def test_cr003_green_without_status_needs_the_exact_candidate_tree(self):
        unbound = GREEN_OK.format(head=self.fx.head).replace("git_status= ", "")
        self.fx.write_pkg("green.log", unbound)
        self.assertFails("GREEN_CHECKOUT_UNBOUND", phase="pre-publish")
        tree = self.fx.git("rev-parse", f"{self.fx.head}^{{tree}}").strip()
        self.fx.write_pkg("green.log", unbound.replace(" > ", f" tree={tree} > ", 1))
        self.fx.save()
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 0, data)
        self.fx.write_replay("green", self.fx.bind_run(unbound, "replay-green"))
        data = self.assertFails("GREEN_CHECKOUT_UNBOUND", phase="pre-publish")
        self.assertIn("verifier_green", {row["check"] for row in data["checks"] if row["code"]})

    def test_cr004_only_one_scope_line_can_bind_mode_and_depth(self):
        inline = self.fx.review_text.replace("verifier=independent", "verifier=inline")
        self.fx.write_report("reviewer", "Example verifier=independent\n" + inline)
        self.assertFails("VERIFIER_MODE_MISMATCH", phase="pre-publish")
        for text in (inline.replace("depth=standard", ""),
                     inline.replace("verifier=inline", "verifier=inline; verifier=independent"),
                     inline + self.fx.review_text):
            with self.subTest(text=text):
                self.fx.write_report("reviewer", text)
                self.assertFails("REVIEW_SCOPE_INVALID", phase="pre-publish")

    def test_cr005_distinct_sessions_cannot_share_a_report_or_its_binding(self):
        roles = self.fx.roles["roles"]
        reviewer, verifier = roles["reviewer"], roles["verifier"]
        original = verifier.copy()
        verifier.update(report=reviewer["report"], reportSha256=reviewer["reportSha256"])
        self.assertFails("ROLE_REPORT_COLLISION", phase="pre-publish")
        verifier.update(original)
        self.fx.write_pkg(verifier["report"], (self.fx.pkg / reviewer["report"]).read_text(encoding="utf-8"))
        verifier["reportSha256"] = reviewer["reportSha256"]
        self.assertFails("REPORT_BINDING_MISMATCH", phase="pre-publish")

    def test_cr006_new_canonical_resource_requires_every_expected_distribution(self):
        self.fx.write("agent-plugins/marketplace-layout.json", '{"tool":{"skills":["demo"]}}\n')
        self.fx.write("agent-plugins/skills/demo/SKILL.md", "# Demo\n")
        path = "demo/references/new.md"
        self.fx.write("agent-plugins/skills/" + path, "# New\n")
        self.fx.write("codex/skills/" + path, "# New\n")
        self.fx.write("plugins/tool/skills/" + path, "# New\n")
        self.fx.record_head(self.fx.commit("one expected resource copy omitted"))
        data = self.assertFails("GENERATED_COPY_MISSING", phase="pre-publish")
        self.assertIn("claude/skills/" + path, json.dumps(data["checks"]))

    def test_cr006_new_resource_is_required_in_a_marketplace_support_skill(self):
        dependency = "# Consumer\n\n[Demo](../demo/SKILL.md)\n"
        files = {
            "agent-plugins/marketplace-layout.json": '{"tool":{"skills":["demo"]},"consumer":{"skills":["consumer"]}}\n',
            "agent-plugins/skills/demo/SKILL.md": "# Demo\n",
            "agent-plugins/skills/consumer/SKILL.md": dependency,
        }
        self.fx = Fixture(self.fx.root / "support", files)
        path = "demo/references/new.md"
        for root in ("agent-plugins/skills", "claude/skills", "codex/skills", "plugins/tool/skills"):
            self.fx.write(root + "/" + path, "# New\n")
        self.fx.write("plugins/consumer/skills/consumer/SKILL.md",
                      dependency.replace("../demo/SKILL.md", "../../support/demo/SKILL.md"))
        self.fx.record_head(self.fx.commit("one expected support copy omitted"))
        data = self.assertFails("GENERATED_COPY_MISSING", phase="pre-publish")
        self.assertIn("plugins/consumer/support/" + path, json.dumps(data["checks"]))
        self.fx.write("plugins/consumer/support/" + path, "# New\n")
        self.fx.record_head(self.fx.commit("ship the support copy"))
        self.fx.save()
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 0, data)

    def dependency_fixture(self, linked, alternate=False):
        layout = '{"tool":{"skills":["demo"]},"consumer":{"skills":["consumer"]}}\n'
        sources = {"demo/SKILL.md": "# Demo\n", "demo/references/stable.md": "# Stable\n"}
        note = "consumer/references/link.md"
        link = "[Demo](../../demo/SKILL.md)\n"
        files = {"agent-plugins/marketplace-layout.json": layout, "agent-plugins/skills/consumer/SKILL.md": "# Consumer\n"}
        for path, content in sources.items():
            files["agent-plugins/skills/" + path] = content
            if linked:
                files["plugins/consumer/support/" + path] = content
        self.write_dependency_note(note, link if linked else "# No link\n", files)
        if alternate:
            self.write_dependency_note("consumer/references/second.md", link, files)
        self.fx = Fixture(self.fx.root / "dependency", files)
        return note, link, sources

    def write_dependency_note(self, path, text, files=None):
        for root in ("agent-plugins/skills", "claude/skills", "codex/skills", "plugins/consumer/skills"):
            copy = text.replace("../../demo/", "../../../support/demo/") if root.startswith("plugins/") else text
            if files is None:
                self.fx.write(root + "/" + path, copy)
            else:
                files[root + "/" + path] = copy

    def test_cr006_new_dependency_requires_unchanged_support_files(self):
        note, link, sources = self.dependency_fixture(linked=False)
        self.write_dependency_note(note, link)
        self.fx.record_head(self.fx.commit("add a dependency without the support skill"))
        with self.subTest("missing support"):
            data = self.assertFails("GENERATED_COPY_MISSING", phase="pre-publish")
            for path in sources:
                self.assertIn("plugins/consumer/support/" + path, json.dumps(data["checks"]))
        for path, content in sources.items():
            self.fx.write("plugins/consumer/support/" + path, content)
        self.fx.record_head(self.fx.commit("ship the support skill"))
        self.fx.save()
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 0, data)

    def test_cr007_removed_last_dependency_retires_unchanged_support_files(self):
        for alternate in (False, True):
            with self.subTest(alternate=alternate):
                note, _, sources = self.dependency_fixture(linked=True, alternate=alternate)
                self.write_dependency_note(note, "# No link\n")
                self.fx.record_head(self.fx.commit("remove one dependency"))
                if alternate:
                    self.fx.save()
                    exit_code, data = self.fx.check("pre-publish")
                    self.assertEqual(exit_code, 0, data)
                else:
                    with self.subTest("orphaned support"):
                        data = self.assertFails("GENERATED_COPY_ORPHANED", phase="pre-publish")
                        for path in sources:
                            self.assertIn("plugins/consumer/support/" + path, json.dumps(data["checks"]))
                    for path in sources:
                        (self.fx.repo / "plugins/consumer/support" / path).unlink()
                    self.fx.record_head(self.fx.commit("retire the support skill"))
                    self.fx.save()
                    exit_code, data = self.fx.check("pre-publish")
                    self.assertEqual(exit_code, 0, data)

    def test_cr007_surviving_orphan_fails_and_paired_deletion_passes(self):
        (self.fx.repo / CANONICAL).unlink()
        self.fx.record_head(self.fx.commit("leave the orphan shipped"))
        data = self.assertFails("GENERATED_COPY_ORPHANED", phase="pre-publish")
        self.assertIn(SHIPPED, json.dumps(data["checks"]))
        (self.fx.repo / SHIPPED).unlink()
        self.fx.record_head(self.fx.commit("remove the former copy"))
        self.fx.save()
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 0, data)

    def test_cr008_patch_records_cover_added_deleted_and_quoted_files(self):
        deleted = "tests/test_mod.py"
        added = "tests/test_доп.py"
        source = (self.fx.repo / deleted).read_text(encoding="utf-8")
        (self.fx.repo / deleted).unlink()
        self.fx.write(added, source)
        patched = self.fx.commit("remove old tests and add quoted test path")
        self.fx.record_head(patched)
        self.fx.record_test_patch(patched, added, deleted)
        self.fx.save()
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 0, data)
        self.assertIn("2 reconstructed file record(s)", json.dumps(data["checks"]))
        self.fx.write(added, source + "\n# Different blob\n")
        self.fx.record_head(self.fx.commit("wrong test blob"))
        data = self.assertFails("TEST_PATCH_NOT_IN_CANDIDATE", phase="pre-publish")
        self.assertIn(added, next(row["detail"] for row in data["checks"] if row["code"] == "TEST_PATCH_NOT_IN_CANDIDATE"))
        (self.fx.repo / added).unlink()
        self.fx.record_head(self.fx.commit("test file missing"))
        self.assertFails("TEST_PATCH_NOT_IN_CANDIDATE", phase="pre-publish")
        self.fx.write(added, source)
        self.fx.write(deleted, CONTROL_SOURCE)
        self.fx.record_head(self.fx.commit("file deleted by the patch still ships"))
        self.assertFails("TEST_PATCH_NOT_IN_CANDIDATE", phase="pre-publish")

    def test_cr008_patch_postimage_includes_git_mode(self):
        path = "tests/test_mode.py"
        self.fx.write(path, "# Same bytes in both trees\n")
        normal = self.fx.commit("add a regular file")
        self.fx.record_head(normal)
        self.fx.record_test_patch(normal, path)
        self.fx.save()
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 0, data)
        self.fx.git("update-index", "--chmod=+x", "--", path)
        self.fx.git("commit", "-qm", "change only the Git mode")
        executable = self.fx.git("rev-parse", "HEAD").strip()
        self.assertIn("100644", self.fx.git("ls-tree", normal, "--", path))
        self.assertIn("100755", self.fx.git("ls-tree", executable, "--", path))
        self.assertEqual(self.fx.git("rev-parse", f"{normal}:{path}"), self.fx.git("rev-parse", f"{executable}:{path}"))
        self.fx.record_head(executable)
        data = self.assertFails("TEST_PATCH_NOT_IN_CANDIDATE", phase="pre-publish")
        self.assertIn(f"{path}: post-image does not match the candidate mode and blob", json.dumps(data["checks"]))

    def test_cr009_job_key_and_display_name_resolve_to_the_same_steps(self):
        path = ".github/workflows/validate.yml"
        text = WORKFLOW.replace("  validate:\n", '  validate:\n    name: "Package validation"\n')
        self.fx.write(path, text)
        self.fx.record_head(self.fx.commit("name the validation job"))
        ci = self.fx.run["publication"]["ci"]
        ci["steps"] = ["Validate packages"]
        self.fx.ci["jobs"][0]["name"] = "Package validation"
        self.fx.ci["jobs"][0]["steps"][-1]["conclusion"] = "skipped"
        for selector in ("validate", "Package validation"):
            ci["expectedJob"] = selector
            self.assertFails("CI_STEP_SKIPPED", phase="post-publish")
        self.fx.write(path, text + "  other:\n    name: Package validation\n    steps: []\n")
        self.fx.record_head(self.fx.commit("ambiguous job display name"))
        self.assertFails("CI_JOB_AMBIGUOUS", phase="post-publish")

    def test_cr010_post_publish_checks_supplied_roles_and_permits_ci_only(self):
        self.fx.roles["candidateSha"] = self.fx.base
        self.assertFails("STALE_SHA", phase="post-publish")
        ordinary = self.fx.pkg / "review-roles.json"
        explicit = self.fx.pkg / "other-roles.json"
        ordinary.rename(explicit)
        exit_code, data = self.fx.check("post-publish", "--roles", str(explicit))
        self.assertEqual(exit_code, 1, data)
        self.assertEqual(data["failure_codes"], ["STALE_SHA"])
        exit_code, data = self.fx.check("post-publish")
        self.assertEqual(exit_code, 0, data)

    def test_cr010_post_publish_checks_each_examined_sha(self):
        explicit = self.fx.pkg / "other-roles.json"
        default = self.fx.pkg / "review-roles.json"
        for name, role in self.fx.roles["roles"].items():
            role["sha"] = self.fx.base
            self.fx.save()
            default.replace(explicit)
            for args in (("--roles", str(explicit)), ()):
                with self.subTest(role=name, explicit=bool(args)):
                    if not args:
                        explicit.replace(default)
                    exit_code, data = self.fx.check("post-publish", *args)
                    self.assertEqual(exit_code, 1, data)
                    self.assertEqual(data["failure_codes"], ["STALE_SHA"])
                    self.assertIn(f"{name}.sha", next(row["detail"] for row in data["checks"] if row["code"]))
            role["sha"] = self.fx.head
        self.fx.save()
        exit_code, data = self.fx.check("post-publish")
        self.assertEqual(exit_code, 0, data)
        default.unlink()
        exit_code, data = self.fx.check("post-publish")
        self.assertEqual(exit_code, 0, data)

    def test_cr011_only_provably_inapplicable_workflow_steps_may_be_skipped(self):
        text = WORKFLOW.replace("      - name: Validate packages\n", "      - name: Validate packages\n        id: release\n")
        text += "      - name: Publish\n        if: steps.release.outputs.needed == 'true'\n        run: echo publish\n"
        self.fx.write(".github/workflows/validate.yml", text)
        self.fx.record_head(self.fx.commit("conditionally publish"))
        job = self.fx.ci["jobs"][0]
        job["steps"].append({"name": "Publish", "conclusion": "skipped"})
        self.assertFails("CI_STEP_APPLICABILITY_UNKNOWN", phase="post-publish")
        job["stepOutputs"] = {"release": {"needed": "true"}}
        self.assertFails("CI_STEP_SKIPPED", phase="post-publish")
        job["stepOutputs"]["release"]["needed"] = "false"
        self.fx.save()
        exit_code, data = self.fx.check("post-publish")
        self.assertEqual(exit_code, 0, data)
        self.assertIn("skip", {row["status"] for row in data["checks"]})
        job["steps"][-2]["conclusion"] = "skipped"
        self.assertFails("CI_STEP_SKIPPED", phase="post-publish")

    def test_cr012_equal_short_methods_in_other_modules_do_not_match(self):
        green = GREEN_OK.format(head=self.fx.head)
        for alias in ("other_mod.T.test_new_case", "test_mod.Other.test_new_case"):
            self.fx.write_pkg("green.log", green.replace(RED_TEST, alias))
            self.assertFails("GREEN_NOT_GREEN", phase="pre-publish")
        self.fx.write_pkg("green.log", green)
        red = RED_OK.format(base=self.fx.base, patch=self.fx.test_patch_sha)
        self.fx.write_pkg("red.log", red.replace(f"FAIL: test_new_case ({RED_TEST})",
                                                "FAIL: test_new_case (other_mod.T.test_new_case)"))
        self.assertFails("RED_EXTRANEOUS_CAUSE", phase="pre-publish")

    def test_cr013_all_refuted_candidates_still_require_replay(self):
        self.fx.roles["candidates"] = 1
        self.fx.write_report("reviewer", self.fx.review_text + "Candidate: CR-001\n")
        self.fx.write_report("verifier", "Decision: CR-001 REFUTED\n")
        verifier = self.fx.roles["roles"]["verifier"]
        replay = verifier.pop("replay")
        self.assertFails("VERIFIER_REPLAY_MISSING", phase="pre-publish")
        self.fx.write_report("verifier", "")
        self.assertFails("VERIFIER_DECISIONS_INVALID", phase="pre-publish")
        self.fx.write_report("verifier", "Decision: CR-002 PLAUSIBLE\n")
        self.assertFails("VERIFIER_DECISIONS_INVALID", phase="pre-publish")
        self.fx.write_report("verifier", "Decision: CR-001 REFUTED\n")
        verifier["replay"] = replay
        self.fx.save()
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 0, data)

    def test_cr014_control_discovery_is_required_on_both_clean_shas(self):
        result = self.fx.collect_discovery()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.fx.write_discovery(result.stdout)
        self.fx.save()
        exit_code, data = self.fx.check()
        self.assertEqual(exit_code, 0, data)

        with self.subTest("discovery cannot be reused at another SHA"):
            record = json.loads(result.stdout)
            record["revisions"][0]["sha"] = self.fx.head
            self.fx.write_discovery(json.dumps(record))
            self.assertFails("VERIFIER_CONTROL_DISCOVERY_INVALID")

        self.fx = Fixture(self.fx.root / "candidate-only", {"tests/test_mod.py": "import unittest\n"})
        result = self.fx.collect_discovery()
        self.assertEqual(result.returncode, 1, result.stderr)
        rows = json.loads(result.stdout)["revisions"]
        self.assertEqual(rows, [{"sha": self.fx.base, "gitStatus": "", "testIds": []},
                                {"sha": self.fx.head, "gitStatus": "", "testIds": [CONTROL_TEST]}])
        self.fx.write_discovery(result.stdout)
        data = self.assertFails("VERIFIER_CONTROL_NOT_DISCOVERED")
        row = next(row for row in data["checks"] if row["code"] == "VERIFIER_CONTROL_NOT_DISCOVERED")
        self.assertEqual(row["detail"], f"{CONTROL_TEST} is unavailable at {self.fx.base}")

    def test_cr015_both_red_runs_need_checkout_and_patch_binding(self):
        red = RED_OK.format(base=self.fx.base, patch=self.fx.test_patch_sha)
        head, output = red.split("\n", 1)

        def record(header):
            text = f"{header} > python -m unittest -v\n{output}"
            self.fx.write_pkg("red.log", text)
            self.fx.write_replay("red", self.fx.bind_run(text, "replay-red"))
            self.fx.save()

        record(f"HEAD={self.fx.base}")
        with self.subTest("both unbound"):
            data = self.assertFails("RED_CHECKOUT_UNBOUND")
            self.assertEqual({row["check"] for row in data["checks"] if row["code"] == "RED_CHECKOUT_UNBOUND"},
                             {"red", "verifier_red"})

        record(head.split(" > ", 1)[0])
        exit_code, data = self.fx.check()
        self.assertEqual(exit_code, 0, data)

        self.fx.git("checkout", "--detach", self.fx.base)
        self.fx.git("apply", "--cached", str(self.fx.pkg / "test-only.patch"))
        tree = self.fx.git("write-tree").strip()
        record(f"HEAD={self.fx.base} tree={tree} git_status=M tests/test_mod.py")
        with self.subTest("exact patched base tree"):
            exit_code, data = self.fx.check()
            self.assertEqual(exit_code, 0, data)
        wrong_tree = self.fx.git("rev-parse", f"{self.fx.head}^{{tree}}").strip()
        record(f"HEAD={self.fx.base} tree={wrong_tree} git_status=M tests/test_mod.py")
        with self.subTest("wrong patched base tree"):
            data = self.assertFails("RED_TREE_MISMATCH")
            self.assertEqual({row["check"] for row in data["checks"] if row["code"] == "RED_TREE_MISMATCH"},
                             {"red", "verifier_red"})

    def test_cr016_normalizes_workflow_condition_scalars_before_checking_a_skip(self):
        allowed = ("false # optional after handoff", "'false'",
                   "\"github.event_name == 'push # literal'\" # 'comment' with \"quotes\"")
        for expression, expected in [(expression, None) for expression in allowed] + [
                ("'true' # must run", "CI_STEP_SKIPPED"),
                ("steps.release.outputs.needed == 'true' # missing evidence", "CI_STEP_APPLICABILITY_UNKNOWN")]:
            with self.subTest(expression=expression):
                text = WORKFLOW + f"      - name: Publish\n        if: {expression}\n        run: echo publish\n"
                self.fx.write(".github/workflows/validate.yml", text)
                self.fx.record_head(self.fx.commit("set the workflow condition"))
                self.fx.ci["event"] = "push"
                self.fx.ci["jobs"][0]["steps"].append({"name": "Publish", "conclusion": "skipped"})
                if expected:
                    self.assertFails(expected, phase="post-publish")
                else:
                    self.fx.save()
                    exit_code, data = self.fx.check("post-publish")
                    self.assertEqual(exit_code, 0, data)
                    self.assertTrue(any(row["status"] == "skip" and "'Publish'" in row["detail"] for row in data["checks"]))
                    self.fx.run["publication"]["ci"]["steps"] = [*STEPS, "Publish"]
                    self.assertFails("CI_STEP_SKIPPED", phase="post-publish")
                    self.fx.run["publication"]["ci"]["steps"] = STEPS

    def test_cr017_standard_unittest_description_rows_keep_exact_test_identity(self):
        def capture(expect):
            env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
            result = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", RED_TEST, CONTROL_TEST],
                                    cwd=self.fx.repo, env=env, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, expect, result.stderr)
            self.assertIn(f"{shown(RED_TEST)}\nAn ordinary documented regression. ... ", result.stderr)
            return result.stderr + f"exit={result.returncode}\n"

        source = CONTROL_SOURCE + '''
    def test_new_case(self):
        """An ordinary documented regression."""
        self.assertEqual(RESULT, "count=1")
'''
        self.fx.write("tests/test_mod.py", source.replace("RESULT", '"count=2"'))
        red = capture(1)
        self.fx.write("tests/test_mod.py", source.replace("RESULT", '"count=1"'))
        green = capture(0)
        self.fx.write_pkg("red.log", f"HEAD={self.fx.base} test_only_patch_sha256={self.fx.test_patch_sha} "
                                     "git_status=M tests/test_mod.py > python -m unittest -v\n" + red)
        green_header = f"HEAD={self.fx.head} git_status= > python -m unittest -v\n"
        self.fx.write_pkg("green.log", green_header + green)
        with self.subTest("described failure and success"):
            exit_code, data = self.fx.check("pre-publish")
            self.assertEqual(exit_code, 0, data)
            self.assertEqual({row["check"] for row in data["checks"] if row["status"] == "pass"} & {"red", "green"},
                             {"red", "green"})
        for wrong in ("other.T.test_new_case", "test_mod.Other.test_new_case", "test_mod.T.test_other"):
            with self.subTest(wrong=wrong):
                alternate = green.replace(shown(RED_TEST), shown(wrong))
                self.fx.write_pkg("green.log", green_header + alternate)
                self.assertFails("GREEN_NOT_GREEN", phase="pre-publish")
        self.fx.write_pkg("green.log", green_header + green.replace("An ordinary documented regression. ... ok\n", ""))
        self.assertFails("TEST_RUN_AMBIGUOUS", phase="pre-publish")

    def test_cr018_ci_only_ignores_legacy_receipts_without_a_roles_file(self):
        self.fx.run["review"] = {"dispatchReceipt": "broken-receipt.json"}
        self.fx.write_pkg("broken-receipt.json", "[")
        self.fx.save()
        roles_path = self.fx.pkg / "review-roles.json"
        roles_path.unlink()
        with self.subTest("CI-only with unreadable legacy attachment"):
            exit_code, data = self.fx.check("post-publish", "--candidate-sha", self.fx.head)
            self.assertEqual(exit_code, 0, data)
            self.assertTrue(any(row["check"] == "ci" and row["status"] == "pass" for row in data["checks"]))
        self.fx.write_pkg(roles_path.name, "[")
        exit_code, data = self.fx.check("post-publish", "--roles", str(roles_path))
        self.assertEqual(exit_code, 2, data)
        self.assertIn("review-roles.json: unreadable JSON", data["error"])

    def test_cr019_description_that_looks_like_a_result_keeps_its_own_id(self):
        actual_test = "test_mod.T.test_actual_case"
        source = f'''import unittest

class T(unittest.TestCase):
    def test_actual_case(self):
        """{shown(RED_TEST)}"""
        self.assertEqual(RESULT, "count=1")

    def test_new_case(self):
        pass
'''
        def capture(expect, observed, *test_ids, description_suffix=""):
            test_source = source.replace("RESULT", repr(observed))
            test_source = test_source.replace(f"{shown(RED_TEST)}\"\"\"", f"{shown(RED_TEST)}{description_suffix}\"\"\"")
            self.fx.write("tests/test_mod.py", test_source)
            env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
            result = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", *test_ids],
                                    cwd=self.fx.repo, env=env, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, expect, result.stderr)
            return result.stderr + f"exit={result.returncode}\n"

        green = capture(0, "count=1", actual_test)
        green_header = f"HEAD={self.fx.head} git_status= > python -m unittest -v\n"
        self.assertIn(f"{shown(actual_test)}\n{shown(RED_TEST)} ... ok", green)
        self.fx.write_pkg("green.log", green_header + green)
        red = RED_OK.format(base=self.fx.base, patch=self.fx.test_patch_sha)
        self.fx.write_pkg("red.log", red.replace(f"test_control_case ({CONTROL_TEST}) ... ok\n", ""))
        with self.subTest("only the unrun ID was requested"):
            self.assertFails("GREEN_NOT_GREEN", "--tests", RED_TEST, phase="pre-publish")

        red_header = (f"HEAD={self.fx.base} test_only_patch_sha256={self.fx.test_patch_sha} "
                      "git_status=M tests/test_mod.py > python -m unittest -v\n")
        for requested in ((actual_test,), (actual_test, RED_TEST)):
            with self.subTest(requested=requested):
                current_red = capture(1, "count=2", *requested)
                self.assertIn(f"{shown(actual_test)}\n{shown(RED_TEST)} ... FAIL", current_red)
                red_log = red_header + current_red
                green_log = green_header + capture(0, "count=1", *requested)
                self.fx.write_pkg("red.log", red_log)
                self.fx.write_pkg("green.log", green_log)
                self.fx.write_replay("red", self.fx.bind_run(red_log, "replay-red"))
                self.fx.write_replay("green", self.fx.bind_run(green_log, "replay-green"))
                self.fx.save()
                options = ("--tests", *requested, "--expect-red", actual_test + "=count=2")
                exit_code, data = self.fx.check("pre-publish", *options)
                self.assertEqual(exit_code, 0, data)
        complete = capture(0, "count=1", actual_test, RED_TEST)
        options = ("--tests", actual_test, RED_TEST, "--expect-red", actual_test + "=count=2")
        damaged = complete.replace(f"{shown(RED_TEST)} ... ok\n", "", 1)
        self.fx.write_pkg("green.log", green_header + damaged)
        self.assertFails("TEST_RUN_AMBIGUOUS", *options, phase="pre-publish")
        self.fx.write_pkg("green.log", green_header + complete)
        red_output = capture(1, "count=2", actual_test, description_suffix=" ... ok")
        self.assertIn(f"FAIL: {shown(actual_test)}\n{shown(RED_TEST)} ... ok\n", red_output)
        self.fx.write_pkg("red.log", red_header + red_output)
        self.fx.write_replay("red", self.fx.bind_run(red_header + red_output, "replay-red"))
        data = self.assertFails("TEST_NOT_RUN", *options, phase="pre-publish")
        self.assertEqual({row["check"] for row in data["checks"] if row["code"] == "TEST_NOT_RUN"},
                         {"red", "verifier_red"})

    def test_cr020_shared_overlays_follow_support_addition_and_retirement(self):
        generator = self.load_generator()
        skills = ("code-review", "audit-memory", "education-example")
        shared = {
            "model-routing/select_review_model.py": "# Routing\n",
            "memory/validate_memory.py": "# Memory\n",
            "education/contracts.json": "{}\n",
            "education/evidence.json": "{}\n",
            "education/adapters.json": "{}\n",
        }
        source_root = "agent-plugins/skills"
        shared_root = "agent-plugins/shared"
        support = "plugins/consumer/support"
        docs = {"agent-plugins/marketplace-layout.json": json.dumps({"consumer": {"skills": ["consumer"]},
                                                                   "tool": {"skills": list(skills)}})}
        for skill in ("consumer", *skills):
            docs[f"{source_root}/{skill}/SKILL.md"] = f"---\nname: {skill}\ndescription: Example\n---\n\n# Skill\n"
        docs.update({f"{shared_root}/{path}": content for path, content in shared.items()})
        note = "consumer/references/link.md"
        roots = (source_root, "claude/skills", "codex/skills", "plugins/consumer/skills")
        no_links = {f"{root}/{note}": "# No links\n" for root in roots}
        self.fx = Fixture(self.fx.root / "shared-overlays", docs | no_links)

        for root in roots:
            relative = "../../../support" if root.startswith("plugins/") else "../.."
            self.fx.write(f"{root}/{note}", "".join(f"[{skill}]({relative}/{skill}/SKILL.md)\n" for skill in skills))
        for skill in skills:
            self.fx.write(f"{support}/{skill}/SKILL.md", docs[f"{source_root}/{skill}/SKILL.md"])
        expected = {
            f"{support}/code-review/scripts/select_review_model.py",
            f"{support}/audit-memory/scripts/validate_memory.py",
            *(f"{support}/education-example/references/education/{name}.json"
              for name in ("contracts", "evidence", "adapters")),
        }
        self.fx.record_head(self.fx.commit("add support skills without their overlays"))
        with self.subTest("missing overlays"):
            data = self.assertFails("GENERATED_COPY_MISSING", phase="pre-publish")
            for path in expected:
                self.assertIn(path, json.dumps(data["checks"]))

        for skill in skills:
            source = generator.read_source_skill(self.fx.repo / source_root / skill)
            generator.copy_shared_resource_overlays(source, self.fx.repo / shared_root, self.fx.repo,
                                                    self.fx.repo / support / skill)
        self.assertTrue(all((self.fx.repo / path).is_file() for path in expected))
        self.fx.record_head(self.fx.commit("materialize shared overlays with the generator"))
        self.fx.save()
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 0, data)

        self.fx.base = self.fx.head
        self.fx.run["baseSha"] = self.fx.base
        self.fx.write("tests/test_mod.py", CONTROL_SOURCE + REGRESSION_SOURCE + "# New test patch\n")
        for path, content in no_links.items():
            self.fx.write(path, content)
        for skill in skills:
            (self.fx.repo / support / skill / "SKILL.md").unlink()
        self.fx.record_head(self.fx.commit("retire the support skills but leave all shared overlays"))
        self.fx.record_test_patch(self.fx.head, "tests/test_mod.py")
        with self.subTest("orphaned overlays"):
            data = self.assertFails("GENERATED_COPY_ORPHANED", phase="pre-publish")
            for path in expected:
                self.assertIn(path, json.dumps(data["checks"]))
        for path in expected:
            (self.fx.repo / path).unlink()
        self.fx.record_head(self.fx.commit("remove the orphaned overlays"))
        self.fx.save()
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 0, data)

    def test_cr021_both_clean_red_runs_reject_conflicting_tree_and_patch_digest(self):
        template = RED_OK.split(" > ", 1)[1]
        base_tree = self.fx.git("rev-parse", f"{self.fx.base}^{{tree}}").strip()
        candidate_tree = self.fx.git("rev-parse", f"{self.fx.head}^{{tree}}").strip()
        for metadata, error in ((f"tree={candidate_tree}", "RED_TREE_MISMATCH"),
                                ("test_only_patch_sha256=" + "a" * 64, "PATCH_HASH_MISMATCH"),
                                (f"tree={base_tree}", None), ("", None)):
            with self.subTest(metadata=metadata):
                red = f"HEAD={self.fx.base} {metadata} git_status= > {template}"
                self.fx.write_pkg("red.log", red)
                self.fx.write_replay("red", self.fx.bind_run(red, "replay-red"))
                if error:
                    data = self.assertFails(error)
                    self.assertEqual({row["check"] for row in data["checks"] if row["code"] == error},
                                     {"red", "verifier_red"})
                else:
                    self.fx.save()
                    exit_code, data = self.fx.check()
                    self.assertEqual(exit_code, 0, data)

    def test_cr022_collector_module_documents_invocation_and_writes(self):
        doc = ast.get_docstring(ast.parse(COLLECTOR.read_text(encoding="utf-8")))
        for text in ("python -I", "--base-sha", "--candidate-sha", "--test",
                     "JSON to stdout", "temporary", "stderr"):
            with self.subTest(text=text):
                self.assertIn(text, doc)

    def captured_green(self, source, *tests):
        self.fx.write("tests/test_mod.py", source)
        env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
        result = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", *tests],
                                cwd=self.fx.repo, env=env, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.fx.write_pkg("green.log", f"HEAD={self.fx.head} git_status= > python -m unittest -v\n"
                                      f"{result.stderr}exit={result.returncode}\n")
        return result.stderr

    def test_cr023_setup_dashes_do_not_close_unittest_result_collection(self):
        for diagnostic in ("-" * 24 + " fixture initialized", "-" * 70, "=" * 70):
            with self.subTest(diagnostic=diagnostic):
                source = f'''import sys
import unittest

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        print({diagnostic!r}, file=sys.stderr)

    def test_new_case(self):
        pass
'''
                observed = self.captured_green(source, RED_TEST)
                self.assertIn(f"{diagnostic}\n{shown(RED_TEST)} ... ok", observed)
                exit_code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
                self.assertEqual(exit_code, 0, data)

    def test_cr024_expected_failures_and_subtests_count_as_top_level_executions(self):
        source = f'''import unittest

class T(unittest.TestCase):
    def test_new_case(self):
        """{shown("test_mod.T.test_never_ran")}"""

    @unittest.expectedFailure
    def test_expected(self):
        """Known failing case."""
        self.fail("known assertion")

    def test_partial(self):
        """Two skipped subtests share one test invocation."""
        for i in range(2):
            with self.subTest(i=i):
                self.skipTest("fixture skip")
'''
        for siblings in (("test_expected",), ("test_partial",), ("test_expected", "test_partial")):
            with self.subTest(siblings=siblings):
                observed = self.captured_green(source, RED_TEST, *(f"test_mod.T.{name}" for name in siblings))
                self.assertIn(f"Ran {1 + len(siblings)} tests", observed)
                exit_code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
                self.assertEqual(exit_code, 0, data)
                self.assertTrue(any(row["check"] == "green" and row["status"] == "pass" for row in data["checks"]))

    def overlay_inputs(self):
        resolver = "# Shared resolver\n"
        return {
            "agent-plugins/skills/code-review/SKILL.md": "---\nname: code-review\ndescription: Code review.\n---\n",
            SHARED_RESOLVER: resolver,
            "agent-plugins/marketplace-layout.json": json.dumps(
                {"agent-plugins": {"skills": ["code-review"], "description": "Review"}}),
            **{f"{root}/scripts/select_review_model.py": resolver for root in CODE_REVIEW_ROOTS},
        }

    def test_cr025_canonical_files_cannot_compete_with_shared_overlay_destinations(self):
        inputs = self.overlay_inputs()
        self.fx = Fixture(self.fx.root / "overlay-collision", inputs)
        clean_head = self.fx.head
        generator = self.load_generator()
        source = generator.read_source_skill(self.fx.repo / "agent-plugins/skills/code-review")
        generator.copy_shared_resource_overlays(source, self.fx.repo / "agent-plugins/shared", self.fx.repo,
                                                self.fx.root / "clean-control")
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 0, data)
        for relative, content in (("scripts/select_review_model.py", inputs[SHARED_RESOLVER]),
                                  ("scripts/select_review_model.py", "# Different bytes\n"),
                                  ("scripts/select_review_model.py/nested.txt", "Directory collision\n")):
            with self.subTest(path=relative, content=content):
                self.fx.git("checkout", "--detach", clean_head)
                self.fx.write(f"agent-plugins/skills/code-review/{relative}", content)
                self.fx.record_head(self.fx.commit("add canonical resource at a reserved overlay target"))
                data = self.assertFails("GENERATED_LAYOUT_INVALID", phase="pre-publish")
                self.assertIn("canonical path conflicts with shared overlay destination", json.dumps(data["checks"]))
                with self.assertRaisesRegex(generator.GenerationError, "remove redundant canonical"):
                    generator.copy_shared_resource_overlays(source, self.fx.repo / "agent-plugins/shared",
                                                            self.fx.repo, self.fx.root / "collision")

    def test_cr026_missing_manifest_is_only_allowed_with_the_legacy_generator(self):
        files = self.overlay_inputs()
        manifest = (REPO_ROOT / OVERLAY_MANIFEST).read_text(encoding="utf-8")
        manifests = [OVERLAY_MANIFEST, *(f"{root}/references/shared-resource-overlays.json" for root in CODE_REVIEW_ROOTS)]
        legacy = self.fx.root
        for modern_base in (False, True):
            with self.subTest(modern_base=modern_base):
                modern_files = dict.fromkeys(manifests, manifest)
                modern_files["scripts/generate_skill_wrappers.py"] = f"OVERLAY_RULES_PATH = {OVERLAY_MANIFEST!r}\n"
                self.fx = Fixture(legacy / f"overlay-manifest-{modern_base}", files | (modern_files if modern_base else {}))
                exit_code, data = self.fx.check("pre-publish")
                self.assertEqual(exit_code, 0, data)
                if modern_base:
                    for path in manifests:
                        (self.fx.repo / path).unlink()
                else:
                    self.fx.write("scripts/generate_skill_wrappers.py", modern_files["scripts/generate_skill_wrappers.py"])
                self.fx.record_head(self.fx.commit("use a manifest-dependent generator without its manifest"))
                data = self.assertFails("GENERATED_LAYOUT_INVALID", phase="pre-publish")
                self.assertIn("required shared overlay manifest is missing", json.dumps(data["checks"]))
                generation = subprocess.run(
                    [sys.executable, str(GENERATOR), "--repo-root", str(self.fx.repo), "--check"],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(generation.returncode, 1, generation.stdout + generation.stderr)
                self.assertIn("required shared overlay manifest is missing", generation.stderr)
                for path in manifests:
                    self.fx.write(path, manifest)
                self.fx.record_head(self.fx.commit("restore the overlay manifest and its copies"))
                self.fx.save()
                exit_code, data = self.fx.check("pre-publish")
                self.assertEqual(exit_code, 0, data)

    def generate_overlay_project(self, repo, target, *, second_plugin=False):
        initial = self.overlay_inputs()
        files = {path: initial[path] for path in ("agent-plugins/skills/code-review/SKILL.md",
                                                  SHARED_RESOLVER, "agent-plugins/marketplace-layout.json")}
        if second_plugin:
            layout_path = "agent-plugins/marketplace-layout.json"
            layout = json.loads(files[layout_path])
            layout["retired"] = {"skills": ["old-tool"], "description": "Retired package"}
            files[layout_path] = json.dumps(layout)
            files["agent-plugins/skills/old-tool/SKILL.md"] = (
                "---\nname: old-tool\ndescription: Old tool.\n---\n"
            )
        for path in ("LICENSE", "THIRD_PARTY_NOTICES.md"):
            files[path] = "Fixture\n"
        for client in ("claude", "codex"):
            files[f".{client}-plugin/plugin.json"] = json.dumps({"name": "tool", "version": "1.0.0"})
        files[OVERLAY_MANIFEST] = json.dumps(
            [{"skills": ["code-review"], "files": {"model-routing/select_review_model.py": target}}])
        for filename in ("hooks.json", "codex.json", "release_notice.py"):
            path = f"agent-plugins/hooks/{filename}"
            files[path] = (REPO_ROOT / path).read_text(encoding="utf-8")
        for path, content in files.items():
            file = repo / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content, encoding="utf-8")
        args = [sys.executable, str(GENERATOR), "--repo-root", str(repo), "--quiet"]
        result = subprocess.run([*args, "--no-version-bump"], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return args

    def test_cr027_generator_uses_the_manifest_of_each_explicit_repo_root(self):
        roots = self.fx.root
        for name in ("local_resolver", "different_resolver"):
            with self.subTest(target=name):
                repo = roots / name
                target = f"scripts/{name}.py"
                cmd = self.generate_overlay_project(repo, target)
                for root in CODE_REVIEW_ROOTS:
                    path = repo / root
                    self.assertTrue((path / target).is_file(), path / target)
                    self.assertFalse((path / "scripts/select_review_model.py").exists())
                result = subprocess.run([*cmd, "--check", "--clean", "--strict-links"],
                                        capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_cr028_diagnostics_can_resemble_unittest_trailer_lines(self):
        messages = (
            "=" * 70 + "\nERROR: service state reported by setUpClass",
            "-" * 70 + "\nRan 9 tests in 0.000s",
            "-" * 70 + "\nRan 9 tests in 0.000s\nOK",
        )
        for diagnostic in messages:
            with self.subTest(diagnostic=diagnostic):
                source = f'''import sys
import unittest

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        print({diagnostic!r}, file=sys.stderr)

    def test_new_case(self):
        """{shown("test_mod.T.test_never_ran")}"""
'''
                observed = self.captured_green(source, RED_TEST)
                self.assertIn(f"{diagnostic}\n{shown(RED_TEST)}", observed)
                self.assertIn("Ran 1 test", observed)
                exit_code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
                self.assertEqual(exit_code, 0, data)

        diagnostic = "=" * 70 + "\nERROR: service state reported by setUpClass\n" + "-" * 70
        source = f'''import sys
import unittest

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        print({diagnostic!r}, file=sys.stderr)

    def test_new_case(self):
        self.fail("count=2")
'''
        self.fx.write("tests/test_mod.py", source)
        env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
        result = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", RED_TEST],
                                cwd=self.fx.repo, env=env, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 1, result.stderr)
        red_header = RED_OK.split("\n", 1)[0].format(base=self.fx.base, patch=self.fx.test_patch_sha)
        self.fx.write_pkg("red.log", f"{red_header}\n{result.stderr}exit={result.returncode}\n")
        exit_code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
        self.assertEqual(exit_code, 0, data)

    def overlay_repair_inputs(self, root, *, second_plugin=False):
        built = root / "valid-dist"
        self.generate_overlay_project(built, "scripts/select_review_model.py", second_plugin=second_plugin)
        files = {path.relative_to(built).as_posix(): path.read_text(encoding="utf-8")
                 for path in built.rglob("*") if path.is_file()}
        files["scripts/generate_skill_wrappers.py"] = f"OVERLAY_RULES_PATH = {OVERLAY_MANIFEST!r}\n"
        return files

    def repair_overlay_baseline(self, root, files, conflicting_file, *, missing_marketplace_marker=False):
        redundant = "agent-plugins/skills/code-review/scripts/select_review_model.py"
        manifests = [OVERLAY_MANIFEST, *(f"{path}/references/shared-resource-overlays.json"
                                       for path in CODE_REVIEW_ROOTS)]
        self.fx = Fixture(root / f"repair-{conflicting_file}", files)
        for path in (CANONICAL, SHIPPED):
            (self.fx.repo / path).unlink()
        self.fx.write(".claude-plugin/plugin.json", files[".claude-plugin/plugin.json"])
        if conflicting_file:
            self.fx.write(redundant, files[SHARED_RESOLVER])
        else:
            for path in manifests:
                (self.fx.repo / path).unlink()
        marketplace = "plugins/.generated-marketplace"
        if missing_marketplace_marker:
            (self.fx.repo / marketplace).unlink()
        self.fx.base = self.fx.commit("record a defective generator baseline")
        self.fx.run["baseSha"] = self.fx.base
        if conflicting_file:
            (self.fx.repo / redundant).unlink()
        else:
            for path in manifests:
                self.fx.write(path, files[path])
        if missing_marketplace_marker:
            self.fx.write(marketplace, files[marketplace])
        self.fx.write("tests/test_mod.py", CONTROL_SOURCE + REGRESSION_SOURCE + "# Repair regression\n")
        self.fx.record_head(self.fx.commit("repair the generated layout"))
        self.fx.record_test_patch(self.fx.head, "tests/test_mod.py")
        self.fx.save()

    def test_cr029_valid_head_can_repair_a_broken_overlay_base(self):
        root = self.fx.root
        files = self.overlay_repair_inputs(root)
        for conflicting_file in (True, False):
            with self.subTest(conflicting_file=conflicting_file):
                self.repair_overlay_baseline(root, files, conflicting_file)
                exit_code, data = self.fx.check("pre-publish")
                self.assertEqual(exit_code, 0, data)

    def test_cr030_overlay_normalization_follows_the_source_filename(self):
        base_files = self.overlay_inputs()
        base_files[SHARED_RESOLVER] = "# Routing\r\n"
        for root in CODE_REVIEW_ROOTS:
            base_files[f"{root}/scripts/select_review_model.py"] = "# Routing\n"
        self.fx = Fixture(self.fx.root / "shared-text", base_files)
        generator = self.load_generator()
        source = generator.read_source_skill(self.fx.repo / "agent-plugins/skills/code-review")
        for target in ("scripts/resolver.data", "scripts/resolver"):
            with self.subTest(target=target):
                manifest = json.dumps([{"skills": ["code-review"],
                                        "files": {"model-routing/select_review_model.py": target}}])
                self.fx.write(OVERLAY_MANIFEST, manifest)
                for root in CODE_REVIEW_ROOTS:
                    self.fx.write(f"{root}/references/shared-resource-overlays.json", manifest)
                    old = self.fx.repo / root / "scripts/select_review_model.py"
                    if old.exists():
                        old.unlink()
                    generator.copy_shared_resource_overlays(source, self.fx.repo / "agent-plugins/shared",
                                                            self.fx.repo, self.fx.repo / root)
                    self.assertEqual((self.fx.repo / root / target).read_bytes(), b"# Routing\n")
                self.fx.record_head(self.fx.commit("ship normalized text to a renamed overlay target"))
                self.fx.save()
                exit_code, data = self.fx.check("pre-publish")
                self.assertEqual(exit_code, 0, data)
                for root in CODE_REVIEW_ROOTS:
                    (self.fx.repo / root / target).unlink()

    def test_cr031_ignored_children_cannot_hide_a_materialized_directory_collision(self):
        self.fx = Fixture(self.fx.root / "ignored-overlay-collision", self.overlay_inputs())
        self.fx.write("agent-plugins/skills/code-review/scripts/select_review_model.py/ignored.pyc", "Ignored\n")
        self.fx.record_head(self.fx.commit("materialize a reserved directory through an ignored child"))
        data = self.assertFails("GENERATED_LAYOUT_INVALID", phase="pre-publish")
        self.assertIn("canonical path conflicts with shared overlay destination", json.dumps(data["checks"]))

    def captured_red_assertion(self, assertion, setup_diagnostic=None):
        setup = ""
        if setup_diagnostic is not None:
            setup = f'''
    @classmethod
    def setUpClass(cls):
        print({setup_diagnostic!r}, file=sys.stderr)
'''
        source = f'''import sys
import unittest

class T(unittest.TestCase):{setup}
    def test_new_case(self):
        self.fail({assertion!r})
'''
        self.fx.write("tests/test_mod.py", source)
        env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
        result = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", RED_TEST],
                                cwd=self.fx.repo, env=env, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(f"AssertionError: {assertion}", result.stderr)
        header = RED_OK.split("\n", 1)[0].format(base=self.fx.base, patch=self.fx.test_patch_sha)
        text = f"{header}\n{result.stderr}exit={result.returncode}\n"
        self.fx.write_pkg("red.log", text)
        self.fx.write_replay("red", self.fx.bind_run(text, "replay-red"))
        self.fx.save()

    def test_cr032_multiline_assertion_metadata_is_not_a_wrapper_boundary(self):
        head = f"HEAD={self.fx.head}"
        header = f"{head} git_status= > python -m unittest -v"
        for line in ("exit=1", head, header, f"exit=1\n{header}"):
            with self.subTest(line=line):
                self.captured_red_assertion(f"count=2\n{line}")
                exit_code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
                self.assertEqual(exit_code, 0, data)
                passed = {row["check"] for row in data["checks"] if row["status"] == "pass"}
                self.assertTrue({"red", "verifier_red"} <= passed)

    def test_cr033_quoted_failure_block_cannot_replace_the_actual_failure_cause(self):
        self.captured_red_assertion("count=2")
        exit_code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
        self.assertEqual(exit_code, 0, data)
        self.captured_red_assertion("unrelated failed assertion")
        self.assertFails("RED_WRONG_CAUSE", "--tests", RED_TEST, phase="pre-publish")
        quoted = ("=" * 70 + f"\nFAIL: {shown(RED_TEST)}\n" + "-" * 70
                  + "\nTraceback (most recent call last):\nAssertionError: count=2")
        self.captured_red_assertion(f"unrelated failed assertion\n{quoted}")
        data = self.assertFails("TEST_RUN_AMBIGUOUS", "--tests", RED_TEST, phase="pre-publish")
        rejected = {row["check"] for row in data["checks"] if row["code"] == "TEST_RUN_AMBIGUOUS"}
        self.assertEqual(rejected, {"red", "verifier_red"})

    def test_cr034_base_repair_does_not_claim_unmanaged_wrappers_as_orphans(self):
        root = self.fx.root
        files = self.overlay_repair_inputs(root)
        for platform in ("claude", "codex"):
            files[f"{platform}/skills/manual-tool/SKILL.md"] = "# Hand-maintained skill\n"
            files[f"{platform}/skills/manual-tool/keep.txt"] = "Keep this file\n"
        self.repair_overlay_baseline(root, files, conflicting_file=True)
        actual = subprocess.run(
            [sys.executable, str(GENERATOR), "--repo-root", str(self.fx.repo), "--check", "--clean", "--strict-links"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(actual.returncode, 0, actual.stdout + actual.stderr)
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 0, data)

    def test_cr035_quoted_unittest_trailer_does_not_start_a_wrapper_run(self):
        trailer = "-" * 70 + "\nRan 1 test in 0.000s\n\nFAILED (failures=1)"
        nested_header = f"HEAD={self.fx.head} git_status= > python -m unittest -v"
        self.captured_red_assertion(f"count=2\n{trailer}\n{nested_header}")
        exit_code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
        self.assertEqual(exit_code, 0, data)
        passed = {row["check"] for row in data["checks"] if row["status"] == "pass"}
        self.assertTrue({"red", "verifier_red"} <= passed)

    def test_cr036_failure_shaped_setup_diagnostics_precede_real_results(self):
        diagnostic = ("=" * 70 + f"\nFAIL: {shown(RED_TEST)}\n" + "-" * 70
                      + "\nTraceback (most recent call last):\nAssertionError: setup diagnostic")
        self.captured_red_assertion("count=2", setup_diagnostic=diagnostic)
        exit_code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
        self.assertEqual(exit_code, 0, data)

    def test_cr037_marketplace_repair_checks_stale_outputs_without_prior_marker(self):
        root = self.fx.root
        files = self.overlay_repair_inputs(root)
        stale = "plugins/agent-plugins/support/retired/scripts/stale.py"
        files[stale] = "# Stale support\n"
        self.repair_overlay_baseline(root, files, conflicting_file=True, missing_marketplace_marker=True)
        data = self.assertFails("GENERATED_COPY_ORPHANED", phase="pre-publish")
        self.assertIn(stale, json.dumps(data["checks"]))
        (self.fx.repo / stale).unlink()
        self.fx.record_head(self.fx.commit("remove stale support while restoring marketplace ownership"))
        self.fx.save()
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 0, data)

    def test_cr038_stale_wrapper_marker_limit_counts_characters(self):
        root = self.fx.root
        original = self.overlay_repair_inputs(root)
        stale = "claude/skills/stale/SKILL.md"
        marker = "<!-- GENERATED BY generate_skill_wrappers.py; DO NOT EDIT MANUALLY. -->"
        for width, stale_generated in ((40_000, True), (65_537, False)):
            with self.subTest(width=width):
                files = original | {stale: "\u00e9" * width + "\n" + marker + "\n"}
                self.repair_overlay_baseline(root / f"marker-{width}", files, conflicting_file=True)
                result = subprocess.run(
                    [sys.executable, str(GENERATOR), "--repo-root", str(self.fx.repo), "--check", "--clean"],
                    capture_output=True, text=True, check=False,
                )
                self.assertEqual(result.returncode, int(stale_generated), result.stdout + result.stderr)
                if stale_generated:
                    data = self.assertFails("GENERATED_COPY_ORPHANED", phase="pre-publish")
                    self.assertIn(stale, json.dumps(data["checks"]))
                else:
                    exit_code, data = self.fx.check("pre-publish")
                    self.assertEqual(exit_code, 0, data)

    def unittest_argument_error_capture(self, head):
        args = ["-m", "unittest", "-v", "--not-a-valid-unittest-option"]
        unrelated = subprocess.run([sys.executable, "-B", *args], cwd=self.fx.repo,
                                   capture_output=True, text=True, check=False)
        self.assertEqual(unrelated.returncode, 2, unrelated.stderr)
        self.assertIn("unrecognized arguments", unrelated.stderr)
        return (f"HEAD={head} git_status= > python {' '.join(args)}\n"
                f"{unrelated.stderr}exit={unrelated.returncode}\n")

    def test_cr039_a_red_run_cannot_borrow_the_next_invocations_exit(self):
        self.captured_red_assertion("count=2")
        red = (self.fx.pkg / "red.log").read_text(encoding="utf-8")
        self.assertTrue(red.endswith("exit=1\n"), red)
        next_run = self.unittest_argument_error_capture(self.fx.head)
        for recorded_exit in (True, False):
            with self.subTest(recorded_exit=recorded_exit):
                text = (red if recorded_exit else red.removesuffix("exit=1\n")) + next_run
                self.fx.write_pkg("red.log", text)
                self.fx.write_replay("red", self.fx.bind_run(text, "replay-red"))
                self.fx.save()
                code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
                rows = [row for row in data["checks"] if row["check"] in ("red", "verifier_red")]
                self.assertEqual({row["check"] for row in rows}, {"red", "verifier_red"})
                self.assertEqual(code, int(not recorded_exit), rows)
                if recorded_exit:
                    self.assertTrue(all(row["status"] == "pass" and row["detail"].endswith("exit 1")
                                        for row in rows), rows)
                else:
                    self.assertEqual({row["code"] for row in rows}, {"RED_EXIT_MISSING"}, rows)

    def test_cr040_quoted_wrapper_exit_and_header_inside_real_traceback(self):
        for status, exit_code in (("OK", 0), ("FAILED (failures=1)", 1)):
            with self.subTest(status=status):
                quoted = "-" * 70 + f"\nRan 1 test in 0.000s\n\n{status}\nexit={exit_code}"
                nested = f"HEAD={self.fx.head} git_status= > python -m unittest -v"
                self.captured_red_assertion(f"count=2\n{quoted}\n{nested}\nremaining diagnostic")
                code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
                self.assertEqual(code, 0, data)
                rows = [row for row in data["checks"] if row["check"] in ("red", "verifier_red")]
                self.assertEqual({row["check"] for row in rows}, {"red", "verifier_red"})
                self.assertTrue(all(row["status"] == "pass" and row["detail"].endswith("exit 1")
                                    for row in rows), rows)

    def assert_repaired_marketplace_output(self, stale):
        check = [sys.executable, str(GENERATOR), "--repo-root", str(self.fx.repo),
                 "--check", "--clean", "--strict-links"]
        dirty = subprocess.run(check, capture_output=True, text=True, check=False)
        self.assertEqual(dirty.returncode, 1, dirty.stdout + dirty.stderr)
        self.assertIn("OUTDATED", dirty.stdout + dirty.stderr)
        data = self.assertFails("GENERATED_COPY_ORPHANED", phase="pre-publish")
        self.assertTrue(any(row["code"] == "GENERATED_COPY_ORPHANED" and stale in row["detail"]
                            for row in data["checks"]), data)
        (self.fx.repo / stale).unlink()
        self.fx.record_head(self.fx.commit("remove the marketplace output outside the layout"))
        self.fx.save()
        clean = subprocess.run(check, capture_output=True, text=True, check=False)
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
        code, data = self.fx.check("pre-publish")
        self.assertEqual(code, 0, data)

    def test_cr041_repair_rejects_new_marketplace_output_without_a_source(self):
        root = self.fx.root
        self.repair_overlay_baseline(root, self.overlay_repair_inputs(root), conflicting_file=True)
        stale = "plugins/agent-plugins/support/no-source/scripts/unknown.py"
        self.assertEqual(self.fx.git("ls-tree", "-r", "--name-only", self.fx.base, "--", stale), "")
        self.fx.write(stale, "# Unsupported marketplace file\n")
        self.fx.record_head(self.fx.commit("add output without a canonical source"))
        self.fx.save()
        self.assert_repaired_marketplace_output(stale)

    def test_cr042_repair_rejects_stale_marketplace_package_metadata(self):
        root = self.fx.root
        files = self.overlay_repair_inputs(root)
        stale = "plugins/retired/LICENSE"
        files[stale] = files["plugins/agent-plugins/LICENSE"]
        self.repair_overlay_baseline(root, files, conflicting_file=True)
        self.assertEqual(self.fx.git("ls-tree", "-r", "--name-only", self.fx.head, "--", "plugins/retired"),
                         stale + "\n")
        self.assert_repaired_marketplace_output(stale)

    def test_cr043_repair_requires_metadata_for_active_marketplace_packages(self):
        root = self.fx.root
        files = self.overlay_repair_inputs(root)
        self.repair_overlay_baseline(root, files, conflicting_file=True)
        license_path = "plugins/agent-plugins/LICENSE"
        (self.fx.repo / license_path).unlink()
        self.fx.record_head(self.fx.commit("remove the active package license"))
        self.fx.save()
        check = [sys.executable, str(GENERATOR), "--repo-root", str(self.fx.repo),
                 "--check", "--clean", "--strict-links"]
        missing = subprocess.run(check, capture_output=True, text=True, check=False)
        self.assertEqual(missing.returncode, 1, missing.stdout + missing.stderr)
        self.assertIn("OUTDATED", missing.stdout + missing.stderr)
        data = self.assertFails("GENERATED_COPY_MISSING", phase="pre-publish")
        self.assertTrue(any(row["code"] == "GENERATED_COPY_MISSING" and license_path in row["detail"]
                            for row in data["checks"]), data)
        self.fx.write(license_path, files[license_path])
        self.fx.record_head(self.fx.commit("restore the active package license"))
        self.fx.save()
        clean = subprocess.run(check, capture_output=True, text=True, check=False)
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
        code, data = self.fx.check("pre-publish")
        self.assertEqual(code, 0, data)

    def test_cr044_quoted_result_after_a_quoted_wrapper_header_does_not_split_traceback(self):
        nested = f"HEAD={self.fx.head} git_status= > python -m unittest -v"
        shown_result = f"{shown(CONTROL_TEST)} ... ok"
        fake_tail = "-" * 70 + "\nRan 1 test in 0.000s\n\nOK\nexit=0\n"
        for prefix in ("", fake_tail):
            with self.subTest(prefix=prefix):
                self.captured_red_assertion(f"count=2\n{prefix}{nested}\n{shown_result}")
                code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
                self.assertEqual(code, 0, data)
                rows = [row for row in data["checks"] if row["check"] in ("red", "verifier_red")]
                self.assertEqual({row["check"] for row in rows}, {"red", "verifier_red"})
                self.assertTrue(all(row["status"] == "pass" and row["detail"].endswith("exit 1")
                                    for row in rows), rows)

    def test_cr045_an_argparse_failure_cannot_borrow_the_next_invocations_tests(self):
        self.captured_red_assertion("count=2")
        base_red = (self.fx.pkg / "red.log").read_text(encoding="utf-8")
        base_error = self.unittest_argument_error_capture(self.fx.base)
        later_red = base_red.replace(f"HEAD={self.fx.base}", f"HEAD={self.fx.head}", 1)
        for text, expected in ((base_red, 0), (base_error, 1), (base_error + later_red, 1)):
            with self.subTest(expected=expected, captures=text.count("HEAD=")):
                self.fx.write_pkg("red.log", text)
                self.fx.write_replay("red", self.fx.bind_run(text, "replay-red"))
                self.fx.save()
                code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
                rows = [row for row in data["checks"] if row["check"] in ("red", "verifier_red")]
                self.assertEqual({row["check"] for row in rows}, {"red", "verifier_red"})
                self.assertEqual(code, expected, rows)
                if expected:
                    for role in ("red", "verifier_red"):
                        self.assertTrue({"TEST_NOT_RUN", "RED_NOT_RED"} <=
                                        {row["code"] for row in rows if row["check"] == role}, rows)

    def verify_marketplace_generator(self, exit_code, *, write=False):
        cmd = [sys.executable, str(GENERATOR), "--repo-root", str(self.fx.repo), "--clean", "--strict-links"]
        cmd.append("--no-version-bump" if write else "--check")
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, exit_code, result.stdout + result.stderr)
        if exit_code:
            self.assertIn("OUTDATED", result.stdout + result.stderr)

    def test_cr046_marketplace_package_legal_files_match_their_sources(self):
        root = self.fx.root
        files = self.overlay_repair_inputs(root)
        self.repair_overlay_baseline(root, files, conflicting_file=True)
        license_path = "plugins/agent-plugins/LICENSE"
        self.fx.write(license_path, "Incorrect copy\n")
        self.fx.record_head(self.fx.commit("alter the generated license"))
        self.fx.save()
        self.verify_marketplace_generator(1)
        data = self.assertFails("GENERATED_COPY_DIFFERS", phase="pre-publish")
        self.assertTrue(any(row["code"] == "GENERATED_COPY_DIFFERS" and license_path in row["detail"]
                            for row in data["checks"]), data)
        self.fx.write(license_path, files[license_path])
        self.fx.record_head(self.fx.commit("restore the exact generated license"))
        self.fx.save()
        self.verify_marketplace_generator(0)
        code, data = self.fx.check("pre-publish")
        self.assertEqual(code, 0, data)

    def test_cr047_marketplace_metadata_is_required_even_without_the_marker(self):
        root = self.fx.root
        files = self.overlay_repair_inputs(root)
        self.repair_overlay_baseline(root, files, conflicting_file=True, missing_marketplace_marker=True)
        required = ("plugins/.generated-marketplace", "plugins/agent-plugins/LICENSE")
        for path in required:
            (self.fx.repo / path).unlink()
        self.fx.record_head(self.fx.commit("repair overlays but omit marketplace output"))
        self.fx.save()
        self.verify_marketplace_generator(1)
        data = self.assertFails("GENERATED_COPY_MISSING", phase="pre-publish")
        for path in required:
            self.assertTrue(any(row["code"] == "GENERATED_COPY_MISSING" and path in row["detail"]
                                for row in data["checks"]), data)
            self.fx.write(path, files[path])
        self.fx.record_head(self.fx.commit("restore both required marketplace files"))
        self.fx.save()
        self.verify_marketplace_generator(0)
        code, data = self.fx.check("pre-publish")
        self.assertEqual(code, 0, data)

    def test_cr048_generated_marketplace_retirement_is_a_complete_removal(self):
        root = self.fx.root
        files = self.overlay_repair_inputs(root, second_plugin=True)
        self.repair_overlay_baseline(root, files, conflicting_file=True)
        layout_path = "agent-plugins/marketplace-layout.json"
        layout = json.loads(files[layout_path])
        del layout["retired"]
        self.fx.write(layout_path, json.dumps(layout))
        skill = self.fx.repo / "agent-plugins/skills/old-tool"
        (skill / "SKILL.md").unlink()
        skill.rmdir()
        self.verify_marketplace_generator(0, write=True)
        self.fx.record_head(self.fx.commit("retire a complete generated marketplace package"))
        self.fx.save()
        self.verify_marketplace_generator(0)
        self.assertEqual(self.fx.git("ls-tree", "-r", "--name-only", self.fx.head, "--", "plugins/retired"), "")
        code, data = self.fx.check("pre-publish")
        self.assertEqual(code, 0, data)
        active = "plugins/agent-plugins/hooks/hooks.json"
        (self.fx.repo / active).unlink()
        self.fx.record_head(self.fx.commit("remove a required hook from an active package"))
        self.fx.save()
        self.verify_marketplace_generator(1)
        data = self.assertFails("GENERATED_COPY_MISSING", phase="pre-publish")
        self.assertTrue(any(row["code"] == "GENERATED_COPY_MISSING" and active in row["detail"]
                            for row in data["checks"]), data)

    def unittest_launcher_capture(self, header, source):
        self.fx.write("unittest.py", source)
        launch = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", RED_TEST], cwd=self.fx.repo,
                                capture_output=True, text=True, check=False)
        self.assertEqual(launch.returncode, 1, launch.stderr)
        self.assertNotIn("Ran ", launch.stderr)
        return f"{header}\n{launch.stderr}", launch.returncode

    def test_cr049_an_import_failure_cannot_borrow_the_next_invocations_tests(self):
        self.captured_red_assertion("count=2")
        base_red = (self.fx.pkg / "red.log").read_text(encoding="utf-8")
        header = base_red.split("\n", 1)[0]
        base_error, launch_exit = self.unittest_launcher_capture(
            header, "import review_fixture_dependency_that_does_not_exist\n"
        )
        self.assertIn("ModuleNotFoundError", base_error)
        next_red = base_red.replace(f"HEAD={self.fx.base}", f"HEAD={self.fx.head}", 1)
        cases = ((base_red, 0), (base_error, 1), (base_error + next_red, 1),
                 (f"{base_error}exit={launch_exit}\n{next_red}", 1))
        for text, expected in cases:
            with self.subTest(expected=expected, captures=text.count("HEAD="), exits=text.count("exit=")):
                self.fx.write_pkg("red.log", text)
                self.fx.write_replay("red", self.fx.bind_run(text, "replay-red"))
                self.fx.save()
                code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
                rows = [row for row in data["checks"] if row["check"] in ("red", "verifier_red")]
                self.assertEqual({row["check"] for row in rows}, {"red", "verifier_red"})
                self.assertEqual(code, expected, rows)
                if expected:
                    for role in ("red", "verifier_red"):
                        self.assertTrue({"TEST_NOT_RUN", "RED_NOT_RED"} <=
                                        {row["code"] for row in rows if row["check"] == role}, rows)

    def test_cr050_setup_diagnostics_can_quote_a_complete_run_header(self):
        header = f"HEAD={self.fx.head} git_status= > python -m unittest -v"
        for diagnostic in (f"example: {header}", header, f"exit=0\n{header}"):
            with self.subTest(diagnostic=diagnostic):
                self.captured_red_assertion("count=2", setup_diagnostic=diagnostic)
                code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
                self.assertEqual(code, 0, data)
                rows = [row for row in data["checks"] if row["check"] in ("red", "verifier_red")]
                self.assertEqual({row["check"] for row in rows}, {"red", "verifier_red"})
                self.assertTrue(all(row["status"] == "pass" and row["detail"].endswith("exit 1")
                                    for row in rows), rows)

    def test_cr051_repeated_marketplace_skill_ownership_is_rejected(self):
        root = self.fx.root
        files = self.overlay_repair_inputs(root)
        self.repair_overlay_baseline(root, files, conflicting_file=True)
        layout_path = "agent-plugins/marketplace-layout.json"
        layout = json.loads(files[layout_path])
        layout["agent-plugins"]["skills"].append("code-review")
        self.fx.write(layout_path, json.dumps(layout))
        self.fx.record_head(self.fx.commit("repeat the same skill in its marketplace group"))
        self.fx.save()
        check = [sys.executable, str(GENERATOR), "--repo-root", str(self.fx.repo),
                 "--check", "--clean", "--strict-links"]
        strict = subprocess.run(check, capture_output=True, text=True, check=False)
        self.assertEqual(strict.returncode, 1, strict.stdout + strict.stderr)
        self.assertIn("unknown or repeated public skill 'code-review'", strict.stdout + strict.stderr)
        data = self.assertFails("GENERATED_LAYOUT_INVALID", phase="pre-publish")
        self.assertTrue(any(row["code"] == "GENERATED_LAYOUT_INVALID"
                            and "repeated public skill 'code-review'" in row["detail"] for row in data["checks"]), data)
        self.fx.write(layout_path, files[layout_path])
        self.fx.record_head(self.fx.commit("retain one owner for the canonical skill"))
        self.fx.save()
        self.verify_marketplace_generator(0)
        code, data = self.fx.check("pre-publish")
        self.assertEqual(code, 0, data)

    def test_cr052_launcher_tracebacks_allow_prefixes_and_arbitrary_exception_classes(self):
        self.captured_red_assertion("count=2")
        base_red = (self.fx.pkg / "red.log").read_text(encoding="utf-8")
        header = base_red.split("\n", 1)[0]
        next_red = base_red.replace(f"HEAD={self.fx.base}", f"HEAD={self.fx.head}", 1)
        launchers = (
            ("raise Exception\n", "\nException\n"),
            ("import sys\nprint('startup diagnostic', file=sys.stderr)\nraise ImportError('unavailable')\n",
             "startup diagnostic\nTraceback"),
        )
        if sys.version_info >= (3, 11):
            launchers += (("raise ExceptionGroup('startup failures', [ImportError('unavailable')])\n",
                           "Exception Group Traceback"),)
        for source, diagnostic in launchers:
            base_error, launch_exit = self.unittest_launcher_capture(header, source)
            self.assertIn(diagnostic, base_error)
            for recorded_exit in (False, True):
                with self.subTest(diagnostic=diagnostic, recorded_exit=recorded_exit):
                    marker = f"exit={launch_exit}\n" if recorded_exit else ""
                    text = f"{base_error}{marker}{next_red}"
                    self.fx.write_pkg("red.log", text)
                    self.fx.write_replay("red", self.fx.bind_run(text, "replay-red"))
                    self.fx.save()
                    data = self.assertFails("TEST_NOT_RUN", "--tests", RED_TEST, phase="pre-publish")
                    for role in ("red", "verifier_red"):
                        codes = {row["code"] for row in data["checks"] if row["check"] == role}
                        self.assertTrue({"TEST_NOT_RUN", "RED_NOT_RED"} <= codes, data)
                        self.assertEqual("RED_EXIT_MISSING" in codes, not recorded_exit, data)
        self.fx.write_pkg("red.log", base_red)
        self.fx.write_replay("red", self.fx.bind_run(base_red, "replay-red"))
        self.fx.save()
        code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
        self.assertEqual(code, 0, data)

    def test_cr053_child_launcher_diagnostics_do_not_split_a_running_suite(self):
        child = self.fx.root / "child-launcher"
        child.mkdir()
        (child / "unittest.py").write_text("raise ImportError('child startup failed')\n", encoding="utf-8")
        launch = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v"], cwd=child,
                                capture_output=True, text=True, check=False)
        self.assertEqual(launch.returncode, 1, launch.stderr)
        self.assertIn("ImportError: child startup failed", launch.stderr)
        quoted = f"HEAD={self.fx.head} git_status= > python -m unittest -v"
        control_id = "test_mod.LeadingControl.test_control_case"
        red_header = RED_OK.split("\n", 1)[0].format(base=self.fx.base, patch=self.fx.test_patch_sha)
        for diagnostic in (launch.stderr, quoted, f"{launch.stderr}example: {quoted}", f"{launch.stderr}{quoted}"):
            with self.subTest(diagnostic=diagnostic):
                source = f'''import sys
import unittest

class LeadingControl(unittest.TestCase):
    def test_control_case(self):
        pass

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        print({diagnostic!r}, file=sys.stderr)

    def test_new_case(self):
        self.fail("count=2")
'''
                self.fx.write("tests/test_mod.py", source)
                env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
                run = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", control_id, RED_TEST],
                                     cwd=self.fx.repo, env=env, capture_output=True, text=True, check=False)
                self.assertEqual(run.returncode, 1, run.stderr)
                control = f"{shown(control_id)} ... ok"
                self.assertIn(f"{control}\n{diagnostic}", run.stderr)
                self.assertIn(f"{shown(RED_TEST)} ... FAIL", run.stderr)
                text = f"{red_header}\n{run.stderr}exit={run.returncode}\n"
                self.fx.write_pkg("red.log", text)
                self.fx.write_replay("red", self.fx.bind_run(text, "replay-red"))
                self.fx.save()
                code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
                self.assertEqual(code, 0, data)
                rows = [row for row in data["checks"] if row["check"] in ("red", "verifier_red")]
                self.assertEqual({row["check"] for row in rows}, {"red", "verifier_red"})
                self.assertTrue(all(row["status"] == "pass" and row["detail"].endswith("exit 1")
                                    for row in rows), rows)

    def test_cr054_test_shaped_exception_text_cannot_adopt_a_later_run(self):
        self.captured_red_assertion("count=2")
        base_red = (self.fx.pkg / "red.log").read_text(encoding="utf-8")
        header = base_red.split("\n", 1)[0]
        next_red = base_red.replace(f"HEAD={self.fx.base}", f"HEAD={self.fx.head}", 1)
        result_row = shown("probe.T.test_not_selected")
        for row in (result_row, result_row + " ... ok"):
            message = f"launcher failed before running tests\n{row}"
            base_error, launch_exit = self.unittest_launcher_capture(header, f"raise RuntimeError({message!r})\n")
            self.assertIn(f"RuntimeError: {message}\n", base_error)
            for recorded_exit in (False, True):
                with self.subTest(row=row, recorded_exit=recorded_exit):
                    marker = f"exit={launch_exit}\n" if recorded_exit else ""
                    text = f"{base_error}{marker}{next_red}"
                    self.fx.write_pkg("red.log", text)
                    self.fx.write_replay("red", self.fx.bind_run(text, "replay-red"))
                    self.fx.save()
                    data = self.assertFails("TEST_NOT_RUN", "--tests", RED_TEST, phase="pre-publish")
                    for role in ("red", "verifier_red"):
                        codes = {entry["code"] for entry in data["checks"] if entry["check"] == role}
                        self.assertTrue({"TEST_NOT_RUN", "RED_NOT_RED"} <= codes, data)
                        self.assertEqual("RED_EXIT_MISSING" in codes, not recorded_exit, data)
        self.fx.write_pkg("red.log", base_red)
        self.fx.write_replay("red", self.fx.bind_run(base_red, "replay-red"))
        self.fx.save()
        code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
        self.assertEqual(code, 0, data)

    def assert_launcher_run_does_not_inherit_results(self, source, expected_output):
        self.captured_red_assertion("count=2")
        base_red = (self.fx.pkg / "red.log").read_text(encoding="utf-8")
        header = base_red.split("\n", 1)[0]
        base_error, launch_exit = self.unittest_launcher_capture(header, source)
        self.assertIn(expected_output, base_error)
        next_red = base_red.replace(f"HEAD={self.fx.base}", f"HEAD={self.fx.head}", 1)
        for recorded_exit in (False, True):
            with self.subTest(diagnostic=expected_output, recorded_exit=recorded_exit):
                marker = f"exit={launch_exit}\n" if recorded_exit else ""
                text = f"{base_error}{marker}{next_red}"
                self.fx.write_pkg("red.log", text)
                self.fx.write_replay("red", self.fx.bind_run(text, "replay-red"))
                self.fx.save()
                data = self.assertFails("TEST_NOT_RUN", "--tests", RED_TEST, phase="pre-publish")
                for role in ("red", "verifier_red"):
                    codes = {entry["code"] for entry in data["checks"] if entry["check"] == role}
                    self.assertTrue({"TEST_NOT_RUN", "RED_NOT_RED"} <= codes, data)
                    self.assertEqual("RED_EXIT_MISSING" in codes, not recorded_exit, data)

    def test_cr055_startup_test_labels_do_not_mask_a_launcher_failure(self):
        root = self.fx.root
        for indentation in ("    ", ""):
            with self.subTest(indentation=indentation):
                self.fx = Fixture(root / f"startup-indent-{len(indentation)}")
                label = indentation + shown("probe.T.test_not_selected")
                source = f"import sys\nprint({label!r}, file=sys.stderr)\nraise ImportError('launch failed')\n"
                self.assert_launcher_run_does_not_inherit_results(source, f"\n{label}\nTraceback")

    def test_cr056_inner_exception_text_does_not_mask_the_outer_launcher_failure(self):
        label = shown("probe.T.test_not_selected") + " ... ok"
        message = f"missing dependency\n{label}"
        source = f'''def load_dependency():
    raise ImportError({message!r})

try:
    load_dependency()
except ImportError as error:
    raise RuntimeError("unittest could not start") from error
'''
        self.assert_launcher_run_does_not_inherit_results(
            source, f"ImportError: {message}\n\nThe above exception was the direct cause"
        )

    def test_cr057_buffered_stdout_preserves_the_later_run_boundary(self):
        root = self.fx.root
        extra_footer = "-" * 70 + "\nRan 9 tests in 0.000s\n\nFAILED (failures=9)"
        for label, diagnostic in (("silent", ""), ("ordinary", "buffered diagnostic"), ("footer", extra_footer)):
            with self.subTest(diagnostic=label):
                self.fx = Fixture(root / f"buffered-{label}")
                self.captured_red_assertion("count=2")
                base_red = (self.fx.pkg / "red.log").read_text(encoding="utf-8")
                header = base_red.split("\n", 1)[0]
                source = f'''import unittest

class T(unittest.TestCase):
    def test_new_case(self):
        if {diagnostic!r}:
            print({diagnostic!r})
        self.fail("count=2")
'''
                self.fx.write("tests/test_mod.py", source)
                env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
                env.pop("PYTHONUNBUFFERED", None)
                later = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", RED_TEST], cwd=self.fx.repo,
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, check=False)
                self.assertEqual(later.returncode, 1, later.stdout)
                self.assertIn("FAILED (failures=1)\n", later.stdout)
                if diagnostic:
                    self.assertIn(f"FAILED (failures=1)\n{diagnostic}\n", later.stdout)
                next_red = (f"HEAD={self.fx.head} git_status= > python -m unittest -v {RED_TEST}\n"
                            f"{later.stdout}exit={later.returncode}\n")
                base_source = (f"import sys\nprint({shown('probe.T.test_not_selected')!r}, file=sys.stderr)\n"
                               "raise ImportError('launch failed')\n")
                base_error, launch_exit = self.unittest_launcher_capture(header, base_source)
                for recorded_exit in (False, True):
                    with self.subTest(recorded_exit=recorded_exit):
                        marker = f"exit={launch_exit}\n" if recorded_exit else ""
                        text = f"{base_error}{marker}{next_red}"
                        self.fx.write_pkg("red.log", text)
                        self.fx.write_replay("red", self.fx.bind_run(text, "replay-red"))
                        self.fx.save()
                        data = self.assertFails("TEST_NOT_RUN", "--tests", RED_TEST, phase="pre-publish")
                        for role in ("red", "verifier_red"):
                            codes = {entry["code"] for entry in data["checks"] if entry["check"] == role}
                            self.assertTrue({"TEST_NOT_RUN", "RED_NOT_RED"} <= codes, data)
                            self.assertEqual("RED_EXIT_MISSING" in codes, not recorded_exit, data)

    def test_cr057_buffered_stdout_preserves_the_earlier_run_boundary(self):
        source = '''import unittest

class T(unittest.TestCase):
    def test_control_case(self):
        print("stdout from the base control")

    def test_new_case(self):
        self.fail("count=2")
'''
        self.fx.write("tests/test_mod.py", source)
        env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
        env.pop("PYTHONUNBUFFERED", None)
        before, later = (
            subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", test], cwd=self.fx.repo,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, check=False)
            for test in (CONTROL_TEST, RED_TEST)
        )
        self.assertEqual(before.returncode, 0, before.stdout)
        self.assertIn("OK\nstdout from the base control\n", before.stdout)
        self.assertEqual(later.returncode, 1, later.stdout)
        header = RED_OK.split("\n", 1)[0].format(base=self.fx.base, patch=self.fx.test_patch_sha)
        next_red = (f"HEAD={self.fx.head} git_status= > python -m unittest -v {RED_TEST}\n"
                    f"{later.stdout}exit={later.returncode}\n")
        for recorded_exit in (False, True):
            with self.subTest(recorded_exit=recorded_exit):
                marker = f"exit={before.returncode}\n" if recorded_exit else ""
                text = f"{header}\n{before.stdout}{marker}{next_red}"
                self.fx.write_pkg("red.log", text)
                self.fx.write_replay("red", self.fx.bind_run(text, "replay-red"))
                self.fx.save()
                data = self.assertFails("TEST_NOT_RUN", "--tests", RED_TEST, phase="pre-publish")
                for role in ("red", "verifier_red"):
                    codes = {entry["code"] for entry in data["checks"] if entry["check"] == role}
                    self.assertTrue({"TEST_NOT_RUN", "RED_NOT_RED"} <= codes, data)
                    self.assertEqual("RED_EXIT_MISSING" in codes, not recorded_exit, data)

    def test_cr058_red_uses_the_suite_footer_instead_of_buffered_diagnostics(self):
        separator = "-" * 70
        copied_footer = f"{separator}\nRan 2 tests in 0.000s\n\nFAILED (failures=2)"
        same_test_count = copied_footer.replace("Ran 2 tests", "Ran 1 test")
        cases = (("", False), ("ordinary stdout", False), (copied_footer, True),
                 (copied_footer, False), (same_test_count, False))
        for diagnostic, flush in cases:
            with self.subTest(diagnostic=diagnostic, flush=flush):
                source = f'''import unittest

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if {diagnostic!r}:
            print({diagnostic!r}, flush={flush!r})

    def test_new_case(self):
        self.fail("count=2")
'''
                self.fx.write("tests/test_mod.py", source)
                env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
                env.pop("PYTHONUNBUFFERED", None)
                run = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", RED_TEST], cwd=self.fx.repo,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, check=False)
                self.assertEqual(run.returncode, 1, run.stdout)
                self.assertIn("AssertionError: count=2", run.stdout)
                status_at = run.stdout.index("FAILED (failures=1)\n")
                if diagnostic:
                    self.assertEqual(run.stdout.index(diagnostic) < status_at, flush, run.stdout)
                header = RED_OK.split("\n", 1)[0].format(base=self.fx.base, patch=self.fx.test_patch_sha)
                text = f"{header}\n{run.stdout}exit={run.returncode}\n"
                self.fx.write_pkg("red.log", text)
                self.fx.write_replay("red", self.fx.bind_run(text, "replay-red"))
                self.fx.save()
                code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
                self.assertEqual(code, 0, data)
                rows = [row for row in data["checks"] if row["check"] in ("red", "verifier_red")]
                self.assertEqual({row["check"] for row in rows}, {"red", "verifier_red"})
                self.assertTrue(all(row["status"] == "pass" and row["detail"].endswith("exit 1")
                                    for row in rows), rows)

    def test_cr059_a_copied_failure_and_footer_cannot_replace_the_actual_assertion(self):
        self.captured_red_assertion("count=2")
        code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
        self.assertEqual(code, 0, data)
        captured = (self.fx.pkg / "red.log").read_text(encoding="utf-8")
        header, runner_output = captured.split("\n", 1)
        copied = runner_output[runner_output.index("=" * 70):].removesuffix("exit=1\n")
        without_footer = copied.rsplit("-" * 70 + "\nRan ", 1)[0]
        cases = (("", False, "RED_WRONG_CAUSE"), (copied, False, "TEST_RUN_AMBIGUOUS"),
                 (without_footer, True, "TEST_RUN_AMBIGUOUS"), (copied, True, "TEST_RUN_AMBIGUOUS"))
        for payload, flush, diagnostic in cases:
            with self.subTest(payload=bool(payload), footer=payload == copied, flush=flush):
                source = f'''import unittest

class T(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        if {payload!r}:
            print({payload!r}, end="", flush={flush!r})

    def test_new_case(self):
        self.fail("unrelated actual reason")
'''
                self.fx.write("tests/test_mod.py", source)
                env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
                env.pop("PYTHONUNBUFFERED", None)
                run = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", RED_TEST], cwd=self.fx.repo,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, check=False)
                self.assertEqual(run.returncode, 1, run.stdout)
                actual = run.stdout.index("AssertionError: unrelated actual reason")
                if payload:
                    self.assertEqual(run.stdout.index("AssertionError: count=2") < actual, flush, run.stdout)
                text = f"{header}\n{run.stdout}exit={run.returncode}\n"
                self.fx.write_pkg("red.log", text)
                self.fx.write_replay("red", self.fx.bind_run(text, "replay-red"))
                self.fx.save()
                data = self.assertFails(diagnostic, "--tests", RED_TEST, phase="pre-publish")
                self.assertEqual({row["check"] for row in data["checks"] if row["code"] == diagnostic},
                                 {"red", "verifier_red"}, data)

    def captured_expected_failure_report(self):
        self.captured_red_assertion("count=2")
        captured = (self.fx.pkg / "red.log").read_text(encoding="utf-8")
        header, runner_output = captured.split("\n", 1)
        copied = runner_output[runner_output.index("=" * 70):].removesuffix("exit=1\n")
        return header, copied

    def test_cr060_unexpected_success_does_not_prove_an_expected_assertion(self):
        header, copied = self.captured_expected_failure_report()
        code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
        self.assertEqual(code, 0, data)
        for payload, flush in (("", False), (copied, True), (copied, False)):
            with self.subTest(copied=bool(payload), flush=flush):
                source = f'''import unittest

class T(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        if {payload!r}:
            print({payload!r}, end="", flush={flush!r})

    @unittest.expectedFailure
    def test_new_case(self):
        pass
'''
                self.fx.write("tests/test_mod.py", source)
                env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
                env.pop("PYTHONUNBUFFERED", None)
                run = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", RED_TEST], cwd=self.fx.repo,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, check=False)
                self.assertEqual(run.returncode, 1, run.stdout)
                self.assertIn(f"{shown(RED_TEST)} ... unexpected success", run.stdout)
                actual = run.stdout.index("FAILED (unexpected successes=1)")
                if payload:
                    self.assertEqual(run.stdout.index("AssertionError: count=2") < actual, flush, run.stdout)
                text = f"{header}\n{run.stdout}exit={run.returncode}\n"
                self.fx.write_pkg("red.log", text)
                self.fx.write_replay("red", self.fx.bind_run(text, "replay-red"))
                self.fx.save()
                data = self.assertFails("RED_EXTRANEOUS_CAUSE", "--tests", RED_TEST, phase="pre-publish")
                self.assertEqual({row["check"] for row in data["checks"] if row["code"] == "RED_EXTRANEOUS_CAUSE"},
                                 {"red", "verifier_red"}, data)

    def test_cr061_buffered_child_traceback_preserves_a_genuine_green(self):
        _, copied = self.captured_expected_failure_report()
        for diagnostic, flush in (("", False), (copied, True), (copied, False)):
            with self.subTest(diagnostic=bool(diagnostic), flush=flush):
                source = f'''import unittest

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if {diagnostic!r}:
            print({diagnostic!r}, end="", flush={flush!r})

    def test_new_case(self):
        pass
'''
                self.fx.write("tests/test_mod.py", source)
                env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
                env.pop("PYTHONUNBUFFERED", None)
                run = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", RED_TEST], cwd=self.fx.repo,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, check=False)
                self.assertEqual(run.returncode, 0, run.stdout)
                self.assertIn(f"{shown(RED_TEST)} ... ok", run.stdout)
                if diagnostic:
                    status_at = run.stdout.index("\nOK\n")
                    self.assertEqual(run.stdout.index("AssertionError: count=2") < status_at, flush, run.stdout)
                header = GREEN_OK.split("\n", 1)[0].format(head=self.fx.head)
                text = f"{header}\n{run.stdout}exit={run.returncode}\n"
                self.fx.write_pkg("green.log", text)
                self.fx.write_replay("green", self.fx.bind_run(text, "replay-green"))
                self.fx.save()
                code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
                self.assertEqual(code, 0, data)
                self.assertTrue({"green", "verifier_green"} <=
                                {row["check"] for row in data["checks"] if row["status"] == "pass"}, data)

    def test_cr062_only_actual_green_results_count_for_the_selected_test(self):
        _, child = self.captured_expected_failure_report()
        self.fx.write("tests/test_mod.py", '''import unittest

class T(unittest.TestCase):
    def test_new_case(self):
        pass
''')
        env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
        env.pop("PYTHONUNBUFFERED", None)
        command = [sys.executable, "-B", "-m", "unittest", "-v", RED_TEST]
        earlier = subprocess.run(command, cwd=self.fx.repo, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, env=env, check=False)
        self.assertEqual(earlier.returncode, 0, earlier.stdout)
        self.assertIn(f"{shown(RED_TEST)} ... ok", earlier.stdout)
        cases = (
            ("expectedFailure", "expected failure", "expected failures=1", ""),
            ("skip('control skip')", "skipped 'control skip'", "skipped=1", ""),
            ("expectedFailure", "expected failure", "expected failures=1", '"Test with a description."'),
        )
        for decorator, outcome, total, description in cases:
            with self.subTest(outcome=outcome, description=bool(description)):
                source = f'''import unittest

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        print({earlier.stdout!r}, end="", flush=True)

    @classmethod
    def tearDownClass(cls):
        print({child!r}, end="")

    @unittest.{decorator}
    def test_new_case(self):
        {description}
        self.fail("This is not a passing test")
'''
                self.fx.write("tests/test_mod.py", source)
                run = subprocess.run(command, cwd=self.fx.repo, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, env=env, check=False)
                self.assertEqual(run.returncode, 0, run.stdout)
                self.assertIn(f" ... {outcome}\n", run.stdout)
                self.assertIn(f"OK ({total})\n{child}", run.stdout)
                header = GREEN_OK.split("\n", 1)[0].format(head=self.fx.head)
                text = f"{header}\n{run.stdout}exit={run.returncode}\n"
                self.fx.write_pkg("green.log", text)
                self.fx.write_replay("green", self.fx.bind_run(text, "replay-green"))
                self.fx.save()
                data = self.assertFails("TEST_RUN_AMBIGUOUS", "--tests", RED_TEST, phase="pre-publish")
                self.assertEqual({row["check"] for row in data["checks"] if row["code"] == "TEST_RUN_AMBIGUOUS"},
                                 {"green", "verifier_green"}, data)

    def test_cr062_a_later_suite_must_include_the_selected_test(self):
        _, child = self.captured_expected_failure_report()
        self.fx.write("tests/test_mod.py", '''import unittest

class T(unittest.TestCase):
    def test_new_case(self):
        pass
''')
        env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
        env.pop("PYTHONUNBUFFERED", None)
        command = [sys.executable, "-B", "-m", "unittest", "-v"]
        earlier = subprocess.run([*command, RED_TEST], cwd=self.fx.repo, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, env=env, check=False)
        self.assertEqual(earlier.returncode, 0, earlier.stdout)
        self.assertIn(f"{shown(RED_TEST)} ... ok", earlier.stdout)
        source = f'''import unittest

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        print({earlier.stdout!r}, end="", flush=True)

    @classmethod
    def tearDownClass(cls):
        print({child!r}, end="")

    def test_other_case(self):
        pass
'''
        self.fx.write("tests/test_mod.py", source)
        other = "test_mod.T.test_other_case"
        run = subprocess.run([*command, other], cwd=self.fx.repo, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, env=env, check=False)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertIn(f"{shown(other)} ... ok", run.stdout)
        self.assertIn(f"OK\n{child}", run.stdout)
        header = GREEN_OK.split("\n", 1)[0].format(head=self.fx.head)
        text = f"{header}\n{run.stdout}exit={run.returncode}\n"
        self.fx.write_pkg("green.log", text)
        self.fx.write_replay("green", self.fx.bind_run(text, "replay-green"))
        self.fx.save()
        data = self.assertFails("TEST_RUN_AMBIGUOUS", "--tests", RED_TEST, phase="pre-publish")
        self.assertEqual({row["check"] for row in data["checks"] if row["code"] == "TEST_RUN_AMBIGUOUS"},
                         {"green", "verifier_green"}, data)

    def test_cr063_green_must_agree_with_the_completed_suite_count(self):
        self.captured_red_assertion("count=2")
        self.fx.write("tests/test_mod.py", '''import unittest

class T(unittest.TestCase):
    def test_new_case(self):
        pass
''')
        env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
        command = [sys.executable, "-B", "-m", "unittest", "-v"]
        earlier = subprocess.run([*command, RED_TEST], cwd=self.fx.repo, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, env=env, check=False)
        self.assertEqual(earlier.returncode, 0, earlier.stdout)
        observed = f"{shown(RED_TEST)} ... ok"
        self.assertIn(observed + "\n", earlier.stdout)
        header = GREEN_OK.split("\n", 1)[0].format(head=self.fx.head)
        for actual_output in (earlier.stdout, observed + "\n"):
            text = f"{header}\n{actual_output}exit=0\n"
            self.fx.write_pkg("green.log", text)
            self.fx.write_replay("green", self.fx.bind_run(text, "replay-green"))
            self.fx.save()
            code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
            self.assertEqual(code, 0, data)

        other = "test_mod.T.test_other_case"
        for prefix, diagnostic in (("example: ", "GREEN_NOT_GREEN"), ("", "TEST_RUN_AMBIGUOUS")):
            with self.subTest(prefix=prefix):
                self.fx.write("tests/test_mod.py", f'''import unittest

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        print({(prefix + observed)!r}, flush=True)

    def test_other_case(self):
        pass
''')
                run = subprocess.run([*command, other], cwd=self.fx.repo, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, env=env, check=False)
                self.assertEqual(run.returncode, 0, run.stdout)
                self.assertIn(f"{prefix}{observed}\n{shown(other)} ... ok", run.stdout)
                self.assertIn("Ran 1 test", run.stdout)
                text = f"{header}\n{run.stdout}exit={run.returncode}\n"
                self.fx.write_pkg("green.log", text)
                self.fx.write_replay("green", self.fx.bind_run(text, "replay-green"))
                self.fx.save()
                data = self.assertFails(diagnostic, "--tests", RED_TEST, phase="pre-publish")
                self.assertEqual({row["check"] for row in data["checks"] if row["code"] == diagnostic},
                                 {"green", "verifier_green"}, data)

    def test_cr064_verbose_output_preserves_result_after_inline_diagnostics(self):
        self.captured_red_assertion("count=2")
        other = "test_mod.T.test_other_case"
        cases = (
            ("companion stdout", 'print("ordinary diagnostic", flush=True)', "pass", "pass", None),
            ("companion stderr", 'print("diagnostic\\ncontinuation", file=sys.stderr, flush=True)',
             "pass", "pass", None),
            ("documented selected test", "pass", '"' * 3 + "Documented test." + '"' * 3,
             'print("ordinary diagnostic", flush=True)', None),
            ("status-shaped diagnostic", "pass", "pass",
             'print("ok", flush=True); self.skipTest("actual skip")', "TEST_RUN_AMBIGUOUS"),
        )
        for label, companion, description, selected, failure in cases:
            with self.subTest(case=label):
                self.fx.write("tests/test_mod.py", f'''import sys
import unittest

class T(unittest.TestCase):
    def test_other_case(self):
        {companion}

    def test_new_case(self):
        {description}
        {selected}
''')
                env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
                run = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", other, RED_TEST],
                                     cwd=self.fx.repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, env=env, check=False)
                self.assertEqual(run.returncode, 0, run.stdout)
                self.assertIn("Ran 2 tests", run.stdout)
                if label == "status-shaped diagnostic":
                    self.assertIn(f"{shown(RED_TEST)} ... ok\nskipped 'actual skip'\n", run.stdout)
                else:
                    self.assertIn(" ... ", run.stdout)
                    self.assertIn("\nok\n", run.stdout)
                header = GREEN_OK.split("\n", 1)[0].format(head=self.fx.head)
                text = f"{header}\n{run.stdout}exit={run.returncode}\n"
                self.fx.write_pkg("green.log", text)
                self.fx.write_replay("green", self.fx.bind_run(text, "replay-green"))
                self.fx.save()
                if failure:
                    data = self.assertFails(failure, "--tests", RED_TEST, phase="pre-publish")
                    self.assertEqual({row["check"] for row in data["checks"] if row["code"] == failure},
                                     {"green", "verifier_green"}, data)
                else:
                    code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
                    self.assertEqual(code, 0, data)
                    self.assertTrue({"green", "verifier_green"} <=
                                    {row["check"] for row in data["checks"] if row["status"] == "pass"}, data)

    def test_cr065_unquoted_cleanup_messages_are_not_skip_outcomes(self):
        self.captured_red_assertion("count=2")
        cleanup = "skipped deleting the scratch directory because it was empty"
        reason = "owner's deferred test"
        cases = (
            ("", "pass", None),
            ("cleanup: " + cleanup, "pass", None),
            (cleanup, "pass", None),
            ("", f"print({cleanup!r}, flush=True)", None),
            ("", f'print("ok", flush=True); self.skipTest({reason!r})', "TEST_RUN_AMBIGUOUS"),
        )
        for diagnostic, body, failure in cases:
            with self.subTest(diagnostic=diagnostic, actual_skip=bool(failure)):
                self.fx.write("tests/test_mod.py", f'''import unittest

class T(unittest.TestCase):
    @classmethod
    def tearDownClass(cls):
        if {diagnostic!r}:
            print({diagnostic!r}, flush=True)

    def test_new_case(self):
        {body}
''')
                env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
                run = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", RED_TEST], cwd=self.fx.repo,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, check=False)
                self.assertEqual(run.returncode, 0, run.stdout)
                if diagnostic:
                    self.assertIn(f"{shown(RED_TEST)} ... ok\n{diagnostic}\n", run.stdout)
                if not diagnostic and body.startswith("print") and not failure:
                    self.assertIn(f"{shown(RED_TEST)} ... {cleanup}\nok\n", run.stdout)
                if failure:
                    self.assertIn(f"{shown(RED_TEST)} ... ok\nskipped {reason!r}\n", run.stdout)
                header = GREEN_OK.split("\n", 1)[0].format(head=self.fx.head)
                text = f"{header}\n{run.stdout}exit={run.returncode}\n"
                self.fx.write_pkg("green.log", text)
                self.fx.write_replay("green", self.fx.bind_run(text, "replay-green"))
                self.fx.save()
                if failure:
                    data = self.assertFails(failure, "--tests", RED_TEST, phase="pre-publish")
                    self.assertEqual({row["check"] for row in data["checks"] if row["code"] == failure},
                                     {"green", "verifier_green"}, data)
                else:
                    code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
                    self.assertEqual(code, 0, data)
                    self.assertTrue({"green", "verifier_green"} <=
                                    {row["check"] for row in data["checks"] if row["status"] == "pass"}, data)

    def test_cr066_mixed_quotes_in_skip_reason_preserve_companion_result(self):
        self.captured_red_assertion("count=2")
        reason = "Owner's \"deferred\" test"
        other = "test_mod.T.test_other_case"
        self.fx.write("tests/test_mod.py", f'''import unittest

class T(unittest.TestCase):
    @unittest.skip({reason!r})
    def test_other_case(self):
        self.fail("A skipped test must not run")

    def test_new_case(self):
        pass
''')
        env = os.environ | {"PYTHONPATH": str(self.fx.repo / "tests")}
        run = subprocess.run([sys.executable, "-B", "-m", "unittest", "-v", other, RED_TEST],
                             cwd=self.fx.repo, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, env=env, check=False)
        self.assertEqual(run.returncode, 0, run.stdout)
        self.assertIn(f"{shown(other)} ... skipped {reason!r}", run.stdout)
        self.assertIn(f"{shown(RED_TEST)} ... ok", run.stdout)
        self.assertIn("Ran 2 tests", run.stdout)
        header = GREEN_OK.split("\n", 1)[0].format(head=self.fx.head)
        text = f"{header}\n{run.stdout}exit={run.returncode}\n"
        self.fx.write_pkg("green.log", text)
        self.fx.write_replay("green", self.fx.bind_run(text, "replay-green"))
        self.fx.save()
        code, data = self.fx.check("pre-publish", "--tests", RED_TEST)
        self.assertEqual(code, 0, data)
        self.assertTrue({"green", "verifier_green"} <=
                        {row["check"] for row in data["checks"] if row["status"] == "pass"}, data)

    def rewrite_as_python_310(self):
        """Turn every log of the package into the output of the Python 3.10 runner."""
        replay = self.fx.roles["roles"]["verifier"]["replay"]
        for name in ("red.log", "green.log"):
            self.fx.write_pkg(name, self.python_310((self.fx.pkg / name).read_text(encoding="utf-8")))
        for kind in ("red", "green", "control"):
            text = (self.fx.pkg / replay[kind]["log"]).read_text(encoding="utf-8")
            self.fx.write_replay(kind, self.python_310(text))
        self.fx.save()

    @staticmethod
    def python_310(text):
        return re.sub(r"(\w+) \((\w+\.\w+)\.\1\)", r"\1 (\2)", text)

    def test_python_310_labels_identify_the_same_tests(self):
        self.rewrite_as_python_310()
        self.assertIn("FAIL: test_new_case (test_mod.T)\n", (self.fx.pkg / "red.log").read_text(encoding="utf-8"))
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 0, data)
        passed = {row["check"] for row in data["checks"] if row["status"] == "pass"}
        self.assertTrue({"red", "green", "verifier_red", "verifier_green", "verifier_control"} <= passed, data)

    def test_mixed_runner_versions_keep_each_sha_readable(self):
        older = self.python_310(GREEN_OK.format(head=self.fx.head))
        modern = GREEN_OK.format(head="a" * 40)
        for text in (modern + older, older + modern):
            with self.subTest(first=text.splitlines()[0]):
                self.fx.write_pkg("green.log", text)
                exit_code, data = self.fx.check("pre-publish")
                self.assertEqual(exit_code, 0, data)

    def test_python_310_labels_keep_the_same_failures(self):
        green = self.python_310(GREEN_OK.format(head=self.fx.head))
        cases = (
            ("another class", green.replace("(test_mod.T)", "(test_mod.Other)"), "GREEN_NOT_GREEN"),
            ("another method", green.replace("test_new_case (", "test_other ("), "GREEN_NOT_GREEN"),
            ("failed", green.replace("test_new_case (test_mod.T) ... ok", "test_new_case (test_mod.T) ... FAIL"),
             "GREEN_NOT_GREEN"),
            ("wrong count", green.replace("Ran 2 tests", "Ran 3 tests"), "TEST_RUN_AMBIGUOUS"),
            ("failed subtest", green.replace("test_new_case (test_mod.T) ... ok\n", "test_new_case (test_mod.T) ... "),
             "TEST_RUN_AMBIGUOUS"),
        )
        for label, text, code in cases:
            with self.subTest(label):
                self.assertNotEqual(text, green)
                self.fx.write_pkg("green.log", text)
                self.assertFails(code, phase="pre-publish")

    def test_a_short_label_in_diagnostics_does_not_change_a_readable_run(self):
        green = GREEN_OK.format(head=self.fx.head)
        for diagnostic in ("loaded (pkg.module)", "test_new_case (test_mod.T) ... FAIL"):
            with self.subTest(diagnostic):
                header, results = green.split("\n", 1)
                self.fx.write_pkg("green.log", f"{header}\n{diagnostic}\n{results}")
                exit_code, data = self.fx.check("pre-publish")
                self.assertEqual(exit_code, 0, data)

    def test_sparse_release_version_tooling_does_not_require_overlay_resources(self):
        tools = self.fx.root / ".workflow-tools" / "scripts"
        tools.mkdir(parents=True)
        shutil.copyfile(GENERATOR, tools / GENERATOR.name)
        result = subprocess.run(
            [sys.executable, "-B", "-c",
             "from generate_skill_wrappers import combined_release_version; "
             "print(combined_release_version('48.0.0', '48.0.0'))"],
            cwd=tools, capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "48.0.0")

    def test_an_unreadable_package_exits_with_status_two(self):
        (self.fx.pkg / "run.json").unlink()
        exit_code, data = self.fx.check("pre-publish")
        self.assertEqual(exit_code, 2)
        self.assertIn("error", data)


if __name__ == "__main__":
    unittest.main()
