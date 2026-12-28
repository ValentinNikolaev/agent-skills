"""Check a review evidence package before and after publication.

Usage:
  verify_review_evidence.py pre-publish  --package DIR [--repo DIR] [--roles FILE]
                            --candidate-sha SHA --tests TEST_ID ...
                            --expect-red TEST_ID=TEXT ...
  verify_review_evidence.py post-publish --package DIR [--repo DIR] [--roles FILE]
  verify_review_evidence.py all          (both phases)

The package directory holds run.json, the red/green logs, the test and candidate patches,
the review reports, pr.json and pr-ci.json. An optional roles file (default
<package>/review-roles.json) records the reviewer and verifier sessions separately. Without
it, the reviewer is derived from run.json and the review.md scope line, and no verifier
record exists. Leaves the source package and repository untouched. Prints one JSON object to stdout and exits 0
when every check passes, 1 when a check fails, 2 on unusable input. A failure carries a
stable code, so a skipped step, a missing file, equal role IDs and a stale SHA stay
distinguishable. The tool proves that recorded evidence is consistent; it does not run the
tests and cannot prove that a report is correct.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import posixpath
import re
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shared_overlay_rules as overlay_rules
from go_test_evidence import GO_TEST_ID, GoEvidenceError, parse_events

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
HEADER_RE = re.compile(r"(?:^|\s)HEAD=([0-9a-f]{40})(?=\s|$)")
TEST_ID = r"(?:[^\W\d]\w*\.){2,}[^\W\d]\w*"
TEST_LABEL = rf"(\w+) \(({TEST_ID})\)"
TEST_OUTCOME = (
    r"ok|FAIL|ERROR|expected failure|unexpected success|"
    r"""skipped (?:'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")"""
)
TEST_LINE_RE = re.compile(rf"^{TEST_LABEL}( \.\.\. ({TEST_OUTCOME})?)?$")
SHORT_LABEL_RE = re.compile(
    r"((?:FAIL|ERROR): |  )?(?!(?:setUp|tearDown)(?:Class|Module) )"
    r"(\w+) \(((?:[^\W\d]\w*\.)+[^\W\d]\w*)\)(?=$| \.\.\. | [\[(])"
)
SUBTEST_LINE_RE = re.compile(rf"^  {TEST_LABEL} [\[\(].*?[\]\)]( \.\.\. ({TEST_OUTCOME})?)?$")
DESCRIPTION_RESULT_RE = re.compile(rf"^.+ \.\.\. ({TEST_OUTCOME})$")
DIAGNOSTIC_TEST_LINE_RE = re.compile(rf"^{TEST_LABEL} \.\.\. .+$")
BARE_TEST_OUTCOME_RE = re.compile(rf"(?:{TEST_OUTCOME})")
BLOCK_RE = re.compile(rf"^(FAIL|ERROR): (\w+) \(({TEST_ID})\)$")
FAILURE_TITLE_RE = re.compile(
    rf"(?:FAIL|ERROR): (?:{TEST_LABEL}(?: [\[\(].*[\]\)])?"
    r"|(?:setUpClass|tearDownClass|setUpModule|tearDownModule) \([\w.]+\))"
)
SUMMARY_RE = re.compile(r"Ran ([0-9]+) tests? in [0-9.]+s")
SUMMARY_STATUS_RE = re.compile(r"(?:OK|FAILED|NO TESTS RAN)(?: \([^\r\n]*\))?")
SUMMARY_FAILURES_RE = re.compile(r"(?:\(|, )(?:failures|errors)=([0-9]{1,9})(?=[,)])")
EXIT_RE = re.compile(r"exit=(-?[0-9]{1,10})(?:[ \t]+[A-Za-z_]\w*=\S+)*")
FAILURE_SEPARATOR = "=" * 70
SUMMARY_SEPARATOR = "-" * 70
FAILING_OUTCOMES = {"FAIL", "ERROR", "unexpected success"}
ROLE_FIELDS = ("depth", "model", "effort", "session", "sha")
DECISION_RE = re.compile(r"^Decision: (CR-\d+) (CONFIRMED|PLAUSIBLE|REFUTED)$", re.M)
CANDIDATE_RE = re.compile(r"^Candidate: (CR-\d+)$", re.M)


class Input(Exception):
    """The package or an argument cannot be read at all (exit 2)."""


class Report:
    def __init__(self):
        self.checks = []
        self.limits = []

    def add(self, check, status, detail, code=None):
        self.checks.append({"check": check, "status": status, "code": code, "detail": detail})

    def ok(self, check, detail):
        self.add(check, "pass", detail)

    def fail(self, check, code, detail):
        self.add(check, "fail", detail, code)

    def skip(self, check, detail):
        self.add(check, "skip", detail)

    @property
    def failures(self):
        return [c for c in self.checks if c["status"] == "fail"]


def load_json(path, *, require_object=False):
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None
    except (ValueError, OSError) as error:
        raise Input(f"{path}: unreadable JSON ({error})")
    if require_object and not isinstance(value, dict):
        raise Input(f"{path}: expected a JSON object")
    return value


def git(repo, *args, env=None, data=None):
    result = subprocess.run(["git", "-C", str(repo), *args], input=data, env=env, capture_output=True, check=False)
    return result.returncode, result.stdout


def git_text(repo, *args):
    code, out = git(repo, *args)
    return out.decode("utf-8", "replace").strip() if code == 0 else None


def tree_file(repo, rev, path):
    code, out = git(repo, "ls-tree", "--full-tree", "-z", rev, "--", f":(literal){path}")
    if code == 0 and out:
        mode, _, object_id = out.split(b"\t", 1)[0].decode().split()
        return mode, object_id
    return None


def read_evidence(report, check, package, name):
    """Return the file's text or record EVIDENCE_MISSING."""
    path = package / name
    if not path.is_file():
        report.fail(check, "EVIDENCE_MISSING", f"{name} is not in the package")
        return None
    return path.read_text(encoding="utf-8", errors="replace")


def record_test_result(run, test, subtest, outcome):
    if subtest:
        if outcome in FAILING_OUTCOMES:
            run["subtests"][test] = "ERROR"
        else:
            run["subtests"].setdefault(test, "skipped")
    else:
        run["ambiguous"] |= test in run["tests"]
        run["tests"][test] = outcome


def capture_tail(lines):
    """Separate terminal wrapper exit markers from the runner's output."""
    end = len(lines)
    exits = []
    while end:
        line = lines[end - 1].strip()
        if marker := EXIT_RE.fullmatch(line):
            exits.append(int(marker[1]))
        elif line:
            break
        end -= 1
    return end, exits


def unittest_launcher_failure_order(lines):
    """Return whether the launcher failed and whether a test row preceded that evidence."""
    end, _ = capture_tail(lines)
    diagnostic = [line for line in lines[:end] if line.strip()]
    usage = False
    progress = False
    for raw, next_raw in zip(diagnostic, [*diagnostic[1:], ""]):
        match = TEST_LINE_RE.fullmatch(raw)
        if match and match[2].rsplit(".", 1)[1] == match[1]:
            progress = True
        # Traceback formatting has indentation and, for exception groups,
        # vertical borders. Result rows must match the original output.
        line = raw.lstrip(" \t|+")
        following = next_raw.lstrip(" \t|+")
        if (line in ("Traceback (most recent call last):", "Exception Group Traceback (most recent call last):")
                and following.startswith('File "') and following.endswith(", in _run_module_as_main")):
            return True, progress
        usage |= line.startswith("usage:")
        if usage and ": error:" in line:
            return True, progress
    return False, progress


def standalone_unittest_suite(lines):
    """Require the following capture to account for its own full suite and exit."""
    end, exits = capture_tail(lines)
    if len(exits) != 1:
        return False
    result = compatible_unittest_results(lines[:end], exits[0])
    return result is not None and bool(result["tests"]) and not result["ambiguous"]


def wrapper_run_boundary(lines, following):
    """Distinguish a new invocation from a header printed inside a traceback."""
    end, exits = capture_tail(lines)
    previous = lines[:end]
    _, _, _, status = unittest_summary(previous)
    next_summary, next_count, next_failed, next_status = unittest_summary(following)
    next_results = any(TEST_LINE_RE.fullmatch(line) for line in following[:next_summary])
    next_failures = any(unittest_failure_blocks(following[:next_summary]))
    previous_failures = any(unittest_failure_blocks(previous))
    if (previous_failures and next_status is not None and next_count != "0"
            and not next_failures and (not next_results or next_failed)):
        # The following footer reports the tests already seen in the current
        # run. A quoted header did not start a second unittest invocation.
        return False
    if status is not None and (status == end - 1 or standalone_unittest_suite(following)):
        # A new invocation cannot supply an omitted exit for this suite.
        return True
    if next_status is None:
        following_failed, following_progress = unittest_launcher_failure_order(following)
        if following_failed and not following_progress:
            return True
    if previous_failures:
        return False
    launcher_failed, progress = unittest_launcher_failure_order(lines)
    if launcher_failed:
        return not progress or standalone_unittest_suite(following)
    # Older captures can contain a short successful result with no suite footer.
    return exits == [0] and any(match and match[4] == "ok" for match in map(TEST_LINE_RE.fullmatch, previous))


def qualify_labels(lines):
    """Rewrite Python 3.10 test labels in the form that later versions print.

    Python 3.10 prints "test_x (module.Class)", later versions add ".test_x".
    It leaves no outcome for a test with a failed subtest, so such a capture
    stays ambiguous.
    """
    qualified = []
    for line in lines:
        match = SHORT_LABEL_RE.match(line)
        if match and match[3].rsplit(".", 1)[1] != match[2]:
            line = f"{line[:match.end(3)]}.{match[2]}{line[match.end(3):]}"
        qualified.append(line)
    return qualified


