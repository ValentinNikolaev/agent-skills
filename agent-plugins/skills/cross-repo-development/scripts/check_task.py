#!/usr/bin/env python3
"""Evaluate reported cross-repository task state without changing it."""

import argparse
import json
from pathlib import Path
import re
import sys


def recovery_action(observation):
    worktree = observation.get("worktree")
    session = observation.get("session")
    operation = observation.get("operation")
    if worktree not in ("matching", "absent", "unknown", "conflict"):
        raise ValueError("worktree observation is required")
    if session not in ("active", "resumable", "absent", "unknown", "conflict"):
        raise ValueError("session observation is required")
    if operation not in ("settled", "pending", "unknown"):
        raise ValueError("operation observation is required")

    if worktree == "conflict" or session == "conflict":
        return "blocked"
    if worktree == "matching" and session == "active":
        return "reuse"
    if operation == "pending":
        return "wait"
    if operation == "unknown" or worktree == "unknown" or session == "unknown":
        return "inspect"
    if worktree == "matching":
        return "resume" if session == "resumable" else "launch"
    if session == "absent":
        return "create"
    return "blocked"


def integration_inputs(snapshot, allow_unknown=False):
    revisions = snapshot.get("revisions")
    if not isinstance(revisions, dict) or len(revisions) < 2:
        raise ValueError("revisions must identify at least two repositories")
    normalized = {}
    for repository, sha in revisions.items():
        if not isinstance(repository, str) or not repository.strip():
            raise ValueError("repository identity is required")
        if sha is None and allow_unknown:
            normalized[repository] = None
        elif isinstance(sha, str) and re.fullmatch(r"[a-fA-F0-9]{40}(?:[a-fA-F0-9]{24})?", sha):
            normalized[repository] = sha.lower()
        else:
            raise ValueError(f"{repository}: use a full commit SHA for a known clean input")

    fields = ("contract", "environment", "check")
    values = tuple(snapshot.get(field) for field in fields)
    if not all(isinstance(value, str) and value.strip() for value in values):
        raise ValueError("contract, environment and check identities are required")
    return normalized, values


def integration_status(observation):
    current = observation.get("current")
    if not isinstance(current, dict):
        raise ValueError("current integration inputs are required")
    current_inputs = integration_inputs(current, allow_unknown=True)
    evidence = observation.get("evidence")
    if evidence is None:
        return "unverified"
    if not isinstance(evidence, dict):
        raise ValueError("integration evidence must be a JSON object")
    evidence_inputs = integration_inputs(evidence)
    outcome = evidence.get("outcome")
    proof = evidence.get("proof")
    if outcome not in ("pass", "fail") or not isinstance(proof, str) or not proof.strip():
        raise ValueError("integration evidence requires a pass/fail outcome and a proof reference")
    if None in current_inputs[0].values():
        return "unverified"
    if current_inputs != evidence_inputs:
        return "stale"
    return outcome


def delivery_readiness(observation):
    if observation.get("phase") not in ("implementation", "merge", "rollout"):
        raise ValueError("use an implementation, merge or rollout phase")
    prerequisites = observation.get("prerequisites")
    if not isinstance(prerequisites, dict):
        raise ValueError("prerequisites must be an object of observed prerequisite states")
    allowed = ("passed", "pending", "running", "failed", "blocked", None)
    if any(not name.strip() or status not in allowed for name, status in prerequisites.items()):
        raise ValueError("each prerequisite needs an identity and an observed state")
    requires_integration = observation.get("requires_integration")
    if not isinstance(requires_integration, bool):
        raise ValueError("requires_integration must be explicitly true or false")

    evidence_status = "pass"
    if requires_integration:
        integration = observation.get("integration")
        if integration is None:
            evidence_status = "unverified"
        elif isinstance(integration, dict):
            evidence_status = integration_status(integration)
        else:
            raise ValueError("integration must be an integration observation")
    if evidence_status == "fail" or any(
        status in ("failed", "blocked") for status in prerequisites.values()
    ):
        return "blocked"
    if evidence_status != "pass" or any(
        status != "passed" for status in prerequisites.values()
    ):
        return "wait"
    return "ready"


def execution_route(observation):
    action = observation.get("action")
    if action == "research":
        return "read-only"
    if action not in ("inspect", "create", "launch", "resume", "verify"):
        raise ValueError("use a research, inspect, create, launch, resume or verify action")

    capability = observation.get("capability")
    routes = {
        "available": "available",
        "manual": "manual",
        "unavailable": "blocked",
        "unknown": "inspect",
    }
    if capability not in tuple(routes):
        raise ValueError("an observed host capability is required")
    if action == "verify":
        required = observation.get("required_runtime")
        observed = observation.get("observed_runtime")
        if not isinstance(required, str) or not required.strip():
            raise ValueError("the target project's required runtime is needed")
        if observed is not None and (not isinstance(observed, str) or not observed.strip()):
            raise ValueError("observed_runtime must identify the runtime or be null")
        if capability != "unavailable":
            if observed is None:
                return "inspect"
            if observed != required:
                return "blocked"
    return routes[capability]


def main(argv=None):
    checks = {
        "recovery": recovery_action,
        "integration": integration_status,
        "delivery": delivery_readiness,
        "execution": execution_route,
    }
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", choices=checks)
    parser.add_argument("observation", type=Path)
    args = parser.parse_args(argv)
    try:
        observation = json.loads(args.observation.read_text(encoding="utf-8-sig"))
        if not isinstance(observation, dict):
            raise ValueError("observation must be a JSON object")
        print(checks[args.check](observation))
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
