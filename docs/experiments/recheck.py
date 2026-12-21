"""Compare verification scopes for two committed candidates offline."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts import skill_regression as gate

SHA = re.compile(r"[0-9a-f]{40}")
TAG = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+")


def git(*args, data=None):
    env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="",
               GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0")
    return subprocess.check_output(
        ["git", "--no-replace-objects", *args], input=data, env=env,
        stderr=subprocess.DEVNULL)


def require_commit(value):
    gate.require(SHA.fullmatch(value) and git("cat-file", "-t", value) == b"commit\n",
                 "expected exact local commit")


def entries(commit):
    result = {}
    for entry in git("ls-tree", "-rz", commit).decode().split("\0"):
        if entry:
            meta, path = entry.split("\t", 1)
            result[path] = meta
    return result


def changed(before, after):
    return sorted(path for path in before.keys() | after.keys()
                  if before.get(path) != after.get(path))


def outstanding_base_paths(base, head, base_entries, head_entries):
    gate.require(git("rev-parse", "--is-shallow-repository") == b"false\n",
                 "complete ancestry is required")
    common = git("merge-base", "--all", base, head).decode().splitlines()
    gate.require(common and all(SHA.fullmatch(pin) for pin in common), "missing common ancestry")
    # With several merge bases, retain every potential base change for manual
    # inspection. No virtual merge base or candidate merge is constructed.
    candidates = {path for pin in common for path in changed(entries(pin), base_entries)}
    return sorted(path for path in candidates if base_entries.get(path) != head_entries.get(path))


def revision(base, head, comparison):
    tree = git("rev-parse", head + "^{tree}").decode().strip()
    return dict(base=base, head=head, tree=tree,
                review_digest=gate.digest([base, head]),
                plan_digest=gate.digest(comparison),
                delivery_digest=comparison["deliveries"][1],
                release_changed=comparison["changed"], affected=comparison["affected"],
                cases=len(comparison["cases"]), pairs=comparison["pairs"],
                observations=comparison["observations"],
                reserved_native=comparison["deliveries"] == gate.DELIVERIES)


def checklist(old, new, evidence_changed, policy_changed, missing_base_delivery, missing_base_evidence, missing_base_policy):
    checks = {}

    def add(name, status, reason):
        checks[name] = dict(status=status, reason=reason)

    head_changed = old["head"] != new["head"]
    review_changed = old["review_digest"] != new["review_digest"]
    for name in ("generation", "validation", "full_tests"):
        add(name, "recheck" if head_changed else "retain",
            "Candidate revision changed; verify applicable checks on the new revision."
            if head_changed else "Candidate revision is identical; locate exact existing evidence.")
    for name in ("ci_revision", "independent_review", "pr_approval"):
        add(name, "recheck" if review_changed else "retain",
            "Base/head binding changed; obtain evidence for the new PR revision."
            if review_changed else "Base/head binding is identical; locate exact existing evidence.")

    native_changed = new["reserved_native"] and review_changed
    plan_changed = old["plan_digest"] != new["plan_digest"] or policy_changed
    for name in ("paired_observations", "independent_assessment", "owner_confirmation"):
        if missing_base_delivery:
            add(name, "recheck", "Delivery drift in the new PR base is absent from the head; verify the actual merged candidate and its required plan.")
        elif missing_base_policy:
            add(name, "recheck", "Policy drift in the PR base is absent from the head; verify the actual merged candidate under its applicable trusted policy.")
        elif not new["affected"]:
            add(name, "no_required_observations", "New delivery matches the pinned release.")
        elif native_changed:
            add(name, "recheck", "Reserved native comparison requires its exact registered binding and manual gate verification.")
        elif plan_changed:
            add(name, "recheck", "Propose fresh paired evidence and assessment for the current trusted plan; seek authorization first.")
        elif (evidence_changed or missing_base_evidence) and name != "paired_observations":
            add(name, "recheck", "Committed evidence metadata changed or differs from the new base; verify the actual candidate, exact assessment and owner record again.")
        else:
            add(name, "retain", "Plan is unchanged; reuse only existing evidence verified against the applicable gate and current inputs.")
    return checks


def compare(release_tag, release_sha, old_base, old_head, new_base, new_head):
    gate.require(TAG.fullmatch(release_tag), "expected stable release tag")
    for value in (release_sha, old_base, old_head, new_base, new_head):
        require_commit(value)
    tag_oid = git("show-ref", "--verify", "--hash", "refs/tags/" + release_tag).decode().strip()
    gate.require(SHA.fullmatch(tag_oid), "invalid tag object")
    pinned_tag = git("rev-parse", "--verify", tag_oid + "^{commit}").decode().strip()
    gate.require(pinned_tag == release_sha, "release pin mismatch")
    with patch.object(gate, "git", git):
        old_plan = gate.plan(release_tag, release_sha, old_head)
        new_plan = gate.plan(release_tag, release_sha, new_head)
        delta = gate.plan(release_tag, old_head, new_head)
    old = revision(old_base, old_head, old_plan)
    new = revision(new_base, new_head, new_plan)
    old_entries, new_entries = entries(old_head), entries(new_head)
    old["evidence_record_present"] = gate.EVIDENCE in old_entries
    new["evidence_record_present"] = gate.EVIDENCE in new_entries
    paths = changed(old_entries, new_entries)
    new_base_entries = entries(new_base)
    base_paths = changed(entries(old_base), new_base_entries)
    missing_base_paths = outstanding_base_paths(new_base, new_head, new_base_entries, new_entries)
    missing_base_delivery = [p for p in missing_base_paths if gate.relevant(p)]
    missing_base_evidence = gate.EVIDENCE in missing_base_paths
    evidence_changed = gate.EVIDENCE in paths
    policy_files = {"scripts/skill_regression.py", "scripts/skill-regression.md"}
    missing_base_policy = sorted(policy_files.intersection(missing_base_paths))
    policy_changed = bool(policy_files.intersection(paths + base_paths) or missing_base_policy)
    return dict(schema="recheck-v1", release=dict(tag=release_tag, sha=release_sha, policy=gate.POLICY,
                             policy_source_sha256=hashlib.sha256(Path(gate.__file__).read_bytes()).hexdigest()),
                old=old, new=new,
                changes=dict(head_changed=old_head != new_head, base_changed=old_base != new_base,
                             tree_changed=old["tree"] != new["tree"], base_paths=base_paths,
                             missing_base_delivery_paths=missing_base_delivery,
                             missing_base_evidence=missing_base_evidence,
                             missing_base_policy_paths=missing_base_policy,
                             delivery_paths=delta["changed"],
                             non_delivery_paths=[p for p in paths if not gate.relevant(p) and p != gate.EVIDENCE],
                             evidence_metadata_changed=evidence_changed, policy_files_changed=policy_changed,
                             affected=delta["affected"], cases=len(delta["cases"])),
                checks=checklist(old, new, evidence_changed, policy_changed, missing_base_delivery, missing_base_evidence, missing_base_policy),
                limits=["Release reference is caller-pinned and local; publication and latest release are unverified.",
                        "Both plans use current trusted policy. Rerun against the actual release and trusted policy if either changes.",
                        "Retain means eligible scope only; evidence availability, validity, CI, review, approval and live outcomes are unverified.",
                        "No checklist item grants authority to execute an evaluation, merge or publish."])


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid arguments. See --help.\n")


def main():
    parser = Parser(description=__doc__)
    for arg in ("release-tag", "release-sha", "old-base", "old-head", "new-base", "new-head"):
        parser.add_argument("--" + arg, required=True)
    args = parser.parse_args()
    try:
        report = compare(**vars(args))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError, subprocess.SubprocessError):
        sys.exit("Cannot compare pinned local commits with the trusted policy. Check exact commit and release pins, local objects, complete ancestry and delivery fixtures.")
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
