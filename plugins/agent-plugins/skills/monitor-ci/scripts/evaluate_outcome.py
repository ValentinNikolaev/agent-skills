#!/usr/bin/env python3
"""Evaluate a pinned GitHub Actions observation without contacting GitHub."""

import argparse
import json
import sys


class InputError(ValueError):
    pass


def obj(value, field):
    if not isinstance(value, dict):
        raise InputError(f"{field} must be an object")
    return value


def positive(value, field):
    if type(value) is not int or value < 1:
        raise InputError(f"{field} must be a positive integer")
    return value


def string(value, field):
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{field} must be a nonempty string")
    return value


def names(value, field):
    if not isinstance(value, list):
        raise InputError(f"{field} must be an array")
    result = [string(item, field) for item in value]
    if len(result) != len(set(result)):
        raise InputError(f"{field} contains duplicates")
    return result


def sha(value, field):
    value = string(value, field)
    if len(value) != 40 or any(c not in "0123456789abcdefABCDEF" for c in value):
        raise InputError(f"{field} must be a 40-character commit SHA")
    return value.lower()


def evaluate(data):
    data = obj(data, "input")
    if type(data.get("schema_version")) is not int or data["schema_version"] != 1:
        raise InputError("schema_version must be 1")
    expected = obj(data.get("expected"), "expected")
    observed = obj(data.get("observed"), "observed")
    string(expected.get("repository"), "expected.repository")
    positive(expected.get("run_id"), "expected.run_id")
    positive(expected.get("attempt"), "expected.attempt")
    required_jobs = names(expected.get("required_jobs"), "expected.required_jobs")
    required_artifacts = names(expected.get("required_artifacts", []), "expected.required_artifacts")
    required_steps = obj(expected.get("required_steps", {}), "expected.required_steps")
    for job_name, step_names in required_steps.items():
        string(job_name, "expected.required_steps job")
        if job_name not in required_jobs:
            raise InputError("required_steps names a non-required job")
        names(step_names, "expected.required_steps steps")
    mode = expected.get("mode", "current")
    if mode not in ("current", "historical"):
        raise InputError("expected.mode must be current or historical")
    target = sha(expected.get("head_sha"), "expected.head_sha")
    base = expected.get("base_sha")
    if base is not None:
        base = sha(base, "expected.base_sha")
    positive(observed.get("run_id"), "observed.run_id")
    positive(observed.get("attempt"), "observed.attempt")
    status = observed.get("status")
    if status not in ("queued", "in_progress", "completed"):
        raise InputError("observed.status is invalid")
    repository = string(observed.get("repository"), "observed.repository")
    head = sha(observed.get("head_sha"), "observed.head_sha")
    jobs = observed.get("jobs", [])
    if not isinstance(jobs, list):
        raise InputError("observed.jobs must be an array")
    by_name = {}
    for index, value in enumerate(jobs):
        job = obj(value, f"observed.jobs[{index}]")
        name = string(job.get("name"), "job.name")
        if name in by_name:
            raise InputError(f"duplicate job: {name}")
        conclusion = job.get("conclusion")
        if conclusion not in (None, "success", "failure", "cancelled", "skipped", "neutral", "timed_out", "action_required"):
            raise InputError(f"invalid conclusion for job {name}")
        steps = job.get("steps", [])
        if not isinstance(steps, list):
            raise InputError(f"steps for job {name} must be an array")
        seen_steps = set()
        for step in steps:
            obj(step, "step")
            step_name = string(step.get("name"), "step.name")
            if step_name in seen_steps:
                raise InputError(f"duplicate step: {step_name}")
            seen_steps.add(step_name)
            if step.get("conclusion") not in (None, "success", "failure", "cancelled", "skipped", "neutral", "timed_out"):
                raise InputError("invalid step conclusion")
        by_name[name] = job
    artifacts = names(observed.get("artifacts", []), "observed.artifacts")
    reasons = set()
    if observed["run_id"] != expected["run_id"]:
        reasons.add("WRONG_RUN")
    if observed["attempt"] != expected["attempt"]:
        reasons.add("WRONG_ATTEMPT")
    if repository != expected["repository"]:
        reasons.add("WRONG_REPOSITORY")
    if head != target:
        reasons.add("WRONG_REVISION")
    if mode == "current" and expected.get("current_base_sha") is not None:
        current_base = sha(expected["current_base_sha"], "expected.current_base_sha")
        if base != current_base:
            reasons.add("STALE_BASE")
    if status == "completed":
        for name in required_jobs:
            job = by_name.get(name)
            if job is None:
                reasons.add("REQUIRED_JOB_MISSING")
                continue
            conclusion = job.get("conclusion")
            if conclusion in ("failure", "cancelled", "timed_out"):
                reasons.add("REQUIRED_JOB_FAILED")
            elif conclusion == "skipped":
                reasons.add("REQUIRED_JOB_SKIPPED")
            elif conclusion != "success":
                reasons.add("REQUIRED_JOB_INCOMPLETE")
            steps_by_name = {step["name"]: step for step in job.get("steps", [])}
            for step_name in required_steps.get(name, []):
                step = steps_by_name.get(step_name)
                if step is None:
                    reasons.add("REQUIRED_STEP_MISSING")
                elif step.get("conclusion") == "skipped":
                    reasons.add("REQUIRED_STEP_SKIPPED")
                elif step.get("conclusion") in ("failure", "cancelled", "timed_out"):
                    reasons.add("REQUIRED_STEP_FAILED")
                elif step.get("conclusion") != "success":
                    reasons.add("REQUIRED_STEP_INCOMPLETE")
            checkout = job.get("checkout")
            if not isinstance(checkout, dict):
                reasons.add("CHECKOUT_UNVERIFIED")
                continue
            if checkout.get("sha") is None:
                reasons.add("CHECKOUT_UNVERIFIED")
                continue
            checked = sha(checkout["sha"], "checkout.sha")
            if "parents" in checkout and not isinstance(checkout["parents"], list):
                raise InputError("checkout.parents must be an array")
            parents = [sha(value, "checkout.parents") for value in checkout.get("parents", [])]
            if checked == target:
                if target in parents:
                    reasons.add("CHECKOUT_MISMATCH")
            elif base is not None and parents == [base, target] and checked not in parents:
                pass
            else:
                reasons.add("CHECKOUT_MISMATCH")
        if any(name not in artifacts for name in required_artifacts):
            reasons.add("REQUIRED_ARTIFACT_MISSING")
    if any(reason.startswith("WRONG_") or reason in ("STALE_BASE", "CHECKOUT_MISMATCH", "CHECKOUT_UNVERIFIED") for reason in reasons):
        outcome = "INCOMPLETE"
    elif status != "completed":
        outcome = "IN_PROGRESS"
    elif any(reason in reasons for reason in ("REQUIRED_JOB_FAILED", "REQUIRED_STEP_FAILED")):
        outcome = "FAILED"
    elif reasons:
        outcome = "INCOMPLETE"
    else:
        outcome = "SUCCESS"
    return {"outcome": outcome, "reasons": sorted(reasons)}


