from __future__ import annotations

from codecs import BOM_UTF8
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_verify_review_evidence import CONTROL_TEST, EXPECT_RED, RED_TEST, SCRIPT, Fixture


COLLECTOR = SCRIPT.with_name("resume_review_run.py")


class ResumeReviewRunTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.fx = Fixture(Path(temporary.name))

    def command(self, *extra, candidate=None):
        return [
            sys.executable, "-I", "-B", str(COLLECTOR),
            "--package", str(self.fx.pkg), "--repo", str(self.fx.repo),
            "--base-sha", self.fx.base, "--candidate-sha", candidate or self.fx.head,
            "--tests", RED_TEST, CONTROL_TEST, "--expect-red", EXPECT_RED, *extra,
        ]

    def collect(self, *extra, candidate=None):
        result = subprocess.run(self.command(*extra, candidate=candidate),
                                capture_output=True, text=True, check=False)
        self.assertTrue(result.stdout, result.stderr)
        return result.returncode, json.loads(result.stdout)

    def test_initializes_run_from_local_candidate_and_keeps_it_on_retry(self):
        for name in ("run.json", "review-roles.json", "pr.json", "pr-ci.json"):
            (self.fx.pkg / name).unlink()

        exit_code, report = self.collect()
        self.assertEqual((exit_code, report["stage"]), (1, "collect_review_evidence"))
        path = self.fx.pkg / "run.json"
        self.assertTrue(path.is_file(), "the collector must materialize the pinned run")
        content = path.read_bytes()
        run = json.loads(content)
        self.assertEqual((run["baseSha"], run["headSha"]), (self.fx.base, self.fx.head))
        self.assertEqual(run["testPatchSha256"], self.fx.test_patch_sha)
        self.assertEqual(run["candidatePatchSha256"], hashlib.sha256(
            self.fx.git("diff", self.fx.base, self.fx.head).encode()).hexdigest())
        first_stat = path.stat()

        self.assertEqual(self.collect(), (exit_code, report))
        self.assertEqual(path.read_bytes(), content)
        self.assertEqual(path.stat().st_mtime_ns, first_stat.st_mtime_ns)
        self.assertEqual(self.fx.git("status", "--porcelain"), "")


    def assert_stage(self, expected, *args, exit_code=1, **options):
        code, report = self.collect(*args, **options)
        self.assertEqual((code, report["stage"]), (exit_code, expected), report)
        return report

    def test_waits_for_test_patch_without_touching_package(self):
        for name in ("run.json", "test-only.patch"):
            (self.fx.pkg / name).unlink()
        before = set(self.fx.pkg.iterdir())

        self.assert_stage("prepare_test_patch")
        self.assertEqual(set(self.fx.pkg.iterdir()), before)

    def test_resumes_through_approval_interruption_and_publication_confirmation(self):
        pr = self.fx.pkg / "pr.json"
        ci = self.fx.pkg / "pr-ci.json"
        pr_bytes, ci_bytes = pr.read_bytes(), ci.read_bytes()
        pr.unlink()
        ci.unlink()
        run = self.fx.pkg / "run.json"
        original_manifest = run.read_bytes()

        self.assert_stage("await_approval", "--begin-publication")
        self.assert_stage("invalid_approval", "--approve-sha", self.fx.base)
        self.assertFalse((self.fx.pkg / "publication-approval.json").exists())
        self.assert_stage("ready_to_publish", "--approve-sha", self.fx.head)
        self.assert_stage("ready_to_publish")
        self.assert_stage("publish_exact_sha", "--begin-publication", exit_code=0)
        self.assert_stage("reconcile_publication")
        self.assert_stage("reconcile_publication", "--begin-publication")
        pr.write_bytes(pr_bytes)
        report = self.assert_stage("verify_publication", "--begin-publication")
        self.assertIn("EVIDENCE_MISSING", report["postPublish"]["failure_codes"])
        ci.write_bytes(ci_bytes)
        self.assert_stage("complete", exit_code=0)
        self.assertEqual(run.read_bytes(), original_manifest)

    def test_head_change_rejects_both_the_new_candidate_and_a_stale_retry(self):
        (self.fx.pkg / "pr.json").unlink()
        self.assert_stage("ready_to_publish", "--approve-sha", self.fx.head)
        old_package = {path.name: path.read_bytes() for path in self.fx.pkg.iterdir()}
        self.fx.write("extra.txt", "a later candidate")
        new_head = self.fx.commit("next candidate")

        self.assert_stage("stale_snapshot", "--begin-publication", candidate=new_head)
        self.assert_stage("stale_snapshot", "--begin-publication")
        self.assertEqual({path.name: path.read_bytes() for path in self.fx.pkg.iterdir()}, old_package)

    def test_passing_ci_without_independent_evidence_never_records_approval(self):
        roles = self.fx.pkg / "review-roles.json"
        saved_roles = roles.read_bytes()
        roles.unlink()

        code, ci = self.fx.check("post-publish")
        self.assertEqual(code, 0, ci)
        passed = {item["check"] for item in ci["checks"] if item["status"] == "pass"}
        self.assertTrue({"pr_head", "ci", "ci_steps"} <= passed, ci)
        self.assertFalse(roles.exists())

        for operation in (("--approve-sha", self.fx.head), ("--begin-publication",)):
            with self.subTest(operation=operation):
                report = self.assert_stage("collect_review_evidence", *operation)
                self.assertIn("VERIFIER_MISSING", report["prePublish"]["failure_codes"])
        self.assertFalse((self.fx.pkg / "publication-approval.json").exists())
        self.assertFalse((self.fx.pkg / "publication-started.json").exists())

        roles.write_bytes(saved_roles)
        report = self.assert_stage("complete", "--approve-sha", self.fx.head, exit_code=0)
        self.assertTrue(report["prePublish"]["ok"])
        self.assertEqual(report["postPublish"], ci)

    def test_rechecks_changed_evidence_before_consuming_approval(self):
        (self.fx.pkg / "pr.json").unlink()
        self.assert_stage("ready_to_publish", "--approve-sha", self.fx.head)
        with (self.fx.pkg / "verification.md").open("a", encoding="utf-8") as handle:
            handle.write("Unexpected report edit\n")

        report = self.assert_stage("collect_review_evidence", "--begin-publication")
        self.assertIn("REPORT_HASH_MISMATCH", report["prePublish"]["failure_codes"])
        self.assertFalse((self.fx.pkg / "publication-started.json").exists())

    def test_approval_is_bound_to_the_test_scope_and_never_rewritten(self):
        (self.fx.pkg / "pr.json").unlink()
        self.assert_stage("ready_to_publish", "--approve-sha", self.fx.head)
        approval = self.fx.pkg / "publication-approval.json"
        before = approval.read_bytes()
        result = self.assert_stage("invalid_approval", "--tests", RED_TEST)
        self.assertTrue(result["prePublish"]["ok"])
        self.assertEqual(approval.read_bytes(), before)

    def test_concurrent_claims_issue_only_one_publication_handoff(self):
        (self.fx.pkg / "pr.json").unlink()
        self.assert_stage("ready_to_publish", "--approve-sha", self.fx.head)
        command = self.command("--begin-publication")
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as first:
            with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as second:
                results = []
                for process in (first, second):
                    stdout, stderr = process.communicate(timeout=30)
                    self.assertTrue(stdout, stderr)
                    results.append((process.returncode, json.loads(stdout)["stage"]))
        self.assertCountEqual(results, [(0, "publish_exact_sha"), (1, "reconcile_publication")])


    def test_new_independent_report_requires_a_new_approval(self):
        (self.fx.pkg / "pr.json").unlink()
        self.assert_stage("ready_to_publish", "--approve-sha", self.fx.head)
        self.fx.write_report("verifier", "Revised independent assessment for the same commit.\n")
        roles_path = self.fx.pkg / "review-roles.json"
        roles_path.write_text(json.dumps(self.fx.roles), encoding="utf-8")

        report = self.assert_stage("invalid_approval", "--begin-publication")
        self.assertTrue(report["prePublish"]["ok"])
        self.assertFalse((self.fx.pkg / "publication-started.json").exists())


    def test_stale_pr_receipt_never_produces_a_handoff_or_completion(self):
        self.fx.pr["headRefOid"] = self.fx.base
        self.fx.save()
        report = self.assert_stage("verify_publication", "--approve-sha", self.fx.head)
        self.assertIn("STALE_SHA", report["postPublish"]["failure_codes"])
        self.assertEqual(self.assert_stage("verify_publication", "--begin-publication"), report)
        self.assertFalse((self.fx.pkg / "publication-started.json").exists())

    def test_malformed_approval_leaves_the_package_untouched(self):
        approval = self.fx.pkg / "publication-approval.json"
        approval.write_text("partial JSON {", encoding="utf-8")
        before = {path.name: path.read_bytes() for path in self.fx.pkg.iterdir()}

        report = self.assert_stage("invalid_input", "--begin-publication", exit_code=2)
        self.assertIn("publication-approval.json", report["error"])
        self.assertEqual({path.name: path.read_bytes() for path in self.fx.pkg.iterdir()}, before)

    def test_imported_pr_receipt_survives_interrupted_receipt_recovery(self):
        pr = self.fx.pkg / "pr.json"
        ci = self.fx.pkg / "pr-ci.json"
        pr_bytes, ci_bytes = pr.read_bytes(), ci.read_bytes()
        ci.unlink()

        self.assert_stage("verify_publication", "--approve-sha", self.fx.head)
        pr.unlink()
        self.assert_stage("reconcile_publication", "--begin-publication")
        pr.write_bytes(pr_bytes)
        ci.write_bytes(ci_bytes)
        self.assert_stage("complete", exit_code=0)
        pr.unlink()
        self.assert_stage("reconcile_publication", "--begin-publication")

    def test_non_object_publication_receipt_names_the_unusable_file(self):
        for name in ("pr.json", "pr-ci.json"):
            with self.subTest(name=name):
                receipt = self.fx.pkg / name
                original = receipt.read_bytes()
                receipt.write_text("[]", encoding="utf-8")
                try:
                    report = self.assert_stage("invalid_input", "--approve-sha", self.fx.head, exit_code=2)
                    self.assertIn(name, report["error"])
                finally:
                    receipt.write_bytes(original)

    def test_accepts_utf8_bom_in_saved_json_records(self):
        records = [self.fx.pkg / name for name in ("run.json", "review-roles.json", "pr.json", "pr-ci.json")]
        saved = {path: BOM_UTF8 + path.read_bytes() for path in records}
        for path, data in saved.items():
            path.write_bytes(data)

        exit_code, report = self.collect()
        self.assertEqual(report["stage"], "await_approval", report)
        self.assertEqual(exit_code, 1)
        self.assert_stage("complete", "--approve-sha", self.fx.head, exit_code=0)
        self.assertEqual({path: path.read_bytes() for path in records}, saved)

    def test_utf8_bom_change_still_invalidates_role_approval(self):
        (self.fx.pkg / "pr.json").unlink()
        self.assert_stage("ready_to_publish", "--approve-sha", self.fx.head)
        roles = self.fx.pkg / "review-roles.json"
        roles.write_bytes(BOM_UTF8 + roles.read_bytes())

        report = self.assert_stage("invalid_approval", "--begin-publication")
        self.assertTrue(report["prePublish"]["ok"])
        self.assertFalse((self.fx.pkg / "publication-started.json").exists())