def parse_log(text, *, go=False):
    """Retry boundary detection with qualified labels if no invocation is readable."""
    lines = text.split("\n") if go else text.splitlines()
    runs = parse_runs(lines, go=go)
    if go or any(run["tests"] and not run["ambiguous"] for run in runs):
        return runs
    older = parse_runs(qualify_labels(lines))
    return older if any(run["tests"] and not run["ambiguous"] for run in older) else runs


def parse_runs(lines, *, go=False):
    """Split a capture into SHA-bound invocations and read their result sections."""
    runs, current, headers = [], None, []
    for index, line in enumerate(lines):
        metadata = line.split(" > ", 1)[0]
        status = re.search(r"(?<!\S)git_status=(.*)$", metadata)
        if status:
            metadata = metadata[:status.start()]
        heads = HEADER_RE.findall(metadata)
        if (heads and (line.startswith("HEAD=") or (line.startswith("[") and " cwd=" in line))
                and not DESCRIPTION_RESULT_RE.fullmatch(line)):
            headers.append((index, heads, status, metadata))
    ends = [index for index, _, _, _ in headers[1:]] + [len(lines)]
    for (index, heads, status, metadata), end in zip(headers, ends):
        output = lines[index + 1:end]
        if current is None or go or wrapper_run_boundary(current["output"], output):
            current = {"head": heads[0], "exit": None,
                       "status": status[1].strip().strip('"') if status else None, "ambiguous": len(heads) != 1,
                       "output": []}
            for key, label in (("patch_sha", "test_only_patch_sha256"), ("tree", "tree"),
                               ("session", "session"), ("run_id", "run_id")):
                values = re.findall(rf"(?<!\S){label}=(\S+)", metadata)
                current[key] = values[0] if len(values) == 1 else None
                current["ambiguous"] |= len(values) > 1
            runs.append(current)
        else:
            current["output"].append(lines[index])
        current["output"].extend(output)
    for run in runs:
        output = run.pop("output")
        end, exits = capture_tail(output)
        if exits:
            run["exit"] = exits[0]
            run["ambiguous"] |= len(exits) != 1
        lines = output[:end]
        if go:
            try:
                run["tests"], run["causes"] = parse_events(lines, run["exit"])
            except GoEvidenceError as error:
                run["error"] = error
                run["tests"], run["causes"] = {}, {}
            continue
        results = read_unittest_run(lines, run["exit"])
        # One wrapper log may contain invocations from different Python versions.
        if results["ambiguous"] or not results["tests"]:
            older = read_unittest_run(qualify_labels(lines), run["exit"])
            if older["tests"] and not older["ambiguous"]:
                results = older
        run["ambiguous"] |= results["ambiguous"]
        run["tests"] = results["tests"]
        run["causes"] = results["causes"]
    return runs


def read_unittest_run(lines, exit_code):
    results = compatible_unittest_results(lines, exit_code)
    if results is None:
        return parse_unittest_output(lines, exit_code, unittest_summary(lines))
    return results


def unittest_summaries(lines):
    """Yield possible runner footers from newest to oldest."""
    for index in range(len(lines) - 2, -1, -1):
        if lines[index] != SUMMARY_SEPARATOR or not (summary := SUMMARY_RE.fullmatch(lines[index + 1])):
            continue
        status_index = next((i for i in range(index + 2, len(lines)) if lines[i].strip()), None)
        if status_index is not None and SUMMARY_STATUS_RE.fullmatch(lines[status_index]):
            failures = sum(map(int, SUMMARY_FAILURES_RE.findall(lines[status_index])))
            yield index, summary[1], failures, status_index


def unittest_summary(lines):
    """Find the runner's final separator, test count and status."""
    return next(unittest_summaries(lines), (len(lines), None, None, None))


def unittest_failure_blocks(lines):
    """Yield the separators and traceback spans of complete failure blocks."""
    starts = []
    for index in range(len(lines) - 2):
        if lines[index] != FAILURE_SEPARATOR or not FAILURE_TITLE_RE.fullmatch(lines[index + 1]):
            continue
        for divider in range(index + 2, min(index + 4, len(lines))):
            if lines[divider] == SUMMARY_SEPARATOR:
                starts.append((index, divider + 1))
                break
    for (index, trace), (end, _) in zip(starts, starts[1:] + [(len(lines), None)]):
        yield index, lines[index + 1], lines[trace:end]


def matching_unittest_footer(lines, exit_code):
    """Match the runner's results to a footer and the observed wrapper exit."""
    if exit_code is None:
        return None
    for summary in unittest_summaries(lines):
        _, count, _, status = summary
        suite_failed = lines[status].startswith("FAILED")
        if suite_failed != (exit_code != 0):
            continue
        result = parse_unittest_output(lines, exit_code, summary)
        if not result["ambiguous"] and str(len(result["tests"])) == count:
            return result, status
    return None


def compatible_unittest_results(lines, exit_code):
    """Check that the matched suite is consistent with the rest of the capture."""
    matched = matching_unittest_footer(lines, exit_code)
    if matched is None:
        return None
    result, status = matched
    suffix = lines[status + 1:]
    if suffix:
        # A plausible footer can be diagnostic output. Check later result
        # rows and complete suites without trusting the selected footer alone.
        later = parse_unittest_output(suffix, 0, (len(suffix), None, None, None))
        shared = result["tests"].keys() & later["tests"].keys()
        changed = any(result["tests"][test] != later["tests"][test] for test in shared)
        later_suite = matching_unittest_footer(suffix, exit_code)
        different_suite = later_suite is not None and later_suite[0]["tests"] != result["tests"]
        later_failures = exit_code != 0 and any(unittest_failure_blocks(suffix))
        result["ambiguous"] = changed or (bool(shared) and later["ambiguous"]) or different_suite or later_failures
    return result


def parse_unittest_output(lines, exit_code, summary):
    summary_start, count, failures, _ = summary
    run = {"tests": {}, "subtests": {}, "causes": {}, "exit": exit_code, "ambiguous": False}
    results = lines[:summary_start]
    blocks = {}
    if run["exit"] != 0:
        blocks = {index: (header, trace) for index, header, trace in unittest_failure_blocks(results)}
    first_failure = None
    parent, pending = None, None
    separate_outcome = False
    needs_count = False
    for index, line in enumerate(results):
        if index in blocks:
            title = FAILURE_TITLE_RE.fullmatch(blocks[index][0])
            test = title[2]
            if test and (run["tests"].get(test) in FAILING_OUTCOMES
                         or run["subtests"].get(test) in FAILING_OUTCOMES):
                first_failure = index
                break
        if separate_outcome and BARE_TEST_OUTCOME_RE.fullmatch(line):
            previous = run["tests"].get(parent)
            if previous is None:
                record_test_result(run, parent, False, line)
            elif previous != line:
                run["ambiguous"] = True
            continue
        match = TEST_LINE_RE.fullmatch(line)
        sub = SUBTEST_LINE_RE.fullmatch(line)
        diagnostic = DIAGNOSTIC_TEST_LINE_RE.fullmatch(line)
        if pending and (outcome := DESCRIPTION_RESULT_RE.fullmatch(line)):
            record_test_result(run, *pending, outcome=outcome[1])
            needs_count |= bool(match or sub)
            separate_outcome = not pending[1]
            pending = None
            continue
        if pending and not pending[1] and " ... " in line and not (match or sub or diagnostic):
            separate_outcome = True
            pending = None
            continue
        pending = None
        if match:
            parent, separate_outcome = None, False
            if match[2].rsplit(".", 1)[1] == match[1]:
                parent = match[2]
                separate_outcome = match[3] is not None
                if match[4] is not None:
                    record_test_result(run, parent, False, match[4])
                elif match[3] is None:
                    pending = parent, False
        elif sub and parent == sub[2] and parent.rsplit(".", 1)[1] == sub[1]:
            separate_outcome = False
            if sub[4] is not None:
                record_test_result(run, parent, True, sub[4])
            elif sub[3] is None:
                pending = parent, True
        elif diagnostic:
            parent, separate_outcome = None, False
            if diagnostic[2].rsplit(".", 1)[1] == diagnostic[1]:
                parent, separate_outcome = diagnostic[2], True
    if first_failure is not None:
        confirmed = [(header, trace) for index, (header, trace) in blocks.items() if index >= first_failure]
        if failures is not None and len(confirmed) != failures:
            run["ambiguous"] = True
        for header, trace in confirmed:
            block = BLOCK_RE.fullmatch(header)
            if block and block[3].rsplit(".", 1)[1] == block[2]:
                run["ambiguous"] |= block[3] in run["causes"]
                run["causes"][block[3]] = {"kind": block[1], "text": "\n".join(trace)}
    for test, outcome in run.pop("subtests").items():
        if run["tests"].get(test) not in FAILING_OUTCOMES:
            run["tests"][test] = outcome
    if (count is not None or needs_count) and count != str(len(run["tests"])):
        run["ambiguous"] = True
    return run


def apply_test_patch(repo, base, patch):
    """Reconstruct exact post-images in a scratch Git index and object database."""
    objects = git_text(repo, "rev-parse", "--path-format=absolute", "--git-path", "objects")
    if not objects:
        return None, []
    with tempfile.TemporaryDirectory(prefix="review-test-patch-") as directory:
        scratch = Path(directory)
        database = scratch / "objects"
        database.mkdir()
        env = os.environ | {"GIT_INDEX_FILE": str(scratch / "index"), "GIT_OBJECT_DIRECTORY": str(database),
                            "GIT_ALTERNATE_OBJECT_DIRECTORIES": objects}
        if git(repo, "read-tree", base, env=env)[0] or git(
            repo, "apply", "--cached", "--whitespace=nowarn", "-", env=env, data=patch
        )[0]:
            return None, []
        tree_code, tree = git(repo, "write-tree", env=env)
        code, records = git(repo, "diff", "--cached", "--raw", "--no-abbrev", "--no-renames", "-z", base, env=env)
    if code or tree_code:
        return None, []
    fields = records.rstrip(b"\0").split(b"\0") if records else []
    files = []
    for header, path in zip(fields[::2], fields[1::2]):
        old_mode, new_mode, old_id, new_id, _ = header[1:].decode().split()
        before = None if old_mode == "000000" else (old_mode, old_id)
        after = None if new_mode == "000000" else (new_mode, new_id)
        files.append((os.fsdecode(path), before, after))
    return tree.decode().strip(), files


