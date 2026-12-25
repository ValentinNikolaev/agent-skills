"""Exact release exceptions disclose skipped comparisons without creating evidence."""

import hashlib
import io
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts import skill_regression as gate


class ReleaseException(unittest.TestCase):
    def install(self, change):
        change.start()
        self.addCleanup(change.stop)

    def setUp(self):
        self.env = {}
        self.install(patch.object(gate, "os", SimpleNamespace(environ=self.env)))
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        repo = Path(temp.name)
        original = gate.git

        def git(*args):
            return original("-C", str(repo), "-c", "core.autocrlf=false", "-c", "core.hooksPath=disabled", *args)

        self.install(patch.object(gate, "git", git))
        git("init", "-q")
        git("config", "user.name", "Fixture")
        git("config", "user.email", "fixture@example.org")

        def commit(*parents):
            git("add", ".")
            tree = git("write-tree").decode().strip()
            return git("commit-tree", tree, "-m", "fixture",
                       *(arg for parent in parents for arg in ("-p", parent))).decode().strip()

        self.commit = commit
        self.repo = repo
        self.start = commit()
        (repo / "skill").write_text("candidate")
        self.candidate = commit(self.start)
        (repo / "skill").unlink()
        for name in ("scripts/skill_regression.py", "scripts/skill-regression.md",
                     "tests/test_v56_release_exception.py"):
            (repo / name).parent.mkdir(exist_ok=True)
            (repo / name).write_text("policy")
        self.base = commit(self.start)
        (repo / "skill").write_text("candidate")
        self.head = commit(self.candidate, self.base)
        self.target = commit(self.base, self.head)
        self.install(patch.multiple(
            gate, V56_EXCEPTION_BASE=self.start, V56_EXCEPTION_CANDIDATE=self.candidate,
            V56_EXCEPTION_DELTA=hashlib.sha256(git(
                "diff-tree", "-r", "-z", "--no-abbrev", self.start, self.candidate)).hexdigest()))
        self.install(patch.dict(self.env, GITHUB_REPOSITORY=gate.REPO, GITHUB_SHA=self.target,
                                    TRUSTED=self.base, GITHUB_EVENT_NAME="pull_request",
                                    GITHUB_REF="refs/pull/42/merge"))

    def allowed(self, target=None):
        return gate.v56_release_exception(target or self.target, gate.V56_EXCEPTION_PLAN)

    def test_only_exact_pr_and_push(self):
        self.assertTrue(self.allowed())
        self.assertFalse(gate.v56_release_exception(self.target, "0" * 64))
        for key, value in (("GITHUB_REPOSITORY", "other/repo"), ("GITHUB_SHA", self.head),
                           ("TRUSTED", self.start), ("GITHUB_REF", "refs/heads/master"),
                           ("GITHUB_EVENT_NAME", "workflow_dispatch")):
            with self.subTest(key=key), patch.dict(self.env, {key: value}):
                self.assertFalse(self.allowed())
        with patch.dict(self.env, GITHUB_REF="refs/heads/master", GITHUB_EVENT_NAME="push"):
            self.assertTrue(self.allowed())
        with patch.object(gate, "V56_EXCEPTION_BASE", self.candidate):
            self.assertFalse(self.allowed())

    def test_reject_other_head_merge_resolution_and_non_delivery_edits(self):
        extra = self.commit(self.head)
        other = self.commit(self.base, extra)
        (self.repo / "tests/added").write_text("extra")
        altered = self.commit(self.candidate, self.base)
        for target in (other, self.commit(self.base, self.head), self.commit(self.base, altered)):
            with self.subTest(target=target), patch.dict(self.env, GITHUB_SHA=target):
                self.assertFalse(self.allowed(target))

    def test_check_discloses_skip_and_statement_still_requires_evidence(self):
        gate.git("update-ref", "HEAD", self.target)
        comparison = dict(deliveries=["old", "new"], affected=["skill"])
        self.install(patch.object(gate, "published", return_value=("v55.1.0", self.start)))
        self.install(patch.object(gate, "plan", return_value=comparison))
        self.install(patch.object(gate, "trusted_v56_impact", return_value=comparison))
        self.install(patch.object(gate, "v56_plans", return_value=True))
        self.install(patch.object(gate, "subscription_plan", return_value=gate.V56_EXCEPTION_PLAN))
        self.install(patch.object(gate, "authorize", side_effect=AssertionError))
        with patch.object(sys, "argv", ["gate", "check"]), redirect_stdout(io.StringIO()) as out:
            gate.main()
        self.assertIn("SKIPPED", out.getvalue())
        for command, ref in (("statement", "refs/pull/42/merge"), ("check", "refs/heads/other")):
            with patch.object(sys, "argv", ["gate", command]), patch.dict(self.env, GITHUB_REF=ref), \
                    self.assertRaises(subprocess.CalledProcessError) as error:
                gate.main()
            self.assertIn(gate.EVIDENCE, str(error.exception))

    def test_v561_default_check_binds_pr_and_push_but_never_attests(self):
        self.check_minor_exception("V561", "v56.0.0", "v56.1.0", 102, 4248)

    def test_v562_default_check_binds_pr_and_push_but_never_attests(self):
        self.check_minor_exception("V562", "v56.1.0", "v56.2.0", 104, 4296)

    def test_v563_default_check_binds_pr_and_push_but_never_attests(self):
        self.check_minor_exception("V563", "v56.2.0", "v56.3.0", 106, 4360)

    def test_v564_default_check_binds_pr_and_push_but_never_attests(self):
        self.check_minor_exception("V564", "v56.3.0", "v56.4.0", 108, 4416)

    def test_v565_default_check_binds_pr_and_push_but_never_attests(self):
        self.check_minor_exception("V565", "v56.4.0", "v56.5.0", 110, 4472)

    def test_v566_default_check_binds_pr_and_push_but_never_attests(self):
        self.check_minor_exception("V566", "v56.5.0", "v56.6.0", 112, 4528)

    def test_v567_default_check_binds_pr_and_push_but_never_attests(self):
        self.check_minor_exception("V567", "v56.6.0", "v56.7.0", 114, 4536)

    def check_minor_exception(self, prefix, previous, version, pr, answers):
        gate.git("update-ref", "HEAD", self.target)
        comparison = dict(deliveries=["old", "new"], affected=["skill"])
        self.install(patch.object(gate, "published", return_value=(previous, self.start)))
        self.install(patch.object(gate, "plan", return_value=comparison))
        self.install(patch.object(gate, "trusted_v56_impact", return_value=comparison))
        # Without the exception the release rule applies and asks for evidence.
        self.install(patch.object(gate, "release_plan", return_value=dict(cases={"key": {}})))
        self.install(patch.object(gate, "scenario_rows", return_value={}))
        pins = dict(BASE=self.start, CANDIDATE=self.candidate, DELTA=gate.V56_EXCEPTION_DELTA,
                    PLAN=gate.digest(comparison))
        for key, value in pins.items():
            self.install(patch.object(gate, f"{prefix}_EXCEPTION_{key}", value))
        self.env["GITHUB_REF"] = f"refs/pull/{pr}/merge"
        for event, ref in (("pull_request", self.env["GITHUB_REF"]), ("push", "refs/heads/master")):
            with patch.dict(self.env, GITHUB_EVENT_NAME=event, GITHUB_REF=ref), \
                    patch.object(sys, "argv", ["gate", "check"]), redirect_stdout(io.StringIO()) as out:
                gate.main()
            self.assertIn(version, out.getvalue())
            self.assertIn("SKIPPED", out.getvalue())
            self.assertIn(str(answers), out.getvalue())

        def needs_evidence(command="check"):
            with patch.object(sys, "argv", ["gate", command]), \
                    self.assertRaisesRegex(ValueError, f"missing {gate.EVIDENCE}, scenarios to compare: 1"):
                gate.main()

        needs_evidence("statement")
        for change in (dict(GITHUB_REF="refs/pull/103/merge"), dict(GITHUB_EVENT_NAME="workflow_dispatch"),
                       dict(TRUSTED=self.start), dict(GITHUB_SHA=self.head)):
            with self.subTest(change=change), patch.dict(self.env, change):
                needs_evidence()
        for key in pins:
            with self.subTest(key=key), patch.object(gate, f"{prefix}_EXCEPTION_{key}", "0" * 64):
                needs_evidence()

        (self.repo / "tests/added").write_text("extra")
        altered = self.commit(self.candidate, self.base)
        target = self.commit(self.base, altered)
        gate.git("update-ref", "HEAD", target)
        with patch.dict(self.env, GITHUB_SHA=target):
            needs_evidence()
