"""Assemble and resume a local, SHA-bound review evidence package.

Create run.json from a committed candidate and the package's test-only.patch,
or resume an existing run. Reuse verify_review_evidence.py for both gates.
Writes only new metadata files in the package and prints one JSON status.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from go_test_evidence import GO_TEST_ID


VALIDATOR = Path(__file__).with_name("verify_review_evidence.py")
SHA = re.compile(r"[0-9a-f]{40}")
APPROVAL = "publication-approval.json"
STARTED = "publication-started.json"


class InputError(Exception):
    """The package or repository could not be read safely."""


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=False)


def read_record(path):
    try:
        record = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        if path.is_symlink():
            raise InputError(f"{path.name} is a dangling symlink") from None
        return None
    except (OSError, ValueError) as error:
        raise InputError(f"{path.name}: {error}") from error
    if not isinstance(record, dict):
        raise InputError(f"{path.name} must contain a JSON object")
    return record


def create_record(path, record):
    """Publish a complete file once, including when two collectors race."""
    with tempfile.TemporaryDirectory(dir=path.parent) as scratch:
        temporary = Path(scratch) / path.name
        temporary.write_bytes((json.dumps(record, indent=2) + "\n").encode())
        try:
            if os.name == "nt":
                # Windows rename fails if another writer already published the record.
                os.rename(temporary, path)
            else:
                os.link(temporary, path)
        except FileExistsError:
            return False
    return True


def file_digest(path):
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except FileNotFoundError:
        return None


def current_head(repo):
    result = git(repo, "rev-parse", "--verify", "HEAD")
    if result.returncode:
        raise InputError("repository has no readable HEAD")
    return result.stdout.decode().strip()


def load_run(args, go):
    path = args.package / "run.json"
    run = read_record(path)
    if run is not None:
        return run, None
    test_digest = file_digest(args.package / "test-only.patch")
    if test_digest is None:
        return None, "prepare_test_patch"
    if go:
        log_hashes = {kind: file_digest(args.package / f"{kind}.log") for kind in ("red", "green")}
        if None in log_hashes.values():
            return None, "collect_review_evidence"
    patch = git(args.repo, "diff", "--no-ext-diff", args.base_sha, args.candidate_sha)
    if patch.returncode:
        raise InputError("could not read the pinned candidate diff")
    run = {
        "schemaVersion": 1,
        "baseSha": args.base_sha,
        "headSha": args.candidate_sha,
        "testPatchSha256": test_digest,
        "candidatePatchSha256": hashlib.sha256(patch.stdout).hexdigest(),
        "artifacts": {"testPatch": "test-only.patch", "red": "red.log", "green": "green.log",
                      "review": "review.md", "pr": "pr.json"},
    }
    if go:
        run["logSha256"] = log_hashes
    return (run if create_record(path, run) else read_record(path)), None


def verify(args, phase):
    command = [
        sys.executable, "-I", "-B", str(VALIDATOR), phase,
        "--package", str(args.package), "--repo", str(args.repo),
        "--candidate-sha", args.candidate_sha,
    ]
    if phase == "pre-publish":
        command.extend(["--tests", *args.tests, "--expect-red", *args.expect_red])
    result = subprocess.run(command, capture_output=True, encoding="utf-8", check=False)
    try:
        report = json.loads(result.stdout)
    except ValueError as error:
        raise InputError(f"evidence validator exited {result.returncode} without a JSON report") from error
    if result.returncode not in (0, 1):
        raise InputError(report.get("error", f"evidence validator exited {result.returncode}"))
    return result.returncode == 0, report


def collect(args, status):
    if current_head(args.repo) != args.candidate_sha:
        return "stale_snapshot"
    base_commit = git(args.repo, "rev-parse", "--verify", f"{args.base_sha}^{{commit}}")
    if base_commit.returncode or base_commit.stdout.decode().strip() != args.base_sha:
        raise InputError("base must name a commit object")
    if git(args.repo, "merge-base", "--is-ancestor", args.base_sha, args.candidate_sha).returncode:
        raise InputError("base must be a commit and an ancestor of the candidate")
    if args.approve_sha is not None and args.approve_sha != args.candidate_sha:
        return "invalid_approval"

    go = all(GO_TEST_ID.fullmatch(test) for test in args.tests)
    run, stage = load_run(args, go)
    if stage is not None:
        return stage
    if (run.get("baseSha"), run.get("headSha")) != (args.base_sha, args.candidate_sha):
        return "stale_snapshot"

    roles_path = args.package / "review-roles.json"
    roles_digest = file_digest(roles_path)
    pre_ok, status["prePublish"] = verify(args, "pre-publish")
    if current_head(args.repo) != args.candidate_sha:
        return "stale_snapshot"
    if read_record(args.package / "run.json") != run or file_digest(roles_path) != roles_digest:
        return "evidence_changed"
    if not pre_ok or roles_digest is None:
        return "collect_review_evidence"

    scope = {
        "schemaVersion": 1, "baseSha": args.base_sha, "candidateSha": args.candidate_sha,
        "testPatchSha256": run.get("testPatchSha256"), "candidatePatchSha256": run.get("candidatePatchSha256"),
        "rolesSha256": roles_digest, "tests": sorted(args.tests), "expectRed": sorted(args.expect_red),
    }
    if go:
        scope["logSha256"] = run["logSha256"]
    approval_path = args.package / APPROVAL
    if args.approve_sha is not None:
        create_record(approval_path, scope)
    approval = read_record(approval_path)
    if approval is None:
        return "await_approval"
    if approval != scope:
        return "invalid_approval"

    started_path = args.package / STARTED
    started = read_record(started_path)
    if started is not None and started != scope:
        return "invalid_approval"

    pr_path = args.package / (run.get("artifacts") or {}).get("pr", "pr.json")
    pr = read_record(pr_path)
    if pr is not None:
        if pr.get("headRefOid") == args.candidate_sha and started is None:
            create_record(started_path, scope)
            if read_record(started_path) != scope:
                return "invalid_approval"
        post_ok, status["postPublish"] = verify(args, "post-publish")
        if current_head(args.repo) != args.candidate_sha:
            return "stale_snapshot"
        if read_record(args.package / "run.json") != run or file_digest(roles_path) != roles_digest:
            return "evidence_changed"
        return "complete" if post_ok else "verify_publication"

    if started is not None:
        return "reconcile_publication"
    if not args.begin_publication:
        return "ready_to_publish"
    if create_record(started_path, scope):
        return "publish_exact_sha"
    return "reconcile_publication" if read_record(started_path) == scope else "invalid_approval"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Collect and resume a review evidence package using local files.")
    parser.add_argument("--package", required=True, type=Path, help="directory holding test-only.patch and evidence")
    parser.add_argument("--repo", type=Path, default=Path("."), help="Git checkout at the candidate commit")
    parser.add_argument("--base-sha", required=True, help="full base commit SHA")
    parser.add_argument("--candidate-sha", required=True, help="full candidate commit SHA")
    parser.add_argument("--tests", nargs="+", required=True, metavar="TEST_ID")
    parser.add_argument("--expect-red", nargs="+", required=True, metavar="TEST_ID=TEXT")
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--approve-sha", help="record explicit human authorization for this full SHA")
    operation.add_argument("--begin-publication", action="store_true", help="claim the publication handoff once")
    args = parser.parse_args(argv)
    status = {"schemaVersion": 1, "baseSha": args.base_sha, "candidateSha": args.candidate_sha}
    try:
        if not (SHA.fullmatch(args.base_sha) and SHA.fullmatch(args.candidate_sha)):
            raise InputError("base and candidate must be full 40-hex commit SHAs")
        status["stage"] = collect(args, status)
    except (InputError, OSError, ValueError, TypeError, AttributeError) as error:
        status.update(stage="invalid_input", error=str(error))
    print(json.dumps(status, indent=2))
    if status["stage"] == "invalid_input":
        return 2
    return 0 if status["stage"] in {"publish_exact_sha", "complete"} else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