# --------------------------------------------------------------------------- roles

def parse_scope(text):
    lines = re.findall(r"^Scope:[ \t]*(.*)$", text or "", re.M)
    if len(lines) != 1:
        return {}
    scope = {}
    for key in ("depth", "verifier"):
        values = re.findall(rf"(?<!\S){key}=([^;\s]*)", lines[0].replace(";", " "))
        if len(values) == 1 and values[0]:
            scope[key] = values[0]
    return scope


def derive_roles(package, run):
    """Legacy packages: reviewer from run.json; no verifier record."""
    review = run.get("review") or {}
    receipt_name = review.get("dispatchReceipt")
    receipt = load_json(package / receipt_name) if receipt_name else None
    reviewer = {"model": review.get("model"), "effort": ((receipt or {}).get("result") or {}).get("effort"),
                "session": (run.get("orca") or {}).get("reviewSession"), "sha": review.get("reviewedHead"),
                "report": (run.get("artifacts") or {}).get("review", "review.md"),
                "reportSha256": review.get("reportSha256")}
    return {"legacy": True, "reviewer": reviewer, "verifier": None}


def load_recorded_roles(package, roles_path):
    path = Path(roles_path) if roles_path else package / "review-roles.json"
    data = load_json(path)
    if data is None and (roles_path or path.is_file()):
        raise Input(f"{path}: roles file not found or empty")
    if data is not None and not isinstance(data, dict):
        raise Input(f"{path}: roles record must be an object")
    if data is None:
        return None
    roles = data.get("roles")
    if not isinstance(roles, dict):
        raise Input(f"{path}: roles must be an object")
    return {"legacy": False, "reviewer": roles.get("reviewer"), "verifier": roles.get("verifier"),
            "candidates": data.get("candidates"), "root": path.parent, "candidate_sha": data.get("candidateSha")}


def check_role_sha(report, sha, candidate, field="candidateSha"):
    if not isinstance(sha, str) or not SHA_RE.fullmatch(sha):
        report.fail("roles", "ROLE_FIELD_MISSING", f"roles file requires a full {field}")
    elif sha != candidate:
        report.fail("roles", "STALE_SHA", f"roles file {field} differs from the publication candidate")


def same_artifact(left, right):
    return left is not None and right is not None and left.is_file() and right.is_file() and left.samefile(right)


def check_report(report, role_name, role, root, candidate, legacy):
    check = "roles"
    name = role.get("report")
    path = root / name if isinstance(name, str) and name else None
    if not path or not path.is_file():
        report.fail(check, "EVIDENCE_MISSING", f"{role_name} report {name!r} is not in the package")
        return path, None
    for field in ROLE_FIELDS:
        if legacy and field in ("depth", "effort"):
            continue
        if not isinstance(role.get(field), str) or not role[field].strip():
            report.fail(check, "ROLE_FIELD_MISSING", f"{role_name} has no {field}")
    if isinstance(role.get("sha"), str) and role["sha"] != candidate:
        report.fail(check, "STALE_SHA", f"{role_name} examined {role['sha'][:12]}, candidate is {candidate[:12]}")
    content = path.read_bytes()
    recorded_hash = role.get("reportSha256")
    if not isinstance(recorded_hash, str) or not SHA256_RE.fullmatch(recorded_hash):
        report.fail(check, "REPORT_HASH_MISSING", f"{role_name} report requires a SHA-256 hash")
    elif hashlib.sha256(content).hexdigest() != recorded_hash:
        report.fail(check, "REPORT_HASH_MISMATCH", f"{role_name} report differs from its recorded hash")
    text = content.decode("utf-8-sig", "replace").replace("\r\n", "\n")
    binding = f"Evidence: role={role_name}; session={role.get('session')}; sha={candidate}"
    evidence_lines = re.findall(r"^Evidence:.*$", text, re.M)
    if evidence_lines != [binding]:
        report.fail(check, "REPORT_BINDING_MISMATCH", f"{role_name} report requires its role, session and full SHA")
    return path, text


def check_roles(report, package, run, roles, base, candidate, red_trees, candidate_tree, tests, expectations, *, go=False):
    check = "roles"
    reviewer, verifier = roles["reviewer"], roles["verifier"]
    legacy = roles["legacy"]
    root = roles.get("root", package)
    if not isinstance(reviewer, dict):
        report.fail(check, "REVIEWER_MISSING", "no reviewer record")
        return
    review_path, review_text = check_report(report, "reviewer", reviewer, root, candidate, legacy)
    scope = parse_scope(review_text)
    if review_text is not None and (not scope.get("depth") or scope.get("verifier") not in ("inline", "independent")):
        report.fail(check, "REVIEW_SCOPE_INVALID", "review report requires one Scope line with unique depth and verifier")
    if not legacy and scope.get("depth") and scope["depth"] != reviewer.get("depth"):
        report.fail(check, "REVIEW_SCOPE_INVALID", "review report scope depth differs from the reviewer record")
    mode = verifier.get("mode") if isinstance(verifier, dict) else None
    if mode == "inline" or (legacy and scope.get("verifier") == "inline"):
        report.fail(check, "VERIFIER_INLINE", "verifier=inline: independent verification was not completed")
        return
    if not isinstance(verifier, dict):
        report.fail(check, "VERIFIER_MISSING", "no verifier record")
        return
    if mode != "independent":
        report.fail(check, "VERIFIER_MODE_MISSING", "the verifier record requires mode=independent")
    elif scope.get("verifier") == "inline":
        report.fail(check, "VERIFIER_MODE_MISMATCH", "roles say independent but the report scope says verifier=inline")
    check_role_sha(report, roles.get("candidate_sha"), candidate)
    if reviewer.get("session") and str(reviewer["session"]).strip().casefold() == str(verifier.get("session", "")).strip().casefold():
        report.fail(check, "ROLE_SESSION_COLLISION", "reviewer and verifier share one session ID")
    verify_path, verify_text = check_report(report, "verifier", verifier, root, candidate, legacy)
    if same_artifact(review_path, verify_path):
        report.fail(check, "ROLE_REPORT_COLLISION", "reviewer and verifier share one report artifact")
    decisions = DECISION_RE.findall(verify_text or "")
    decision_lines = re.findall(r"^Decision:.*$", verify_text or "", re.M)
    candidates = CANDIDATE_RE.findall(review_text or "")
    candidate_lines = re.findall(r"^Candidate:.*$", review_text or "", re.M)
    count = roles.get("candidates")
    if type(count) is not int or count < 0:
        report.fail(check, "ROLE_FIELD_MISSING", "roles file requires a nonnegative candidate count")
    elif (len(candidates) != count or len(candidate_lines) != count or len(decision_lines) != count
          or len(decisions) != count or len(dict(decisions)) != count or set(candidates) != dict(decisions).keys()):
        report.fail(check, "VERIFIER_DECISIONS_INVALID", "verifier report requires one final decision per candidate ID")
    elif all(outcome == "REFUTED" for _, outcome in decisions):
        artifacts = run.get("artifacts") or {}
        primary = [package / artifacts.get(kind, f"{kind}.log") for kind in ("red", "green")]
        check_replay(report, root, verifier, primary, base, candidate, run.get("testPatchSha256"),
                     red_trees, candidate_tree, tests, expectations, go=go)
    if not any(c["check"] == check or c["check"].startswith("verifier_") for c in report.failures):
        report.ok(check, "reviewer and verifier are separate sessions on the candidate SHA")


# --------------------------------------------------------------------------- tests

def check_shas(report, repo, run, candidate_arg):
    base, head = run.get("baseSha"), run.get("headSha")
    if not (isinstance(base, str) and SHA_RE.match(base) and isinstance(head, str) and SHA_RE.match(head)):
        report.fail("shas", "SHA_MALFORMED", "run.json baseSha/headSha are not 40-hex SHAs")
        return None, None, None
    candidate = candidate_arg or head
    if candidate != head:
        report.fail("shas", "STALE_SHA", f"candidate {candidate[:12]} differs from recorded head {head[:12]}")
    for name, sha in (("base", base), ("head", head)):
        if git(repo, "cat-file", "-e", f"{sha}^{{commit}}")[0] != 0:
            report.fail("shas", "SHA_UNKNOWN", f"{name} {sha[:12]} is not in the repository")
            return base, head, candidate
    if git(repo, "merge-base", "--is-ancestor", base, head)[0] != 0:
        report.fail("shas", "BASE_NOT_ANCESTOR", "base is not an ancestor of head")
    if not any(c["check"] == "shas" and c["status"] == "fail" for c in report.checks):
        report.ok("shas", f"base {base[:12]} is an ancestor of candidate {head[:12]}")
    return base, head, candidate


