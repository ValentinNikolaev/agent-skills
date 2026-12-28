"""Exercise the v57-only merge check against real, disposable Git objects."""

import hashlib
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts import skill_regression as gate


class V57Exception(unittest.TestCase):
    def install(self, change):
        self.addCleanup(change.stop)
        return change.start()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        original = gate.git

        def git(*args):
            return original("-C", temp.name, "-c", "core.autocrlf=false", "-c", "core.hooksPath=disabled",
                            "-c", "user.name=Example", "-c", "user.email=example@example.invalid", *args)

        self.install(patch.object(gate, "git", git))
        git("init", "-q")
        self.start = self.commit()
        self.change = self.root / "delivery"
        self.change.write_text("candidate")
        self.candidate = self.commit(self.start)
        self.change.unlink()
        for name in ("scripts/skill_regression.py", "tests/test_v57_release_exception.py"):
            (self.root / name).parent.mkdir()
            (self.root / name).write_text("policy")
        topic = self.commit(self.start)
        self.base = self.commit(self.start, topic)
        self.change.write_text("candidate")
        self.head = self.commit(self.candidate, self.base)
        self.subject = "Merge pull request #42 from ValentinNikolaev/claude/v57-prep"
        self.target = self.commit(self.base, self.head, subject=self.subject)
        self.comparison = dict(version="57.0.0", policy=gate.RELEASE_POLICY, cases={"example": {}})
        self.env = dict(GITHUB_REPOSITORY=gate.REPO, GITHUB_EVENT_NAME="pull_request",
                        GITHUB_REF="refs/pull/42/merge", GITHUB_SHA=self.target, TRUSTED=self.base)
        self.install(patch.object(gate, "os", SimpleNamespace(environ=self.env)))
        delta = git("diff-tree", "--raw", "-r", "-z", "--no-renames", "--no-abbrev", "--no-commit-id",
                    self.start, self.candidate)
        self.install(patch.multiple(gate, V57_PR=42, V57_BASE=self.start, V57_CANDIDATE=self.candidate,
                                    V57_PLAN=gate.subscription_plan(self.comparison),
                                    V57_DELTA=hashlib.sha256(delta).hexdigest()))

    def commit(self, *parents, subject="fixture"):
        gate.git("add", "-A")
        tree = gate.git("write-tree").decode().strip()
        return gate.git("commit-tree", tree, "-m", subject,
                        *(arg for parent in parents for arg in ("-p", parent))).decode().strip()

    def test_exact_pr_and_push_only(self):
        self.assertTrue(gate._v57_merge(self.target, self.comparison))
        for key, value in (("GITHUB_REF", "refs/pull/41/merge"), ("GITHUB_EVENT_NAME", "workflow_dispatch"),
                           ("GITHUB_REPOSITORY", "other/repo"), ("GITHUB_SHA", self.head), ("TRUSTED", self.start)):
            with self.subTest(key=key), patch.dict(self.env, {key: value}):
                self.assertFalse(gate._v57_merge(self.target, self.comparison))
        self.assertFalse(gate._v57_merge(self.target, dict(self.comparison, version="57.0.1")))
        self.assertFalse(gate._v57_merge(self.target, dict(self.comparison, extra=True)))
        self.env.update(GITHUB_EVENT_NAME="push", GITHUB_REF="refs/heads/master")
        self.assertTrue(gate._v57_merge(self.target, self.comparison))
        other = self.commit(self.base, self.head, subject=self.subject.replace("#42", "#43"))
        self.env.update(GITHUB_SHA=other)
        self.assertFalse(gate._v57_merge(other, self.comparison))

    def test_extra_commits_resolutions_and_non_delivery_changes_fail(self):
        extra = self.commit(self.head)
        (self.root / "tests" / "extra").write_text("unreviewed")
        changed = self.commit(self.candidate, self.base)
        for target in (self.commit(self.head), self.commit(self.head, self.base),
                       self.commit(self.base, self.head), self.commit(self.base, changed),
                       self.commit(self.base, extra)):
            self.env["GITHUB_SHA"] = target
            self.assertFalse(gate._v57_merge(target, self.comparison))
        with patch.object(gate, "V57_BASE", self.head):
            self.env["GITHUB_SHA"] = self.target
            self.assertFalse(gate._v57_merge(self.target, self.comparison))

    def test_warning_only_no_evidence_or_statement(self):
        tails = {(str(i), "codex"): {"closed": None} for i in range(3)}
        self.install(patch.object(gate, "release_plan", return_value=self.comparison))
        self.install(patch.object(gate, "scenario_rows", return_value={str(i): {} for i in range(3)}))
        self.install(patch.object(gate, "read_tails", return_value=tails))
        with redirect_stdout(io.StringIO()) as out:
            gate.release(SimpleNamespace(command="check"), "", "", self.target)
        self.assertIn("INCOMPLETE (478/480 main answers)", out.getvalue())
        with self.assertRaisesRegex(ValueError, "missing skill-regression.json"):
            gate.release(SimpleNamespace(command="statement"), "", "", self.target)
        tails.pop(("0", "codex"))
        with self.assertRaisesRegex(ValueError, "tail record"):
            gate.release(SimpleNamespace(command="check"), "", "", self.target)