def recovery_decide(data):
    data = obj(data, "input")
    journal = obj(data["journal"], "journal")
    provider = obj(data["provider"], "provider")
    target = obj(journal["target"], "target")
    if not isinstance(target, dict) or set(target) != {"repository", "run_id", "head_sha"}:
        raise InputError("target identity is required")
    string(target["repository"], "target.repository")
    positive(target["run_id"], "target.run_id")
    sha(target["head_sha"], "target.head_sha")
    string(provider.get("repository"), "provider.repository")
    positive(provider.get("run_id"), "provider.run_id")
    sha(provider.get("head_sha"), "provider.head_sha")
    if any(provider.get(k) != target[k] for k in target):
        return "STOP_TARGET_CHANGED"
    attempt = positive(journal["observed_attempt"], "observed_attempt")
    positive(provider.get("attempt"), "provider.attempt")
    pending = journal.get("pending_operation")
    if pending not in (None, "cancel", "retry"):
        raise InputError("unknown pending operation")
    scope = journal["authorised_recovery_scope"]
    if scope not in ("read_only", "one_transient_retry"):
        raise InputError("unknown recovery scope")
    consumed = journal["recovery_already_consumed"]
    if not isinstance(consumed, dict) or type(consumed.get("cancel")) is not bool or type(consumed.get("retry")) is not bool:
        raise InputError("consumed must contain boolean cancel and retry")
    if not isinstance(journal.get("last_confirmed_provider_state"), dict):
        raise InputError("last confirmed provider state is required")
    if type(journal.get("hung_job_confirmed")) is not bool:
        raise InputError("hung_job_confirmed must be boolean")
    if pending and not consumed[pending]:
        raise InputError("pending operation must be consumed")
    if scope == "read_only":
        return "OBSERVE_ONLY"
    if provider["attempt"] != attempt:
        return "STOP_ATTEMPT_CHANGED"
    classification = journal["failure_classification"]
    if classification not in ("infrastructure", "transient_network", "unknown"):
        return "STOP_NONTRANSIENT"
    status = provider.get("status")
    if status not in ("queued", "in_progress", "completed"):
        raise InputError("unknown provider status")
    if pending == "retry":
        return "RECONCILE_RETRY"
    if pending == "cancel":
        if status != "completed":
            return "WAIT_CANCEL"
        return "CANCEL_CONFIRMED" if provider.get("conclusion") == "cancelled" else "STOP_CANCELLATION_UNVERIFIED"
    if consumed["retry"]:
        return "STOP_RETRY_CONSUMED"
    if status != "completed":
        if consumed["cancel"]:
            return "WAIT_CANCEL"
        return "CANCEL" if (status == "in_progress" and journal["hung_job_confirmed"] and classification in ("infrastructure", "unknown")) else "WAIT_RUN"
    if provider.get("conclusion") not in ("failure", "cancelled"):
        return "STOP_NO_FAILED_JOBS"
    if provider.get("conclusion") == "cancelled" and not consumed["cancel"]:
        return "STOP_EXTERNAL_CANCELLATION"
    if consumed["cancel"] and provider.get("conclusion") != "cancelled":
        return "STOP_CANCELLATION_UNVERIFIED"
    if classification == "unknown" and not consumed["cancel"]:
        return "STOP_CAUSE_UNCLASSIFIED"
    return "RETRY_FAILED_JOBS"


def main():
    sys.stdin.reconfigure(encoding="utf-8-sig")
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recovery", action="store_true", help="evaluate recovery authority instead of run outcome")
    args = parser.parse_args()
    try:
        data = json.load(sys.stdin)
        result = {"next_permissible_action": recovery_decide(data)} if args.recovery else evaluate(data)
    except (InputError, KeyError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as error:
        print(json.dumps({"error": "INVALID_INPUT", "detail": str(error)}))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