def check_patches(report, package, repo, run, base, head):
    check = "patches"
    name = (run.get("artifacts") or {}).get("testPatch", "test-only.patch")
    path = package / name
    if not path.is_file():
        report.fail(check, "EVIDENCE_MISSING", f"{name} is not in the package")
        return
    content = path.read_bytes()
    recorded = run.get("testPatchSha256")
    actual = hashlib.sha256(content).hexdigest()
    if not recorded:
        report.fail(check, "PATCH_HASH_MISSING", "run.json records no testPatchSha256")
    elif recorded != actual:
        report.fail(check, "PATCH_HASH_MISMATCH", "test patch differs from run.json testPatchSha256")
    tree, records = apply_test_patch(repo, base, content)
    if not records:
        report.fail(check, "TEST_PATCH_BASE_MISMATCH", "test patch does not produce file changes when applied to the base")
    for path, pre, post in records:
        if tree_file(repo, base, path) != pre:
            report.fail(check, "TEST_PATCH_BASE_MISMATCH", f"{path}: pre-image does not match the base mode and blob")
        if tree_file(repo, head, path) != post:
            report.fail(check, "TEST_PATCH_NOT_IN_CANDIDATE", f"{path}: post-image does not match the candidate mode and blob")
    candidate_hash = run.get("candidatePatchSha256")
    if candidate_hash:
        code, out = git(repo, "diff", base, head)
        if code != 0 or hashlib.sha256(out).hexdigest() != candidate_hash:
            report.fail(check, "CANDIDATE_PATCH_MISMATCH", "git diff base..head differs from candidatePatchSha256")
    if not any(c["check"] == check and c["status"] == "fail" for c in report.checks):
        report.ok(check, f"test patch hash and {len(records)} reconstructed file record(s) agree with base and candidate")
    return tree


def run_for(runs, sha):
    return [r for r in runs if r["head"] == sha]


def recorded_run(report, check, runs, sha, missing, *, go=False):
    matches = run_for(runs, sha)
    if not matches:
        report.fail(check, missing, f"log has no run at {sha}")
        return None
    if len(matches) != 1 or matches[0]["ambiguous"] or (go and len(runs) != 1):
        report.fail(check, "TEST_RUN_AMBIGUOUS", f"log has ambiguous run evidence at {sha}")
        return None
    run = matches[0]
    if error := run.get("error"):
        report.fail(check, error.code, str(error))
        return None
    return run


def check_red(report, check, text, base, test_patch_hash, red_trees, tests, expectations, *, go=False):
    red = recorded_run(report, check, parse_log(text, go=go), base, "RED_NOT_ON_BASE", go=go)
    if red is None:
        return
    failure_count = len(report.failures)
    if red["exit"] is None:
        report.fail(check, "RED_EXIT_MISSING", "base run records no exit code")
    elif red["exit"] == 0:
        report.fail(check, "RED_EXIT_ZERO", "base run exited with status zero")
    if red["status"] is None:
        report.fail(check, "RED_CHECKOUT_UNBOUND", "red log requires explicit checkout status")
    else:
        dirty = bool(red["status"])
        if dirty and not (red["patch_sha"] or red["tree"]):
            report.fail(check, "WORKTREE_HASH_MISSING", "dirty red run requires the test-only patch hash or patched base tree")
        if red["patch_sha"] and red["patch_sha"] != test_patch_hash:
            report.fail(check, "PATCH_HASH_MISMATCH", "red run's patch hash differs from the test patch")
        if red["tree"] and red["tree"] != red_trees["patched" if dirty else "base"]:
            expected = "the base with the test patch applied" if dirty else "the clean base"
            report.fail(check, "RED_TREE_MISMATCH", f"red run's recorded tree differs from {expected}")
    absent = [test for test in tests if test not in red["tests"]]
    if absent:
        report.fail(check, "TEST_NOT_RUN", f"named tests absent from the red run: {', '.join(absent)}")
        if not go and re.search(r"ImportError|ModuleNotFoundError|SyntaxError", text):
            report.fail(check, "RED_EXTRANEOUS_CAUSE", "the red run died on an import or syntax error")
    if go:
        check_go_skips(report, check, red, tests)
    failed = {test for test, outcome in red["tests"].items() if outcome in FAILING_OUTCOMES}
    if not failed:
        report.fail(check, "RED_NOT_RED", "no test failed on the base")
    if not expectations:
        report.fail(check, "RED_EXPECTATION_MISSING", "supply --expect-red NAME=TEXT for each expected failure")
    for test in sorted(failed):
        if go:
            diagnostics = red["causes"].get(test, [])
            if (test not in tests and not diagnostics
                    and any(child.startswith(test + "/") for child in failed & expectations.keys())):
                # Go propagates subtest failures to enclosing tests.
                continue
        else:
            cause = red["causes"].get(test, {})
            assertion = re.search(r"^AssertionError(?::[ \t]*(.*))?$", cause.get("text", ""), re.M)
            diagnostics = [assertion.group(1) or ""] if cause.get("kind") == "FAIL" and assertion else []
        if test not in tests or red["tests"][test] != "FAIL" or (not go and not diagnostics):
            report.fail(check, "RED_EXTRANEOUS_CAUSE", f"{test} did not fail on a named assertion")
        elif not expectations.get(test):
            if expectations:
                report.fail(check, "RED_EXPECTATION_MISSING", f"{test} has no expected assertion message")
        elif not diagnostics or any(expectations[test] not in message for message in diagnostics):
            report.fail(check, "RED_WRONG_CAUSE", f"{test} failed with a different assertion message")
    for test in sorted(expectations.keys() - failed):
        report.fail(check, "RED_NOT_RED", f"{test} was expected to fail on the base")
    if len(report.failures) == failure_count:
        report.ok(check, f"{len(failed & expectations.keys())} expected assertion failure(s) at base, exit {red['exit']}")


def check_go_skips(report, check, run, tests):
    skipped = [test for test in tests if run["tests"].get(test) == "skipped"]
    if skipped:
        report.fail(check, "GO_TEST_SKIPPED", f"named Go tests skipped: {', '.join(skipped)}")


def check_green(report, check, text, head, candidate_tree, tests, *, go=False):
    green = recorded_run(report, check, parse_log(text, go=go), head, "GREEN_NOT_ON_CANDIDATE", go=go)
    if green is None:
        return
    if go:
        check_go_skips(report, check, green, tests)
        absent = [test for test in tests if test not in green["tests"]]
        if absent:
            report.fail(check, "TEST_NOT_RUN", f"named tests absent from the candidate run: {', '.join(absent)}")
    bad = [test for test in tests if green["tests"].get(test) != "ok"]
    if bad or green["exit"] != 0 or FAILING_OUTCOMES.intersection(green["tests"].values()):
        report.fail(check, "GREEN_NOT_GREEN", f"candidate run: exit {green['exit']}, named tests not ok: {', '.join(bad) or 'none'}")
    elif green["status"] is None and not green["tree"]:
        report.fail(check, "GREEN_CHECKOUT_UNBOUND", "green log requires explicit clean status or the tested tree hash")
    elif green["status"] and not green["tree"]:
        report.fail(check, "WORKTREE_HASH_MISSING", "dirty green run requires the candidate tree hash")
    elif green["tree"] and green["tree"] != candidate_tree:
        report.fail(check, "GREEN_TREE_MISMATCH", "green run's recorded tree differs from the candidate tree")
    else:
        report.ok(check, f"all {len(tests)} named test(s) pass at the candidate SHA")


def read_go_log(report, package, run, kind, name):
    path = package / name
    if not path.is_file():
        report.fail(kind, "EVIDENCE_MISSING", f"{name} is not in the package")
        return None
    content = path.read_bytes()
    hashes = run.get("logSha256")
    expected = hashes.get(kind) if isinstance(hashes, dict) else None
    if not isinstance(expected, str) or not SHA256_RE.fullmatch(expected):
        report.fail(kind, "GO_LOG_HASH_MISSING", f"run.json requires logSha256.{kind}")
    elif expected != hashlib.sha256(content).hexdigest():
        report.fail(kind, "GO_LOG_HASH_MISMATCH", f"{name} differs from its recorded byte hash")
    else:
        return decode_go_log(report, kind, content)
    return None


def decode_go_log(report, check, content):
    try:
        return content.decode("utf-8-sig")
    except UnicodeError:
        report.fail(check, "GO_TEST_JSON_INVALID", "the captured go test log is not UTF-8")
        return None


def check_red_green(report, package, run, base, head, red_trees, candidate_tree, tests, expectations, *, go=False):
    artifacts = run.get("artifacts") or {}
    if go:
        red_text, green_text = (read_go_log(report, package, run, kind, artifacts.get(kind, f"{kind}.log"))
                                for kind in ("red", "green"))
    else:
        red_text = read_evidence(report, "red", package, artifacts.get("red", "red.log"))
        green_text = read_evidence(report, "green", package, artifacts.get("green", "green.log"))
    if not tests:
        report.fail("red", "TEST_NOT_NAMED", "pass --tests with exact test IDs")
        return
    if red_text is not None:
        check_red(report, "red", red_text, base, run.get("testPatchSha256"), red_trees, tests, expectations, go=go)
    if green_text is not None:
        check_green(report, "green", green_text, head, candidate_tree, tests, go=go)


def check_control_discovery(report, check, root, entry, test, base, head):
    name = entry.get("discovery")
    if not isinstance(name, str) or not name.strip() or not (root / name).is_file():
        report.fail(check, "VERIFIER_CONTROL_DISCOVERY_MISSING", "control requires a saved test discovery record")
        return False
    content = (root / name).read_bytes()
    if entry.get("discoverySha256") != hashlib.sha256(content).hexdigest():
        report.fail(check, "VERIFIER_CONTROL_DISCOVERY_HASH_MISMATCH", "control discovery differs from its recorded hash")
        return False
    try:
        discovery = json.loads(content)
    except ValueError:
        discovery = None
    if (not isinstance(discovery, dict) or discovery.get("schema") != 1
            or discovery.get("test") != test or not isinstance(discovery.get("revisions"), list)):
        report.fail(check, "VERIFIER_CONTROL_DISCOVERY_INVALID", "control discovery must record the exact test and revisions")
        return False
    rows = discovery["revisions"]
    if (len(rows) != 2 or not all(isinstance(row, dict) for row in rows)
            or {row.get("sha") for row in rows if isinstance(row.get("sha"), str)} != {base, head}
            or any(row.get("gitStatus") != "" for row in rows)):
        report.fail(check, "VERIFIER_CONTROL_DISCOVERY_INVALID", "control discovery must record two clean checkouts at the exact SHAs")
        return False
    available = True
    for row in rows:
        if row.get("testIds") != [test]:
            report.fail(check, "VERIFIER_CONTROL_NOT_DISCOVERED", f"{test} is unavailable at {row['sha']}")
            available = False
    return available


