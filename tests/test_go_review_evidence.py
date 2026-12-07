from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_verify_review_evidence import COLLECTOR, SCRIPT, WORKFLOW, Fixture


PACKAGE = "example.test/review/calc"
NAME = "TestCount/wanted"
REGRESSION = f"{PACKAGE}::{NAME}"
CONTROL = f"{PACKAGE}::TestControl/stable"
MESSAGE = "expected count 2"
GO_ENV = {**os.environ, "GOFLAGS": "", "GOENV": "off", "GOWORK": "off",
          "GOTOOLCHAIN": "local", "GOPROXY": "off"}
CONTROL_SOURCE = """package calc

import "testing"

func TestControl(t *testing.T) {
    t.Run("stable", func(t *testing.T) {})
}
"""
REGRESSION_SOURCE = """package calc

import "testing"

func TestCount(t *testing.T) {
    t.Run("wanted", func(t *testing.T) {
        if Count != 2 {
            t.Fatalf("expected count 2, got %d", Count)
        }
    })
    t.Run("neighbor", func(t *testing.T) {
        if Count != 2 {
            t.Fatal("expected count 2")
        }
    })
    t.Run("skipped", func(t *testing.T) { t.Skip("not exercised") })
}

func TestMixed(t *testing.T) {
    t.Run("wanted", func(t *testing.T) {
        if Count != 2 {
            t.Log("expected count 2")
            t.Error("unrelated child failure")
        }
    })
}

func TestParentFailure(t *testing.T) {
    if Count != 2 {
        t.Error("unrelated parent failure")
    }
    t.Run("wanted", func(t *testing.T) {
        if Count != 2 {
            t.Error("expected count 2")
        }
    })
}
"""


def digest(content):
    return hashlib.sha256(content).hexdigest()


