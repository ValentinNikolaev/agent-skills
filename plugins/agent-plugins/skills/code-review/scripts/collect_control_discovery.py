"""Find a named unittest or Go control on two clean Git revisions.

Usage:
  python -I collect_control_discovery.py --repo DIR --base-sha SHA
      --candidate-sha SHA --test TEST_ID [--import-root DIR]

Creates two temporary Git checkouts and removes them after discovery. Writes
the discovery record as JSON to stdout and collection errors to stderr.
Exits 0 when both revisions provide the test, 1 when either does not, and 2
when the input is invalid or collection fails.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from go_test_evidence import GO_TEST_ID, parse_events

LOAD_TEST = """
import inspect
import json
import sys
import unittest
from pathlib import Path

root = Path.cwd()
imports = (root / sys.argv[1]).resolve()
if not imports.is_relative_to(root) or not imports.is_dir():
    sys.exit("test import root must be a directory inside the checkout")
sys.path[:0] = [str(imports), str(root)]
loader = unittest.TestLoader()
test = loader.loadTestsFromName(sys.argv[2])
while isinstance(test, unittest.TestSuite) and len(list(test)) == 1:
    test = next(iter(test))
source = None
if not loader.errors and isinstance(test, unittest.TestCase) and test.id() == sys.argv[2]:
    path = Path(inspect.getfile(type(test))).resolve()
    if path.is_relative_to(root):
        source = path.relative_to(root).as_posix()
print(json.dumps(source))
"""


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], encoding="utf-8").strip()


def load_unittest(checkout, import_root, test):
    # Keep test imports in the child process. Do not execute the test body.
    cmd = [sys.executable, "-I", "-B", "-c", LOAD_TEST, import_root, test]
    result = subprocess.run(cmd, cwd=checkout, capture_output=True, encoding="utf-8", check=True)
    lines = result.stdout.splitlines()
    if not lines:
        raise ValueError("the unittest loader produced no discovery result")
    source = json.loads(lines[-1])
    if source is not None and not isinstance(source, str):
        raise ValueError("the unittest loader returned an invalid source path")
    return bool(source and git(checkout, "ls-files", "--", f":(literal){source}"))


def run_go_control(checkout, import_root, test):
    checkout = checkout.resolve()
    module = (checkout / import_root).resolve()
    if not module.is_relative_to(checkout) or not module.is_dir():
        raise ValueError("Go module directory must be inside the checkout")
    package, name = test.split("::", 1)
    listed = subprocess.run(["go", "list", "-json", package], cwd=module, capture_output=True,
                            encoding="utf-8", check=True)
    metadata = json.loads(listed.stdout)
    directory = Path(metadata["Dir"]).resolve()
    files = metadata.get("TestGoFiles", []) + metadata.get("XTestGoFiles", [])
    for file in files:
        source = (directory / file).resolve()
        if not source.is_relative_to(checkout):
            return False
        if not git(checkout, "ls-files", "--", f":(literal){source.relative_to(checkout).as_posix()}"):
            return False
    if not files:
        return False
    selection = "/".join(f"^{re.escape(part)}$" for part in name.split("/"))
    cmd = ["go", "test", "-json", "-count=1", "-run", selection, package]
    result = subprocess.run(cmd, cwd=module, capture_output=True, encoding="utf-8", check=False)
    if not result.stdout and result.stderr:
        raise ValueError(result.stderr.strip())
    outcomes, _ = parse_events(result.stdout.split("\n"), result.returncode)
    return result.returncode == 0 and outcomes.get(test) == "ok"


def discover(repo, sha, import_root, test, *, go=False):
    with tempfile.TemporaryDirectory(prefix="review-control-") as directory:
        checkout = Path(directory) / "checkout"
        git(repo, "clone", "--quiet", "--shared", "--no-checkout", "--", str(repo), str(checkout))
        git(checkout, "checkout", "--quiet", "--detach", sha)
        if git(checkout, "rev-parse", "HEAD") != sha or git(checkout, "status", "--porcelain"):
            raise ValueError(f"{sha}: discovery requires a clean checkout at the exact SHA")
        available = (run_go_control if go else load_unittest)(checkout, import_root, test)
        status = git(checkout, "status", "--porcelain")
        if status or git(checkout, "rev-parse", "HEAD") != sha:
            raise ValueError(f"{sha}: the checkout changed during discovery")
        return {"sha": sha, "gitStatus": status, "testIds": [test] if available else []}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--candidate-sha", required=True)
    parser.add_argument("--test", required=True, metavar="TEST_ID")
    parser.add_argument("--import-root", default=".", help="checkout-relative Python import root or Go module directory")
    args = parser.parse_args(argv)
    revisions = (args.base_sha, args.candidate_sha)
    if len(set(revisions)) != 2 or any(not re.fullmatch(r"[0-9a-f]{40}", sha) for sha in revisions):
        parser.error("base and candidate must be distinct full commit SHAs")
    go = bool(GO_TEST_ID.fullmatch(args.test))
    if not go and not re.fullmatch(r"(?:[^\W\d]\w*\.){2,}[^\W\d]\w*", args.test):
        parser.error("--test requires a unittest ID or a Go import/path::TestName[/subtest] ID")
    try:
        rows = [discover(args.repo.resolve(), sha, args.import_root, args.test, go=go) for sha in revisions]
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(getattr(error, "stderr", None) or str(error), file=sys.stderr)
        return 2
    print(json.dumps({"schema": 1, "test": args.test, "revisions": rows}, indent=2))
    return 0 if all(row["testIds"] for row in rows) else 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        getattr(stream, "reconfigure", lambda **_: None)(encoding="utf-8", errors="replace")
    sys.exit(main())