def check_replay(report, root, verifier, primary, base, head, test_patch_hash, red_trees, candidate_tree, tests,
                 expectations, *, go=False):
    replay = verifier.get("replay")
    session = verifier.get("session")
    paths = list(primary)
    run_ids = set()
    for kind in ("red", "green", "control"):
        check = f"verifier_{kind}"
        entry = replay.get(kind) if isinstance(replay, dict) else None
        name = entry.get("log") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not name.strip():
            report.fail(check, "VERIFIER_REPLAY_MISSING", f"verifier replay lacks a {kind} log record")
            continue
        path = root / name
        if not path.is_file():
            report.fail(check, "EVIDENCE_MISSING", f"{path} is not in the package")
            continue
        if any(same_artifact(path, previous) for previous in paths):
            report.fail(check, "VERIFIER_REPLAY_ALIAS", f"{kind} replay reuses another log artifact")
            continue
        paths.append(path)
        content = path.read_bytes()
        if entry.get("logSha256") != hashlib.sha256(content).hexdigest():
            report.fail(check, "VERIFIER_REPLAY_HASH_MISMATCH", f"{kind} replay requires the exact log SHA-256")
        text = decode_go_log(report, check, content) if go else content.decode("utf-8-sig", "replace")
        if text is None:
            continue
        runs = parse_log(text, go=go)
        if kind == "control":
            test = entry.get("test")
            targets = ((base, entry.get("baseRunId")), (head, entry.get("candidateRunId")))
            selected = [run_for(runs, sha) for sha, _ in targets]
            exact_test = isinstance(test, str) and re.fullmatch(GO_TEST_ID if go else TEST_ID, test)
            if (not exact_test or test in expectations or (go and len(runs) != 2)
                    or base == head or not all(len(rows) == 1 and rows[0]["status"] == "" and rows[0]["exit"] == 0
                    and not rows[0]["ambiguous"] and not rows[0].get("error") and rows[0]["tests"].get(test) == "ok"
                    and not FAILING_OUTCOMES.intersection(rows[0]["tests"].values()) for rows in selected)):
                report.fail(check, "VERIFIER_CONTROL_NOT_GREEN",
                            "control requires a named test passing in two clean, successful runs at the exact SHAs")
            elif go and any(row[0]["patch_sha"] is not None or row[0]["tree"] not in (None, tree)
                            for row, tree in zip(selected, (red_trees["base"], candidate_tree))):
                report.fail(check, "VERIFIER_CONTROL_NOT_GREEN", "control metadata contradicts the clean checkout")
            elif check_control_discovery(report, check, root, entry, test, base, head):
                report.ok(check, f"{test} passed separately in clean runs at both SHAs")
        else:
            targets = ((base if kind == "red" else head, entry.get("runId")),)
            if kind == "red":
                check_red(report, check, text, base, test_patch_hash, red_trees, tests, expectations, go=go)
            else:
                check_green(report, check, text, head, candidate_tree, tests, go=go)
        for sha, run_id in targets:
            matches = run_for(runs, sha)
            if (not isinstance(session, str) or not session or not isinstance(run_id, str)
                    or not run_id.strip() or run_id in run_ids or len(matches) != 1
                    or matches[0]["session"] != session or matches[0]["run_id"] != run_id):
                report.fail(check, "VERIFIER_REPLAY_BINDING_MISMATCH",
                            f"{kind} replay at {sha} requires a distinct recorded run ID and the verifier session")
            else:
                run_ids.add(run_id)


# --------------------------------------------------------------------------- generated files

def map_to_canonical(path):
    parts = path.split("/")
    if parts[0] in ("claude", "codex") and len(parts) > 3 and parts[1] == "skills":
        return ["agent-plugins/skills/" + "/".join(parts[2:])]
    if parts[0] == "plugins" and len(parts) > 4 and parts[2] in ("skills", "support"):
        return ["agent-plugins/skills/" + "/".join(parts[3:])]
    if parts[0] == "plugins" and len(parts) > 3 and parts[2] == "hooks":
        return [f"agent-plugins/hooks/{parts[1]}/" + "/".join(parts[3:]), "agent-plugins/hooks/" + "/".join(parts[3:])]
    return []


WRAPPER_PLATFORMS = {"claude": "Claude Code", "codex": "Codex"}
GENERATED_MARKER = "<!-- GENERATED BY generate_skill_wrappers.py; DO NOT EDIT MANUALLY. -->"
TEXT_SUFFIXES = frozenset(
    ".md .markdown .txt .py .yaml .yml .json .toml .html .htm .css .js .mjs .cjs "
    ".ts .tsx .jsx .svg .xml .csv .tsv .sh .ps1 .bat .cmd".split()
)
IGNORED_RESOURCE_NAMES = {".DS_Store", "Thumbs.db", "__pycache__"}
IGNORED_RESOURCE_SUFFIXES = {".pyc", ".pyo"}
COMMON_HOOKS = {"hooks.json", "codex.json", "release_notice.py"}
SKILL_SOURCE = "agent-plugins/skills/"
MARKETPLACE_LAYOUT = "agent-plugins/marketplace-layout.json"
MARKETPLACE_MARKER = "plugins/.generated-marketplace"
MARKETPLACE_INDEXES = {"claude": ".claude-plugin/marketplace.json", "codex": ".agents/plugins/marketplace.json"}
MARKDOWN_LINK = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
INLINE_CODE = re.compile(r"(`+)(.*?)(\1)")


def expected_copy(generated, canonical, content, links, owners):
    """Apply the wrapper notice and text normalization used by the generator."""
    source = PurePosixPath(canonical)
    path = Path(generated)
    if source.suffix.lower() not in TEXT_SUFFIXES and not source.name.startswith(("LICENSE", "NOTICE")):
        return content
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        return content
    if "\0" in text:
        return content
    if links and generated.startswith("plugins/"):
        plugin = generated.split("/")[1]
        for start, end, target in reversed(links):
            skill = target.split("/")[0]
            category = "skills" if owners.get(skill) == plugin else "support"
            destination = f"plugins/{plugin}/{category}/{target}"
            relative = posixpath.relpath(destination, posixpath.dirname(generated))
            text = text[:start] + relative + text[end:]
        text = text.removeprefix("\ufeff")
    text = text.replace("\r\n", "\n")
    platform = WRAPPER_PLATFORMS.get(generated.split("/", 1)[0])
    if platform and len(path.parts) == 4 and path.name == "SKILL.md":
        text = text.replace("\r", "\n")
        notice = (
            f"{GENERATED_MARKER}\n"
            f"## Generated {platform} skill — do not edit manually\n\n"
            "This complete skill and its bundled resources are generated from "
            f"`{canonical}`. Manual changes in this directory will be "
            "overwritten the next time the generator runs. Edit the canonical skill instead.\n\n"
        )
        if text.startswith("---\n"):
            frontmatter = re.match(r"\A---\n.*?\n---(?:\n|\Z)", text, re.S)
            if not frontmatter:
                return None
            text = frontmatter[0].rstrip("\n") + "\n\n" + notice + text[frontmatter.end():].lstrip("\n")
        else:
            text = notice + text.lstrip("\n")
        text = text if text.endswith("\n") else text + "\n"
    return text.encode("utf-8")


def tree_paths(repo, rev):
    code, out = git(repo, "ls-tree", "-rz", "--name-only", rev)
    if code == 0:
        return {os.fsdecode(path) for path in out.split(b"\0") if path}
    return None


def marketplace_links(source, text, tree):
    """Find the cross-skill Markdown links rewritten by thematic packaging."""
    relative = source.removeprefix(SKILL_SOURCE)
    owner = relative.split("/")[0]
    fence, offset = "", 0
    for raw in text.splitlines(keepends=True):
        start, offset = offset, offset + len(raw)
        marker = re.match(r"`{3,}|~{3,}", raw.lstrip())
        if marker:
            if not fence:
                fence = marker[0]
            elif marker[0].startswith(fence):
                fence = ""
            continue
        if fence or raw.startswith(("    ", "\t")):
            continue
        line = INLINE_CODE.sub(lambda match: " " * len(match[0]), raw)
        for match in MARKDOWN_LINK.finditer(line):
            value = match[1].strip()
            if value.startswith("<") and value.endswith(">"):
                value = value[1:-1]
            link = re.split(r""" ["']""", value, maxsplit=1)[0].strip().split("#", 1)[0]
            if ".." not in link.split("/") or re.match(r"[a-z][a-z0-9+.-]*:", link, re.I):
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(relative), link))
            if target.split("/")[0] != owner and SKILL_SOURCE + target in tree:
                position = start + match.start(1) + match[1].index(link)
                yield position, position + len(link), target


def marketplace_dependencies(repo, head, tree, owners):
    links, dependencies = {}, {}
    code, paths = git(repo, "grep", "-l", "-z", "-E", r"\]\([^)]*\.\./", head, "--",
                      ":(glob)agent-plugins/skills/**/*.md", ":(glob)agent-plugins/skills/**/*.markdown")
    if code not in (0, 1):
        return None, None
    for entry in paths.split(b"\0"):
        if not entry:
            continue
        source = os.fsdecode(entry).split(":", 1)[1]
        code, content = git(repo, "show", f"{head}:{source}")
        if code:
            return None, None
        skill = source.removeprefix(SKILL_SOURCE).split("/")[0]
        links[source] = list(marketplace_links(source, content.decode("utf-8", "replace"), tree))
        dependencies.setdefault(skill, set()).update(target.split("/")[0] for _, _, target in links[source])
    groups = {}
    for skill, plugin in owners.items():
        groups.setdefault(plugin, set()).add(skill)
    support = {}
    for plugin, public in groups.items():
        shipped, pending = set(), list(public)
        while pending:
            skill = pending.pop()
            if skill not in shipped:
                shipped.add(skill)
                pending.extend(dependencies.get(skill, set()) - shipped)
        for skill in shipped - public:
            support.setdefault(skill, set()).add(plugin)
    return links, support