@unittest.skipUnless(shutil.which("go"), "Go toolchain is required for native go test -json evidence")
class GoReviewEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        fx = Fixture(Path(temporary.name), {
            "go.mod": "module example.test/review\n\ngo 1.20\n",
            "calc/count.go": "package calc\nconst Count = 1\n",
            "calc/control_test.go": CONTROL_SOURCE,
            "other/control_test.go": """package other

import (
    "testing"
    "example.test/review/calc"
)

func TestCount(t *testing.T) {
    t.Run("wanted", func(t *testing.T) {
        if calc.Count != 2 {
            t.Fatal("expected count 2")
        }
    })
}
""",
            ".github/workflows/validate.yml": WORKFLOW.replace("echo test", "go test -json ./..."),
        })
        cls.fx = fx
        fx.write("calc/count_test.go", REGRESSION_SOURCE)
        overlay = fx.commit("test only")
        fx.write("calc/count.go", "package calc\nconst Count = 2\n")
        fx.record_head(fx.commit("candidate"))
        fx.record_test_patch(overlay, "calc/count_test.go")

        wanted = "^TestCount$/^wanted$"
        control = "^TestControl$/^stable$"
        fx.git("checkout", "--detach", fx.base)
        cls.base_control = cls.capture(control, 0, run_id="control-base")
        fx.git("apply", str(fx.pkg / "test-only.patch"))
        cls.red = cls.capture(wanted, 1)
        cls.verifier_red = cls.capture(wanted, 1, run_id="replay-red")
        cls.mixed = cls.capture("^TestMixed$/^wanted$", 1)
        cls.parent_failure = cls.capture("^TestParentFailure$/^wanted$", 1)
        cls.neighbor = cls.capture("^TestCount$/^neighbor$", 1)
        cls.other_package = cls.capture(wanted, 1, "example.test/review/other")
        cls.skipped = cls.capture("^TestCount$/^skipped$", 0)
        cls.absent = cls.capture("^TestMissing$", 0)
        fx.write("calc/count.go", "package calc\nconst Count = nope\n")
        cls.build_fail = cls.capture(wanted, 1)
        fx.git("checkout", "--detach", "--force", fx.head)
        cls.green = cls.capture(wanted, 0)
        cls.verifier_green = cls.capture(wanted, 0, run_id="replay-green")
        cls.control_log = cls.base_control + cls.capture(control, 0, run_id="control-head")
        result = cls.discover_control(CONTROL)
        if result.returncode:
            raise AssertionError((result.returncode, result.stdout, result.stderr))
        cls.discovery = result.stdout

    @classmethod
    def discover_control(cls, identity):
        return subprocess.run(
            [sys.executable, "-I", str(COLLECTOR), "--repo", str(cls.fx.repo),
             "--base-sha", cls.fx.base, "--candidate-sha", cls.fx.head, "--test", identity],
            env=GO_ENV, capture_output=True, encoding="utf-8", check=False)

    @classmethod
    def capture(cls, selection, expected_exit, package=PACKAGE, *, run_id=None):
        fx = cls.fx
        sha = fx.git("rev-parse", "HEAD").strip()
        status = r"\n".join(fx.git("status", "--porcelain").splitlines())
        binding = f" session=session-2 run_id={run_id}" if run_id else ""
        if status:
            binding += f" test_only_patch_sha256={fx.test_patch_sha}"
        command = ["go", "test", "-json", "-count=1", "-run", selection, package]
        result = subprocess.run(command, cwd=fx.repo, capture_output=True, env=GO_ENV, check=False)
        if result.returncode != expected_exit:
            raise AssertionError((command, result.returncode, result.stdout, result.stderr))
        return (f"HEAD={sha}{binding} git_status={status} > {' '.join(command)}\n".encode()
                + result.stdout + f"exit={result.returncode}\n".encode())

    def setUp(self):
        fx = self.fx
        fx.run["logSha256"] = {}
        self.write_log("red", self.red)
        self.write_log("green", self.green)
        replay = fx.roles["roles"]["verifier"]["replay"]
        replay["control"]["test"] = CONTROL
        for kind, content in (("red", self.verifier_red), ("green", self.verifier_green),
                              ("control", self.control_log)):
            (fx.pkg / replay[kind]["log"]).write_bytes(content)
            replay[kind]["logSha256"] = digest(content)
        fx.write_discovery(self.discovery)
        fx.save()

    def write_log(self, kind, content):
        (self.fx.pkg / f"{kind}.log").write_bytes(content)
        self.fx.run["logSha256"][kind] = digest(content)

    def check_package(self, phase="pre-publish", test=REGRESSION):
        return self.fx.check(phase, "--tests", test, "--expect-red", f"{test}={MESSAGE}")

    def assert_rejection(self, check, code, test=REGRESSION):
        self.fx.save()
        status, result = self.check_package(test=test)
        self.assertEqual(status, 1, result)
        self.assertIn((check, code), {(row["check"], row["code"]) for row in result["checks"]}, result)

    def resume(self, *args):
        fx = self.fx
        result = subprocess.run(
            [sys.executable, "-I", str(SCRIPT.with_name("resume_review_run.py")),
             "--package", str(fx.pkg), "--repo", str(fx.repo), "--base-sha", fx.base,
             "--candidate-sha", fx.head, "--tests", REGRESSION, "--expect-red", f"{REGRESSION}={MESSAGE}", *args],
            capture_output=True, encoding="utf-8", check=False)
        self.assertTrue(result.stdout, result.stderr)
        return result.returncode, json.loads(result.stdout)

    def test_native_go_red_green_and_controls(self):
        code, result = self.check_package()
        self.assertEqual(code, 0, result)
        self.assertTrue({"red", "green", "verifier_red", "verifier_green", "verifier_control"} <=
                        {check["check"] for check in result["checks"] if check["status"] == "pass"})

    def test_exact_package_and_subtest_are_required(self):
        for content in (self.neighbor, self.other_package, self.absent):
            with self.subTest(content=content.splitlines()[0]):
                self.write_log("red", content)
                self.assert_rejection("red", "TEST_NOT_RUN")
        self.write_log("red", self.skipped)
        self.assert_rejection("red", "GO_TEST_SKIPPED", REGRESSION.replace("/wanted", "/skipped"))
        self.write_log("green", self.green.replace(NAME.encode(), b"TestCount/neighbor"))
        self.assert_rejection("green", "TEST_NOT_RUN")

    def test_red_diagnostic_must_belong_to_the_named_failure(self):
        # Retain the expected message in the stream but attribute it to the enclosing test.
        original = next(row for row in self.red.splitlines() if MESSAGE.encode() in row)
        moved = original.replace(NAME.encode(), b"TestCount")
        self.write_log("red", self.red.replace(original, moved))
        self.assert_rejection("red", "RED_WRONG_CAUSE")
        # A plain stdout message from the same test is not its testing diagnostic.
        event = json.loads(original)
        event.pop("OutputType", None)
        event["Output"] = f"{MESSAGE}\n"
        self.write_log("red", self.red.replace(original, json.dumps(event).encode()))
        self.assert_rejection("red", "RED_WRONG_CAUSE")

    def test_log_message_cannot_hide_a_different_go_error(self):
        self.write_log("red", self.mixed)
        self.assert_rejection("red", "RED_WRONG_CAUSE", f"{PACKAGE}::TestMixed/wanted")

    def test_subtest_does_not_hide_an_independent_parent_failure(self):
        self.write_log("red", self.parent_failure)
        self.assert_rejection("red", "RED_EXTRANEOUS_CAUSE", f"{PACKAGE}::TestParentFailure/wanted")

    def test_green_subtest_requires_its_enclosing_test_run(self):
        events = self.green.splitlines(keepends=True)
        child_only = b"".join(row for row in events if not row.startswith(b"{")
                              or json.loads(row).get("Test") != "TestCount")
        self.write_log("green", child_only)
        self.assert_rejection("green", "GO_TEST_RESULT_CONFLICT")

    def test_incomplete_and_conflicting_go_results_are_rejected(self):
        events = self.red.splitlines(keepends=True)
        run = next(line for line in events if b'"Action":"run"' in line and NAME.encode() in line)
        terminal = next(line for line in events if b'"Action":"fail"' in line and NAME.encode() in line)
        for content, code in (
                (self.red.replace(run, b""), "GO_TEST_RESULT_CONFLICT"),
                (self.red.replace(terminal, terminal.replace(b'"fail"', b'"pass"') + terminal),
                 "GO_TEST_RESULT_CONFLICT"),
                (b"".join(events[:-2] + events[-1:]), "GO_TEST_INCOMPLETE"),
                (self.red.replace(b"exit=1", b"exit=0"), "GO_TEST_RESULT_CONFLICT"),
                (self.red.replace(b"exit=1", b""), "GO_TEST_EXIT_MISSING"),
                (self.build_fail, "GO_TEST_BUILD_FAILED")):
            with self.subTest(code=code):
                self.write_log("red", content)
                self.assert_rejection("red", code)
        success = next(row for row in self.green.splitlines() if row.startswith(b"{")
                       and json.loads(row).get("Output", "").split()[:2] == ["ok", PACKAGE])
        cached = json.loads(success)
        cached["Output"] = f"ok\t{PACKAGE}\t(cached)\n"
        self.write_log("red", self.red)
        self.write_log("green", self.green.replace(success, json.dumps(cached).encode()))
        self.assert_rejection("green", "GO_TEST_CACHED_RESULT")

    def test_hashes_and_revision_bindings_cover_the_raw_logs(self):
        fx = self.fx
        (fx.pkg / "red.log").write_bytes(self.red.replace(b"\n", b"\r\n"))
        self.assert_rejection("red", "GO_LOG_HASH_MISMATCH")
        del fx.run["logSha256"]["red"]
        self.assert_rejection("red", "GO_LOG_HASH_MISSING")
        self.write_log("red", self.red.replace(fx.base.encode(), fx.head.encode(), 1))
        self.assert_rejection("red", "RED_NOT_ON_BASE")
        self.write_log("green", self.green.replace(fx.head.encode(), fx.base.encode(), 1))
        self.assert_rejection("green", "GREEN_NOT_ON_CANDIDATE")
        replay = fx.roles["roles"]["verifier"]["replay"]["control"]
        path = fx.pkg / replay["log"]
        dirty = self.control_log.replace(b"git_status= >", b"git_status= M go.mod >", 1)
        path.write_bytes(dirty)
        self.assert_rejection("verifier_control", "VERIFIER_REPLAY_HASH_MISMATCH")
        replay["logSha256"] = digest(dirty)
        self.assert_rejection("verifier_control", "VERIFIER_CONTROL_NOT_GREEN")
        wrong_revision = self.control_log.replace(fx.base.encode(), fx.head.encode(), 1)
        path.write_bytes(wrong_revision)
        replay["logSha256"] = digest(wrong_revision)
        self.assert_rejection("verifier_control", "VERIFIER_CONTROL_NOT_GREEN")

    def test_control_discovery_requires_the_exact_subtest(self):
        found = json.loads(self.discovery)
        self.assertEqual(found["revisions"], [
            {"sha": sha, "gitStatus": "", "testIds": [CONTROL]} for sha in (self.fx.base, self.fx.head)])
        absent = self.discover_control(CONTROL.replace("/stable", "/missing"))
        self.assertEqual(absent.returncode, 1, absent.stderr)
        self.assertTrue(all(not row["testIds"] for row in json.loads(absent.stdout)["revisions"]))

    def test_control_discovery_rejects_a_package_outside_the_checkout(self):
        # A standard-library test runs successfully in either checkout but its
        # source belongs to the toolchain and is independent of the two SHAs.
        external = self.discover_control("errors::TestIs")
        self.assertEqual(external.returncode, 1, (external.stdout, external.stderr))
        self.assertTrue(all(not row["testIds"] for row in json.loads(external.stdout)["revisions"]))

    def test_resume_pins_go_logs_and_invalidates_approval_if_the_record_changes(self):
        fx = self.fx
        for name in ("run.json", "pr.json"):
            (fx.pkg / name).unlink()
        approval = fx.pkg / "publication-approval.json"
        self.addCleanup(approval.unlink, missing_ok=True)
        code, result = self.resume()
        self.assertEqual((code, result["stage"]), (1, "await_approval"), result)
        manifest = fx.pkg / "run.json"
        run = json.loads(manifest.read_bytes())
        self.assertEqual(run["logSha256"], {"red": digest(self.red), "green": digest(self.green)})
        code, result = self.resume("--approve-sha", fx.head)
        self.assertEqual((code, result["stage"]), (1, "ready_to_publish"), result)
        changed = self.red.replace(b"\n", b"\r\n")
        (fx.pkg / "red.log").write_bytes(changed)
        run["logSha256"]["red"] = digest(changed)
        manifest.write_text(json.dumps(run), encoding="utf-8")
        code, result = self.resume("--begin-publication")
        self.assertEqual((code, result["stage"]), (1, "invalid_approval"), result)
        self.assertTrue(result["prePublish"]["ok"], result)
        self.assertFalse((fx.pkg / "publication-started.json").exists())

    def test_passing_go_ci_does_not_authorize_publication(self):
        fx = self.fx
        result = subprocess.run(["go", "test", "-json", "-count=1", "./..."], cwd=fx.repo, env=GO_ENV,
                                capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        (fx.pkg / "review-roles.json").unlink()
        code, report = self.check_package("post-publish")
        self.assertEqual(code, 0, report)
        for args in (("--approve-sha", fx.head), ("--begin-publication",)):
            code, status = self.resume(*args)
            self.assertEqual((code, status["stage"]), (1, "collect_review_evidence"), status)
            self.assertIn("VERIFIER_MISSING", status["prePublish"]["failure_codes"])
        self.assertFalse((fx.pkg / "publication-approval.json").exists())
        self.assertFalse((fx.pkg / "publication-started.json").exists())
