"""Read package-qualified test results from a go test -json invocation."""

import json
import re


PACKAGE_PATH = r"[\w.~+-]+(?:/[\w.~+-]+)*"
GO_TEST_ID = re.compile(rf"(?!command-line-arguments::){PACKAGE_PATH}::Test\w*(?:/[^\s\x00-\x1f]*)?")
TESTING_DIAGNOSTIC = re.compile(r"(?m)^[ \t]{4,}[^\r\n]+:\d+:.*(?:\n[ \t]{8,}[^\r\n]*)*")
TERMINALS = {"pass": "ok", "fail": "FAIL", "skip": "skipped"}


class GoEvidenceError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def invalid(message):
    raise GoEvidenceError("GO_TEST_JSON_INVALID", message)


def conflict(message):
    raise GoEvidenceError("GO_TEST_RESULT_CONFLICT", message)


def parse_events(lines, exit_code):
    """Return exact test results and diagnostic messages for each executed test."""
    packages, outcomes, diagnostics, errors = {}, {}, {}, {}
    for line in lines:
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            invalid("go test -json output contains a non-JSON line")
        if not isinstance(event, dict):
            invalid("go test -json output must contain JSON event objects")

        action = event.get("Action")
        if action == "build-fail" or event.get("FailedBuild"):
            raise GoEvidenceError("GO_TEST_BUILD_FAILED", "go test reported a build failure")
        if action == "build-output":
            continue
        package, name = event.get("Package"), event.get("Test", "")
        if not isinstance(package, str) or not re.fullmatch(PACKAGE_PATH, package) or not isinstance(name, str):
            invalid("go test event requires a package and a valid test field")
        identity = f"{package}::{name}"
        if action == "start" and not name:
            if package in packages:
                conflict(f"{package} started more than once")
            packages[package] = None
            continue
        if package not in packages or packages[package] is not None:
            conflict(f"{package} has events outside a single package run")

        if action == "output":
            output = event.get("Output")
            if not isinstance(output, str):
                invalid("go test output event requires a text Output field")
            if not name and output.rstrip().endswith(("[build failed]", "[setup failed]")):
                raise GoEvidenceError("GO_TEST_BUILD_FAILED", f"{package} could not build or set up tests")
            if not name and output.split() == ["ok", package, "(cached)"]:
                raise GoEvidenceError("GO_TEST_CACHED_RESULT", f"{package} reported a cached result")
            if identity in outcomes and outcomes[identity] is None:
                kind = event.get("OutputType")
                if kind in ("error", "error-continue"):
                    errors.setdefault(identity, []).append(output)
                elif not kind and not output.lstrip().startswith(("=== ", "--- ")):
                    diagnostics[identity].append(output)
        elif action == "run" and name:
            if identity in outcomes:
                conflict(f"{identity} ran more than once")
            top, slash, _ = name.partition("/")
            if slash and outcomes.get(f"{package}::{top}", "") is not None:
                conflict(f"{identity} started without an active enclosing test")
            outcomes[identity] = None
            diagnostics[identity] = []
        elif isinstance(action, str) and action in TERMINALS:
            if name:
                if identity not in outcomes or outcomes[identity] is not None:
                    conflict(f"{identity} has a terminal result without a single active run")
                outcomes[identity] = TERMINALS[action]
            else:
                packages[package] = action
        elif action not in ("pause", "cont"):
            invalid(f"unexpected go test action {action!r}")

    if not packages or None in packages.values() or None in outcomes.values():
        raise GoEvidenceError("GO_TEST_INCOMPLETE", "go test output lacks a complete package or test run")
    failed_packages = {name.split("::", 1)[0] for name, result in outcomes.items() if result == "FAIL"}
    for identity, outcome in outcomes.items():
        package, name = identity.split("::", 1)
        top, slash, _ = name.partition("/")
        if slash and outcome == "FAIL" and outcomes.get(f"{package}::{top}") != "FAIL":
            conflict(f"{identity} failed without a failing enclosing test")
    for package, result in packages.items():
        if result == "fail" and package not in failed_packages:
            raise GoEvidenceError("GO_TEST_PACKAGE_FAILED", f"{package} failed without a failing test event")
        if package in failed_packages and result != "fail":
            conflict(f"{package} outcome conflicts with its failing test events")
        if result == "skip" and any(name.startswith(f"{package}::") for name in outcomes):
            conflict(f"{package} skipped after running tests")
    if exit_code is None:
        raise GoEvidenceError("GO_TEST_EXIT_MISSING", "go test log has no recorded exit code")
    if exit_code != int(bool(failed_packages)):
        conflict("go test package outcomes conflict with the recorded exit code")
    # Untagged Go diagnostics carry a source location and indentation.
    # Use typed errors when they are present.
    messages = {name: TESTING_DIAGNOSTIC.findall("".join(output)) for name, output in diagnostics.items()}
    messages.update({name: ["".join(output)] for name, output in errors.items()})
    return outcomes, messages