def expected_destinations(source, tree, owners, support):
    parts = source.split("/")
    if len(parts) < 3 or parts[0] != "agent-plugins":
        return set()
    if parts[1] == "hooks":
        if len(parts) == 3 and parts[2] in COMMON_HOOKS:
            return {f"plugins/{owner}/hooks/{parts[2]}" for owner in set(owners.values())}
        if len(parts) == 4 and not IGNORED_RESOURCE_NAMES.intersection(parts[2:]) and not source.endswith(".pyc"):
            return {f"plugins/{parts[2]}/hooks/{parts[3]}"} if parts[2] in owners.values() else set()
        return set()
    if parts[1] != "skills" or len(parts) < 4:
        return set()
    skill = parts[2]
    if f"agent-plugins/skills/{skill}/SKILL.md" not in tree:
        return set()
    if IGNORED_RESOURCE_NAMES.intersection(parts[3:]) or Path(parts[-1]).suffix.lower() in IGNORED_RESOURCE_SUFFIXES:
        return set()
    return skill_destinations(skill, "/".join(parts[3:]), owners, support)


def skill_destinations(skill, path, owners, support):
    relative = f"{skill}/{path}"
    destinations = {f"{platform}/skills/{relative}" for platform in WRAPPER_PLATFORMS}
    if skill in owners:
        destinations.add(f"plugins/{owners[skill]}/skills/{relative}")
    destinations.update(f"plugins/{plugin}/support/{relative}" for plugin in support.get(skill, ()))
    return destinations


def marketplace_owners(layout, tree, managed):
    if not isinstance(layout, dict):
        raise ValueError("expected an object mapping plugin names to their skills")
    canonical = {path.split("/")[2] for path in tree if path.startswith(SKILL_SOURCE)
                 and path.count("/") == 3 and path.endswith("/SKILL.md") and not path.split("/")[2].startswith(".")}
    owners = {}
    for plugin, spec in layout.items():
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", plugin) or not isinstance(spec, dict):
            raise ValueError(f"{plugin}: invalid marketplace plugin definition")
        description = spec.get("description")
        if managed and (not isinstance(description, str) or not description.strip()):
            raise ValueError(f"{plugin}: missing description")
        skills = spec.get("skills")
        if not isinstance(skills, list) or not skills:
            raise ValueError(f"{plugin}: expected a nonempty skill list")
        for skill in skills:
            if not isinstance(skill, str) or skill in owners or (managed and skill not in canonical):
                raise ValueError(f"{plugin}: unknown or repeated public skill {skill!r}")
            owners[skill] = plugin
    if managed:
        if missing := sorted(canonical - owners.keys()):
            raise ValueError(f"unassigned skills: {', '.join(missing)}")
        if owners.get("code-review") != "agent-plugins":
            raise ValueError("the published agent-plugins:code-review identity must be retained")
    return owners


def unique_marketplace_fields(pairs):
    entries = {}
    for key, value in pairs:
        if key in entries:
            raise ValueError(f"duplicate key in marketplace layout: {key}")
        entries[key] = value
    return entries


def marketplace_projection(repo, revision, tree, *, managed=False):
    layout = {}
    if MARKETPLACE_LAYOUT in tree:
        layout = json.loads(git_text(repo, "show", f"{revision}:{MARKETPLACE_LAYOUT}"),
                            object_pairs_hook=unique_marketplace_fields)
    owners = marketplace_owners(layout, tree, managed)
    links, support = marketplace_dependencies(repo, revision, tree, owners) if owners else ({}, {})
    if links is None:
        raise ValueError("cannot read marketplace dependencies")
    destinations = {source: expected_destinations(source, tree, owners, support)
                    for source in tree if source.startswith(("agent-plugins/skills/", "agent-plugins/hooks/"))}
    if overlay_rules.RULES_PATH in tree:
        manifest = git_text(repo, "show", f"{revision}:{overlay_rules.RULES_PATH}")
        if manifest is None:
            raise ValueError(f"cannot read {overlay_rules.RULES_PATH}")
        rules = overlay_rules.load_rules(manifest)
    else:
        generator = git_text(repo, "show", f"{revision}:{overlay_rules.GENERATOR_PATH}")
        if overlay_rules.GENERATOR_PATH in tree and generator is None:
            raise ValueError(f"cannot read {overlay_rules.GENERATOR_PATH}")
        rules = overlay_rules.load_rules(None, generator)
    canonical, directories = {}, {}
    for path, copies in destinations.items():
        if not path.startswith(SKILL_SOURCE):
            continue
        skill, _, relative = path.removeprefix(SKILL_SOURCE).partition("/")
        if not relative:
            continue
        if copies:
            canonical.setdefault(skill, set()).add(relative.casefold())
        for parent in PurePosixPath(relative).parents:
            if parent.parts and not IGNORED_RESOURCE_NAMES.intersection(parent.parts):
                if copies or parent.suffix.lower() not in IGNORED_RESOURCE_SUFFIXES:
                    directories.setdefault(skill, set()).update(
                        prefix.as_posix().casefold() for prefix in (parent, *parent.parents) if prefix.parts)
    shared_sources = {}
    for skill, files in sorted(canonical.items()):
        for target, relative in overlay_rules.skill_overlays(rules, skill).items():
            if overlay_rules.conflicting_path(target, files, directories.get(skill, ())):
                raise ValueError(f"{skill}: canonical path conflicts with shared overlay destination {target}")
            source = f"agent-plugins/shared/{relative}"
            copies = skill_destinations(skill, target, owners, support)
            destinations.setdefault(source, set()).update(copies)
            shared_sources.update(dict.fromkeys(copies, source))
    return layout, owners, links, destinations, shared_sources


def generated_wrapper(repo, revision, root):
    status, content = git(repo, "show", f"{revision}:{root}/SKILL.md")
    if status != 0:
        return False
    try:
        with io.TextIOWrapper(io.BytesIO(content), encoding="utf-8-sig") as skill_file:
            return GENERATED_MARKER in skill_file.read(64 * 1024)
    except UnicodeDecodeError:
        return False


def has_generated_marketplace(tree):
    return MARKETPLACE_MARKER in tree or {MARKETPLACE_LAYOUT, "LICENSE", "THIRD_PARTY_NOTICES.md"} <= tree


def marketplace_metadata(repo, revision, layout):
    """Project the package files and catalogs that are derived from the marketplace layout."""
    if not layout:
        return {}

    def blob(path):
        status, content = git(repo, "show", f"{revision}:{path}")
        if status:
            raise ValueError(f"cannot read marketplace input {path}")
        return content

    def json_bytes(data):
        return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")

    license_content = expected_copy("plugins/LICENSE", "LICENSE", blob("LICENSE"), None, {})
    notices = blob("THIRD_PARTY_NOTICES.md").decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    docs = "https://github.com/ValentinNikolaev/agent-skills/blob/master/docs/"
    notices_content = notices.replace("](docs/", f"]({docs}").encode("utf-8")
    versions = {client: json.loads(blob(f".{client}-plugin/plugin.json"))["version"]
                for client in MARKETPLACE_INDEXES}
    owner = {"name": "Valentin Nikolaev"}
    metadata = {MARKETPLACE_MARKER: b"Generated from agent-plugins/marketplace-layout.json.\n"}
    entries = {client: [] for client in MARKETPLACE_INDEXES}
    for plugin, spec in layout.items():
        path = f"plugins/{plugin}"
        metadata[f"{path}/LICENSE"] = license_content
        metadata[f"{path}/THIRD_PARTY_NOTICES.md"] = notices_content
        manifest = {"name": plugin, "description": spec["description"], "skills": "./skills/"}
        metadata[f"{path}/.claude-plugin/plugin.json"] = json_bytes(
            {**manifest, "author": owner, "version": versions["claude"]}
        )
        metadata[f"{path}/.codex-plugin/plugin.json"] = json_bytes(
            {**manifest, "version": versions["codex"], "hooks": "./hooks/codex.json"}
        )
        entries["claude"].append({"name": plugin, "source": f"./{path}", "description": spec["description"]})
        entries["codex"].append({"name": plugin, "source": {"source": "local", "path": f"./{path}"},
                                 "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                                 "category": "Productivity"})
    name = "valentin-agent-plugins"
    metadata[MARKETPLACE_INDEXES["claude"]] = json_bytes(
        {"name": name, "owner": owner, "description": "Valentin Nikolaev’s thematic skill plugins",
         "plugins": entries["claude"]}
    )
    metadata[MARKETPLACE_INDEXES["codex"]] = json_bytes(
        {"name": name, "interface": {"displayName": "Valentin Agent Plugins"}, "plugins": entries["codex"]}
    )
    return metadata


def observed_generated_paths(repo, revision, tree, marketplace):
    """Find prior deliveries using the same ownership markers as generation."""
    wrapper_roots = {}
    observed = set()
    for path in tree:
        if path.startswith("plugins/"):
            if marketplace:
                observed.add(path)
            continue
        if not map_to_canonical(path):
            continue
        root = "/".join(path.split("/")[:3])
        if root not in wrapper_roots:
            wrapper_roots[root] = generated_wrapper(repo, revision, root)
        if wrapper_roots[root]:
            observed.add(path)
    return observed


def check_generated(report, repo, base, head):
    check = "generated"
    code, out = git(repo, "diff", "--no-renames", "--name-only", "-z", base, head)
    if code != 0:
        report.fail(check, "DIFF_UNAVAILABLE", "git diff base..head failed")
        return
    changed = {os.fsdecode(p) for p in out.split(b"\0") if p}
    before_tree, tree = tree_paths(repo, base), tree_paths(repo, head)
    if before_tree is None or tree is None:
        report.fail(check, "DIFF_UNAVAILABLE", "cannot read the base or candidate tree")
        return
    managed_marketplace = has_generated_marketplace(tree) or has_generated_marketplace(before_tree)
    try:
        layout, owners, links, destinations, shared_sources = marketplace_projection(
            repo, head, tree, managed=managed_marketplace
        )
        metadata = marketplace_metadata(repo, head, layout) if managed_marketplace else {}
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        report.fail(check, "GENERATED_LAYOUT_INVALID", f"cannot resolve the delivery layout: {error}")
        return
    try:
        _, _, _, before_destinations, _ = marketplace_projection(
            repo, base, before_tree, managed=has_generated_marketplace(before_tree)
        )
        before_expected = set().union(*before_destinations.values())
        if managed_marketplace:
            before_expected.update(path for path in before_tree if path.startswith("plugins/"))
    except (AttributeError, KeyError, TypeError, ValueError):
        # A broken base cannot attest to its deliveries. Check every expected
        # candidate copy and use the actual prior deliveries to detect orphans.
        before_destinations = {}
        marketplace = managed_marketplace or MARKETPLACE_LAYOUT in before_tree or MARKETPLACE_LAYOUT in tree
        before_expected = observed_generated_paths(repo, base, before_tree, marketplace)
    after_expected = set(metadata).union(*destinations.values())
    expected = {path for source, copies in destinations.items() for path in copies
                if source in changed or path not in before_destinations.get(source, ())}
    orphaned = (before_expected - after_expected) & tree
    if owners:
        orphaned.update(path for path in (tree - before_tree) - after_expected if path.startswith("plugins/"))
    for path in sorted(orphaned):
        report.fail(check, "GENERATED_COPY_ORPHANED", f"{path} survives outside the current delivery layout")
    pairs = []
    for path in sorted((tree | changed | expected) - orphaned):
        if managed_marketplace and path.startswith("plugins/") and path not in tree and path not in after_expected:
            continue
        sources = [shared_sources[path]] if path in shared_sources else map_to_canonical(path)
        canonical = shared_sources.get(path) or next((source for source in sources if source in tree), None)
        if canonical and (path in changed or path in expected or changed.intersection(sources)):
            parts = path.split("/")
            if (owners and parts[0] == "plugins" and parts[2] in ("skills", "support")
                    and path not in destinations.get(canonical, ())):
                if path in tree:
                    report.fail(check, "GENERATED_COPY_ORPHANED", f"{path} survives outside the current marketplace layout")
                continue
            pairs.append((path, canonical))
        elif not canonical and path in tree and any(source in before_tree and source in changed for source in sources):
            report.fail(check, "GENERATED_COPY_ORPHANED", f"{path} survives deletion of its canonical source")
    problems = []
    for path, content in metadata.items():
        if path not in tree:
            report.fail(check, "GENERATED_COPY_MISSING", f"{path} is required by the current marketplace layout")
        elif git(repo, "show", f"{head}:{path}") != (0, content):
            problems.append(path)
    for generated, canonical in pairs:
        if generated not in tree:
            report.fail(check, "GENERATED_COPY_MISSING", f"{generated} is still shipped from {canonical}")
            continue
        code_c, source = git(repo, "show", f"{head}:{canonical}")
        code_g, copy = git(repo, "show", f"{head}:{generated}")
        if code_c or code_g or copy != expected_copy(generated, canonical, source, links.get(canonical), owners):
            problems.append(generated)
    for path in sorted(changed):
        if managed_marketplace and path.startswith("plugins/") and path.count("/") == 3:
            continue
        if path.endswith(("/.claude-plugin/plugin.json", "/.codex-plugin/plugin.json")) or \
                path in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
            try:
                old = json.loads(git_text(repo, "show", f"{base}:{path}") or "null")
                new = json.loads(git_text(repo, "show", f"{head}:{path}") or "null")
            except ValueError:
                problems.append(path)
                continue
            if not isinstance(old, dict) or not isinstance(new, dict) or \
                    {k: v for k, v in old.items() if k != "version"} != {k: v for k, v in new.items() if k != "version"}:
                report.fail(check, "GENERATED_MANIFEST_CHANGED", f"{path} changed beyond its version")
    if problems:
        report.fail(check, "GENERATED_COPY_DIFFERS",
                    "shipped copy differs from the expected generated content: " + ", ".join(sorted(problems)))
    if not any(c["check"] == check and c["status"] == "fail" for c in report.checks):
        report.ok(check, f"{len(pairs)} generated/canonical pair(s) match the expected output")


# --------------------------------------------------------------------------- publication

def yaml_fields(lines):
    """Read the plain block mappings used by repository workflow jobs and steps."""
    starts = [(index, match) for index, line in enumerate(lines)
              if (match := re.match(r"^( *)([\w-]+):(?:[ \t]+(.*)|[ \t]*)$", line))]
    if not starts:
        return []
    indent = min(len(match[1]) for _, match in starts)
    peers = [(index, match) for index, match in starts if len(match[1]) == indent]
    ends = [index for index, _ in peers[1:]] + [len(lines)]
    return [(match[2], (match[3] or "").strip(), lines[index + 1:end])
            for (index, match), end in zip(peers, ends)]


def yaml_scalar(value):
    if value.startswith("#"):
        return ""
    if value.startswith("'"):
        match = re.fullmatch(r"'((?:[^']|'')*)'(?:[ \t]+#.*)?", value)
        return match[1].replace("''", "'") if match else value
    if value.startswith('"'):
        match = re.fullmatch(r'("(?:[^"\\]|\\.)*")(?:[ \t]+#.*)?', value)
        if match:
            try:
                return json.loads(match[1])
            except ValueError:
                pass
        return value
    return re.split(r"[ \t]+#", value, maxsplit=1)[0].strip()


def workflow_jobs(text):
    blocks = [children for key, value, children in yaml_fields(text.splitlines())
              if key == "jobs" and not yaml_scalar(value)]
    if len(blocks) != 1:
        return []
    jobs = []
    for key, definition, children in yaml_fields(blocks[0]):
        fields = {name: (value, block) for name, value, block in yaml_fields(children)}
        display = yaml_scalar(fields.get("name", (key, []))[0])
        lines = fields.get("steps", ("", []))[1]
        starts = [(i, len(match[1]), match[2] or "") for i, line in enumerate(lines)
                  if (match := re.match(r"^( *)-(?:[ \t]+(.*)|[ \t]*)$", line))]
        indent = min((width for _, width, _ in starts), default=0)
        peers = [(i, first) for i, width, first in starts if width == indent]
        ends = [i for i, _ in peers[1:]] + [len(lines)]
        steps = []
        for (index, first), end in zip(peers, ends):
            step = {field: value for field, value, _ in yaml_fields(
                [" " * (indent + 2) + first, *lines[index + 1:end]])}
            steps.append(step)
        unsupported = bool(yaml_scalar(definition) or not steps
                           or any(not {"run", "uses"}.intersection(step) for step in steps))
        jobs.append((key, display, None if unsupported else steps))
    return jobs


def condition_result(expression, job, ci, workflow_steps, step_results):
    """Evaluate the recorded scalar comparisons supported by this evidence format."""
    expression = expression.strip()
    if expression.startswith("${{") and expression.endswith("}}"):
        expression = expression[3:-2].strip()
    if expression.casefold() in ("true", "false"):
        return expression.casefold() == "true"
    match = re.fullmatch(r"(github\.event_name|steps\.[\w-]+\.outputs\.[\w-]+)\s*(==|!=)\s*'([^']*)'", expression)
    if not match:
        return None
    operand, operator, expected = match.groups()
    if operand == "github.event_name":
        actual = ci.get("event")
    else:
        _, step_id, _, output = operand.split(".")
        producers = [yaml_scalar(step.get("name", "")) for step in workflow_steps
                     if yaml_scalar(step.get("id", "")) == step_id]
        if len(producers) != 1 or step_results.get(producers[0]) != "success":
            return None
        recorded = job.get("stepOutputs")
        outputs = recorded.get(step_id) if isinstance(recorded, dict) else None
        actual = outputs.get(output) if isinstance(outputs, dict) else None
    if not isinstance(actual, str):
        return None
    equal = actual.casefold() == expected.casefold()
    return equal if operator == "==" else not equal


def check_ci_job(report, ci, job, required, workflow_steps):
    if job.get("conclusion") != "success":
        report.fail("ci", "CI_NOT_SUCCESS", f"job {job.get('name')} concluded {job.get('conclusion')}")
    saved_steps = job.get("steps") or []
    outcomes = {step.get("name"): step.get("conclusion") for step in saved_steps}
    if len(saved_steps) != len(outcomes):
        report.fail("ci_steps", "CI_STEP_AMBIGUOUS", "CI evidence repeats a step name")
        return 0
    named = [(yaml_scalar(step["name"]), step.get("if")) for step in workflow_steps if step.get("name")]
    declared = dict(named)
    if len(declared) != len(named):
        report.fail("ci_steps", "CI_STEP_AMBIGUOUS", "workflow job repeats a named step")
        return 0
    checked = 0
    for step in dict.fromkeys([*required, *declared]):
        outcome = outcomes.get(step)
        if outcome == "success":
            checked += 1
            continue
        expression = declared.get(step)
        if expression is not None and step not in required and outcome == "skipped":
            applies = condition_result(yaml_scalar(expression), job, ci, workflow_steps, outcomes)
            if applies is False:
                report.skip("ci_steps", f"{step!r} is inapplicable under the recorded workflow condition")
                continue
            if applies is None:
                report.fail("ci_steps", "CI_STEP_APPLICABILITY_UNKNOWN", f"cannot verify the condition for {step!r}")
                continue
        if step not in outcomes:
            report.fail("ci_steps", "CI_STEP_MISSING", f"required step {step!r} is not in the CI evidence")
        elif outcome == "skipped":
            report.fail("ci_steps", "CI_STEP_SKIPPED", f"required step {step!r} was skipped")
        else:
            report.fail("ci_steps", "CI_STEP_FAILED", f"required step {step!r} concluded {outcome}")
    return checked


def check_publication(report, package, repo, run, base, head):
    pr = load_json(package / (run.get("artifacts") or {}).get("pr", "pr.json"), require_object=True)
    wanted = (run.get("publication") or {}).get("ci") or {}
    ci = load_json(package / wanted.get("evidence", "pr-ci.json"), require_object=True)
    if pr is None:
        report.fail("pr_head", "EVIDENCE_MISSING", "pr.json is not in the package")
    else:
        if pr.get("headRefOid") != head:
            report.fail("pr_head", "STALE_SHA", f"PR head {str(pr.get('headRefOid'))[:12]} is not the reviewed {head[:12]}")
        else:
            report.ok("pr_head", "PR head equals the reviewed SHA")
    if ci is None:
        report.fail("ci", "EVIDENCE_MISSING", "pr-ci.json is not in the package")
        return
    if ci.get("headSha") != head:
        report.fail("ci", "CI_SHA_MISMATCH", f"CI ran {str(ci.get('headSha'))[:12]}, reviewed {head[:12]}")
    workflow = wanted.get("workflowFile")
    workflow_path = None
    if isinstance(workflow, str) and re.fullmatch(r"[\w.-]+\.ya?ml", workflow):
        workflow_path = f".github/workflows/{workflow}"
    else:
        report.fail("ci", "CI_WORKFLOW_MISSING", "run.json requires the expected workflowFile")
    if workflow_path and not ci.get("path"):
        report.fail("ci", "CI_WORKFLOW_EVIDENCE_MISSING", "CI evidence requires the workflow path")
    elif workflow_path and ci["path"] != workflow_path:
        report.fail("ci", "CI_WORKFLOW_MISMATCH", f"CI ran {ci['path']!r}, expected {workflow_path}")
    if type(wanted.get("id")) is not int or wanted["id"] <= 0:
        report.fail("ci", "CI_RUN_MISSING", "run.json requires a positive CI run ID")
    elif ci.get("databaseId") != wanted["id"]:
        report.fail("ci", "CI_RUN_MISMATCH", f"CI run {ci.get('databaseId')} is not recorded run {wanted['id']}")
    if type(wanted.get("attempt")) is not int or wanted["attempt"] <= 0:
        report.fail("ci", "CI_ATTEMPT_MISSING", "run.json requires a positive CI attempt")
    elif ci.get("attempt") != wanted["attempt"]:
        report.fail("ci", "CI_ATTEMPT_MISMATCH", f"CI attempt {ci.get('attempt')} is not recorded attempt {wanted['attempt']}")
    if ci.get("status") != "completed" or ci.get("conclusion") != "success":
        report.fail("ci", "CI_NOT_SUCCESS", f"CI is {ci.get('status')}/{ci.get('conclusion')}")
    job_name = wanted.get("expectedJob")
    if not isinstance(job_name, str) or not job_name.strip():
        report.fail("ci", "CI_JOB_MISSING", "run.json requires the expected job name")
    required = wanted.get("steps")
    if not isinstance(required, list) or not required or not all(isinstance(s, str) and s.strip() for s in required):
        report.fail("ci_steps", "CI_REQUIRED_STEPS_MISSING", "run.json requires a nonempty list of required CI steps")
        required = []
    checked = 0
    if workflow_path:
        text = git_text(repo, "show", f"{head}:{workflow_path}")
        if text is None:
            report.fail("ci", "CI_WORKFLOW_MISSING", f"{workflow_path} is absent at the reviewed SHA")
        elif job_name:
            definitions = workflow_jobs(text)
            matched_workflow = [(key, display, steps) for key, display, steps in definitions
                                if job_name in (key, display)]
            if not matched_workflow:
                report.fail("ci", "CI_JOB_MISSING", f"job {job_name!r} is not declared in the workflow")
            elif len(matched_workflow) > 1 or sum(display == matched_workflow[0][1]
                                                  for _, display, _ in definitions) != 1:
                report.fail("ci", "CI_JOB_AMBIGUOUS", f"job {job_name!r} does not resolve uniquely in the workflow")
            else:
                _, display, steps = matched_workflow[0]
                jobs = [job for job in ci.get("jobs") or [] if job.get("name") == display]
                if steps is None:
                    report.fail("ci", "CI_WORKFLOW_UNSUPPORTED", "expected job needs a block list of run or uses steps")
                elif not jobs:
                    report.fail("ci", "CI_JOB_MISSING", f"job {display!r} is not in the CI evidence")
                elif len(jobs) > 1:
                    report.fail("ci", "CI_JOB_AMBIGUOUS", f"CI evidence repeats job {display!r}")
                else:
                    checked = check_ci_job(report, ci, jobs[0], required, steps)
    if not any(c["check"] in ("ci", "ci_steps") and c["status"] == "fail" for c in report.checks):
        report.ok("ci", f"run {ci.get('databaseId')} attempt {ci.get('attempt')} succeeded on the reviewed SHA")
        report.ok("ci_steps", f"{checked} required or applicable step(s) succeeded")
    merge = load_json(package / "merge-commit.json")
    if merge is not None:
        parents = merge.get("parents") or []
        if base in parents and head in parents:
            report.ok("merge", "merge commit has the base and the reviewed head as parents")
        else:
            report.fail("merge", "MERGE_PARENTS_MISMATCH", "merge commit parents are not base and reviewed head")


def run_phase(args, phases):
    package = Path(args.package)
    run = load_json(package / "run.json")
    if not isinstance(run, dict):
        raise Input(f"{package / 'run.json'} not found or not an object")
    repo = Path(args.repo)
    if git(repo, "rev-parse", "--git-dir")[0] != 0:
        raise Input(f"{repo} is not a Git repository")
    report = Report()
    if "pre" in phases and args.candidate_sha is None:
        report.fail("shas", "CANDIDATE_SHA_REQUIRED", "pass --candidate-sha for the exact publication candidate")
        return report
    if args.candidate_sha is not None and not SHA_RE.fullmatch(args.candidate_sha):
        report.fail("shas", "SHA_MALFORMED", "--candidate-sha must be a full 40-hex commit SHA")
        return report
    base, head, candidate = check_shas(report, repo, run, args.candidate_sha)
    if base is None:
        return report
    if "pre" in phases:
        roles = load_recorded_roles(package, args.roles) or derive_roles(package, run)
        red_trees = {"base": git_text(repo, "rev-parse", "--verify", f"{base}^{{tree}}"),
                     "patched": check_patches(report, package, repo, run, base, head)}
        tests = args.tests or []
        go = bool(tests) and all(GO_TEST_ID.fullmatch(test) for test in tests)
        if len(set(tests)) != len(tests) or (not go and any(not re.fullmatch(TEST_ID, test) for test in tests)):
            report.fail("red", "TEST_ID_INVALID",
                        "--tests requires unique unittest IDs or Go import/path::TestName[/subtest] IDs")
            tests = []
        expectations = {}
        for item in args.expect_red or []:
            if go:
                # Go subtest names can themselves contain '='.
                name = max((test for test in tests if item.startswith(test + "=")), key=len, default="")
                reason = item[len(name) + 1:]
            else:
                name, _, reason = item.partition("=")
            if name not in tests or not reason.strip() or name in expectations:
                report.fail("red", "RED_EXPECTATION_INVALID", f"invalid or duplicate --expect-red entry: {item!r}")
            else:
                expectations[name] = reason
        candidate_tree = git_text(repo, "rev-parse", "--verify", f"{candidate}^{{tree}}")
        check_red_green(report, package, run, base, candidate, red_trees, candidate_tree, tests, expectations, go=go)
        check_roles(report, package, run, roles, base, candidate, red_trees, candidate_tree, tests, expectations, go=go)
        check_generated(report, repo, base, head)
    if "post" in phases:
        if "pre" not in phases:
            roles = load_recorded_roles(package, args.roles)
            if roles is not None:
                check_role_sha(report, roles.get("candidate_sha"), head)
                for name in ("reviewer", "verifier"):
                    role = roles.get(name)
                    check_role_sha(report, role.get("sha") if isinstance(role, dict) else None, head, f"{name}.sha")
        check_publication(report, package, repo, run, base, head)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check a review evidence package; prints JSON.")
    parser.add_argument("phase", choices=("pre-publish", "post-publish", "all"))
    parser.add_argument("--package", required=True, help="evidence directory (read only)")
    parser.add_argument("--repo", default=".", help="Git repository holding base and head")
    parser.add_argument("--roles", help="roles file; default <package>/review-roles.json")
    parser.add_argument("--candidate-sha", help="SHA of the candidate being published")
    parser.add_argument("--tests", nargs="+", metavar="TEST_ID",
                        help="unittest module.Class.method or Go import/path::TestName[/subtest]")
    parser.add_argument("--expect-red", nargs="+", metavar="TEST_ID=TEXT",
                        help="text the named test's base failure must contain")
    args = parser.parse_args(argv)
    phases = {"pre-publish": {"pre"}, "post-publish": {"post"}, "all": {"pre", "post"}}[args.phase]
    try:
        report = run_phase(args, phases)
    except Input as error:
        print(json.dumps({"schema": 1, "ok": False, "error": str(error)}), file=sys.stdout)
        return 2
    failures = report.failures
    print(json.dumps({
        "schema": 1, "phase": args.phase, "package": str(args.package), "ok": not failures,
        "failure_codes": sorted({c["code"] for c in failures}),
        "checks": report.checks, "limits": report.limits}, indent=2, ensure_ascii=True))
    return 1 if failures else 0


if __name__ == "__main__":
    # python -I ignores PYTHONUTF8 and PYTHONIOENCODING, so set the output encoding here.
    for _stream in (sys.stdout, sys.stderr):
        getattr(_stream, "reconfigure", lambda **_: None)(encoding="utf-8", errors="replace")
    sys.exit(main())
