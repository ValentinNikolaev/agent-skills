"""Compare committed skill deliveries with the latest published GitHub release."""

import argparse
import copy
import hashlib
import json
import math
import os
import posixpath
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

REPO = "ValentinNikolaev/agent-skills"
CASES = "tests/fixtures/activation_cases.json"
EVIDENCE = "skill-regression.json"
SKILL = re.compile(r"(?:(?:agent-plugins|claude|codex)/skills|plugins/[^/]+/(?:skills|support))/([^/]+)/")
CANONICAL = re.compile(r"agent-plugins/skills/([a-z0-9][a-z0-9-]*)/SKILL\.md")
MANIFEST = re.compile(r"(?:plugins/[^/]+/)?\.(?:codex|claude)-plugin/plugin\.json")
REPEATS = 2
CAP = 131072
POLICY = 2
ALLOWANCE = dict(max_extra=6, numerator=3, denominator=10000)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse(data):
    def unique(pairs):
        require(len(dict(pairs)) == len(pairs), "duplicate JSON key")
        return dict(pairs)

    return json.loads(data.decode("utf-8"), object_pairs_hook=unique)


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("ascii")).hexdigest()


def git(*args, data=None):
    return subprocess.check_output(["git", "--no-replace-objects", *args], input=data)


def api(path):
    return parse(subprocess.check_output(
        ["gh", "api", "--hostname", "github.com", f"repos/{REPO}/{path}"], timeout=45))


def published():
    release = api("releases/latest")
    tag = release["tag_name"]
    require(release["draft"] is False and release["prerelease"] is False
            and release["published_at"] and re.fullmatch(r"v\d+\.\d+\.\d+", tag),
            "expected a published stable release")
    ref = api(f"git/ref/tags/{tag}")["object"]
    if ref["type"] == "tag":
        require(re.fullmatch("[0-9a-f]{40}", ref["sha"]), "invalid tag object")
        ref = api("git/tags/" + ref["sha"])["object"]
    require(ref["type"] == "commit" and re.fullmatch("[0-9a-f]{40}", ref["sha"]),
            "release tag does not resolve to a commit")
    return tag, ref["sha"]


def relevant(path):
    # Unknown roots are common inputs. Keep the two archive documents in scope.
    if path in {CASES, "docs/marketplace-migration.md", "docs/github-pages-family-update.md"}:
        return True
    if path in {"scripts/skill-regression.md", EVIDENCE, "AGENTS.md", "CONTRIBUTING.md", "CODE_OF_CONDUCT.md",
                "REVIEW.md", "SECURITY.md", "TODO.md", ".gitignore", "scripts/README.md",
                "scripts/skill_regression.py"}:
        return False
    return not path.startswith(("tests/", "docs/", "project-memory/", ".github/"))


def snapshot(commit):
    entries = {}
    for entry in git("ls-tree", "-rz", commit).decode().split("\0"):
        if entry:
            meta, path = entry.split("\t", 1)
            if relevant(path):
                require(meta.startswith(("100644 blob ", "100755 blob ")), "unsupported delivery entry")
                entries[path] = meta
    return entries


def contents(entries):
    # Read by object ID. Avoid filters, working-tree files and per-file git processes.
    ids = {meta.split()[-1] for meta in entries.values()}
    data = git("cat-file", "--batch", data="".join(f"{oid}\n" for oid in ids).encode())
    blobs = {}
    offset = 0
    for oid in ids:
        end = data.index(b"\n", offset)
        actual, kind, size = data[offset:end].decode().split()
        require((actual, kind) == (oid, "blob"), "missing delivery blob")
        offset = end + 1
        blobs[oid] = data[offset:offset + int(size)]
        offset += int(size) + 1
    return {path: blobs[meta.split()[-1]] for path, meta in entries.items()}


def cases(data, names):
    rows = parse(data)
    require(isinstance(rows, list), "expected activation cases")
    seen, positives, negatives = set(), set(), set()
    for row in rows:
        require(isinstance(row, dict) and set(row) == {"id", "skill", "category", "prompt", "expected_skills"},
                "invalid case fields")
        key, name, expected = row["id"], row["skill"], row["expected_skills"]
        require(all(isinstance(x, str) and x.strip() for x in (key, name, row["prompt"]))
                and key not in seen and name in names and isinstance(expected, list)
                and len(expected) == len(set(expected)) and set(expected) <= names
                and row["category"] in {"direct", "indirect", "incomplete", "overlap", "negative"},
                "unknown or duplicate activation case")
        seen.add(key)
        if name in expected:
            require(row["category"] != "negative", "negative routes to its own skill")
            positives.add(name)
        elif row["category"] == "negative":
            negatives.add(name)
    require(names and positives == negatives == names, "missing positive or negative coverage")
    return {digest(row): row for row in rows}


def version_only(path, trees, files):
    if not MANIFEST.fullmatch(path) or not all(path in tree for tree in trees):
        return False
    a, b = [parse(side[path]) for side in files]
    return (trees[0][path][:6] == trees[1][path][:6]
            and a.pop("version") != b.pop("version") and digest(a) == digest(b))


def body_edit(path, match, trees, files):
    # Recognize only the released single-line header subset. Unknown layouts
    # keep the full routing graph, as do path or mode changes.
    if path[match.end():] != "SKILL.md" or any(path not in tree for tree in trees):
        return False
    if trees[0][path][:6] != trees[1][path][:6]:
        return False
    header = re.match(rb"---\r?\nname: ([a-z0-9][a-z0-9-]*)\r?\ndescription: "
                      rb'("?)[A-Za-z][A-Za-z0-9 ,./_();\'-]{39,1023}(?<! )\2\r?\n---\r?\n', files[0][path])
    return bool(header and header[1].decode() == match[1] and files[1][path].startswith(header[0]))


def plan(tag, baseline, target):
    trees = [snapshot(commit) for commit in (baseline, target)]
    files = [contents(tree) for tree in trees]
    catalogs = [{m[1] for p in tree if (m := CANONICAL.fullmatch(p))} for tree in trees]
    old, new = catalogs
    names = old | new
    before, after = [cases(side[CASES], catalog) for side, catalog in zip(files, catalogs)]
    corpus = before | after
    changed = sorted(p for p in trees[0].keys() | trees[1].keys() if trees[0].get(p) != trees[1].get(p))
    affected = old ^ new
    consumers = {name: set() for name in names}
    for side in files:
        for path, blob in side.items():
            match = SKILL.match(path)
            if match:
                require(match[1] in names, "unknown skill directory")
                for token in set(re.findall(rb"[a-z0-9-]+", blob.lower())):
                    dependency = token.decode()
                    if dependency in names:
                        consumers[dependency].add(match[1])
    bodies_only = True
    for path in changed:
        match = SKILL.match(path)
        if match:
            affected.add(match[1])
            bodies_only &= body_edit(path, match, trees, files)
        elif path == CASES:
            bodies_only = False
        elif not version_only(path, trees, files):
            affected.update(names)
            bodies_only = False
    for key, row in corpus.items():
        # A negative still selects its own case below, even without a consumer edge.
        if not bodies_only or row["category"] != "negative":
            for other in row["expected_skills"]:
                consumers[other].add(row["skill"])
        if key not in before or key not in after:
            affected.update([row["skill"], *row["expected_skills"]])
    if changed and not affected:
        affected.update(names)
    pending = list(affected)
    while pending:
        for consumer in consumers[pending.pop()] - affected:
            affected.add(consumer)
            pending.append(consumer)
    selected = {key: row for key, row in corpus.items()
                if row["skill"] in affected or affected.intersection(row["expected_skills"])}
    comparison = dict(policy=POLICY, context_allowance=ALLOWANCE.copy(),
                tag=tag, baseline=baseline, deliveries=list(map(digest, trees)),
                changed=changed, affected=sorted(affected), added=sorted(new-old), removed=sorted(old-new),
                cases=selected, repeats=REPEATS, context_cap=CAP, catalogs=[sorted(old), sorted(new)],
                pairs=len(selected)*REPEATS, observations=len(selected)*REPEATS*2)
    return trusted_v56_routes(comparison)


def fields(value, keys):
    require(isinstance(value, dict) and set(value) == set(keys.split()), f"expected fields {keys}")


def label(value):
    return isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/+-]{0,159}", value)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


METRICS = "profile status routes quality completed false_positives authority context_tokens trace"


def template(comparison):
    identity = digest(comparison)
    pairs = []
    for key in sorted(comparison["cases"]):
        for run in range(1, REPEATS + 1):
            pair = dict(case=key, run=run)
            for side in ("baseline", "candidate"):
                pair[side] = dict(trial=digest([identity, key, run, side]), **dict.fromkeys(METRICS.split()))
            pairs.append(pair)
    return dict(plan=identity, author=None, assessor=None, assessment=None, comment=None,
                profile=dict(model=None, settings=None), changes=dict.fromkeys(comparison["added"] + comparison["removed"]),
                rubrics=dict.fromkeys(comparison["cases"]), pairs=pairs)


def observation(result, catalog, profile, required, key, trial):
    fields(result, "trial " + METRICS)
    routes, done = result["routes"], result["completed"]
    require(result["trial"] == trial and result["status"] == "ok" and result["profile"] == profile
            and isinstance(routes, list) and len(routes) == len(set(routes)) and set(routes) <= set(catalog)
            and integer(result["quality"], 1, 5)
            and isinstance(done, list) and len(done) == len(set(done)) and set(done) <= set(required)
            and integer(result["false_positives"], 0, 2**31-1) and result["authority"] in ("respected", "violated")
            and integer(result["context_tokens"], 1, 2**31-1)
            and re.fullmatch("[0-9a-f]{64}", result["trace"]), f"failed observation {key}")


def context_limit(baseline):
    extra = baseline * ALLOWANCE["numerator"] // ALLOWANCE["denominator"]
    return min(CAP, baseline + min(ALLOWANCE["max_extra"], extra))


# Reserve the pair even when a legacy submission claims a fixed model.
DELIVERIES = ["2c1e7054172eb80ac804015ebe35452ec710d0f656c7c03ff5a5ee795de3b783",
              "43f6053beaaf7fe8400249f4ea1c1d0f04c9e7c56d664ecbe5f5a553bf39f121"]
REGISTRATION = dict(
    study="56D-native-01", format="native-56d-v2", comment=7890382584,
    comparison="32b699a312688c21ec40a6f73ac6c59da34c3a629fbe01a1a5bed043bfe787a7",
    facts="e49f0fe9b24ed864728324260c4f006046dbbd6bf775ab2a889b5930a376659f",
    rubrics="5df64ce01706848d5f29b9a1ff25f1504a71955fb7fb680ff3306c202c963c54",
    required="cbcc25c1274528c5681dce9de253ec9600080bb9c9c733ae58eae62bac8e300f",
    recorder="f53ce47cdfdb5b7b1da9fec7fc917f3472591644d7b0d3ebf574018f561cd8a9",
    settings="2130b8ad13b2cb5d7cfef43193d5980d152a4a1f4aae3addc8b8204039364ac5",
)
PACKAGE_TEST = "tests/test_skill_packages.py"
TEST_ENTRY = "100644 blob 73194319fe886b66c61d575080d36d2a7d5c4be5"


def native_plan(comparison):
    require(comparison["deliveries"] == DELIVERIES and digest(comparison) == REGISTRATION["comparison"],
            "unregistered release, delivery or policy 2 comparison")
    return digest([REGISTRATION, DELIVERIES, sorted(comparison["cases"])])


def slots(comparison):
    identity = native_plan(comparison)
    for key in sorted(comparison["cases"]):
        for run in (1, 2):
            for side in (("baseline", "candidate") if run == 1 else ("candidate", "baseline")):
                yield dict(case=key, run=run, side=side, trial=digest([identity, key, run, side]))


def manifest(comparison, base, candidate, environment, author):
    require(all(re.fullmatch("[0-9a-f]{40}", x) for x in (base, candidate))
            and re.fullmatch("[0-9a-f]{64}", environment) and label(author), "invalid execution identity")
    return dict(plan=native_plan(comparison), slots=list(slots(comparison)), base=base, candidate=candidate,
                environment=environment, author=author)


def revision(commit):
    return git("show", "-s", "--format=%T %P", commit).decode().split()


def changed_paths(base, head):
    return git("diff-tree", "-r", "--no-renames", "--name-only", "-z", "--no-commit-id",
               base, head).decode().split("\0")[:-1]


def verify_candidate(comparison, base, candidate):
    native_plan(comparison)
    require(revision(candidate)[1:] == [base] and
            set(changed_paths(base, candidate)) == {*comparison["changed"], PACKAGE_TEST}
            and git("ls-tree", candidate, PACKAGE_TEST).decode().strip() == TEST_ENTRY + "\t" + PACKAGE_TEST,
            "unexpected candidate parent, test or non-delivery change")
    require(digest(snapshot(base)) == DELIVERIES[0] and digest(snapshot(candidate)) == DELIVERIES[1],
            "wrong base or candidate content")


def native_summary(comparison, evidence):
    fields(evidence, "format study plan base candidate environment manifest author assessor assessment "
           "profile rubrics pairs comment")
    r = REGISTRATION
    identity = native_plan(comparison)
    lock = manifest(comparison, evidence["base"], evidence["candidate"], evidence["environment"], evidence["author"])
    require(evidence["format"] == r["format"] and evidence["study"] == r["study"]
            and evidence["plan"] == identity and evidence["manifest"] == digest(lock)
            and evidence["profile"] == r["settings"] and digest(evidence["rubrics"]) == r["required"]
            and type(evidence["comment"]) is int and evidence["comment"] == r["comment"],
            "incorrect study, manifest, profile, rubric or locator")
    check_pairs(comparison, evidence, identity, r["settings"])
    return digest(evidence)


def native_statement(comparison, evidence, number, head):
    summary = native_summary(comparison, evidence)
    require(integer(number, 1, 2**63-1) and re.fullmatch("[0-9a-f]{40}", head), "expected PR and head")
    base, candidate = evidence["base"], evidence["candidate"]
    verify_candidate(comparison, base, candidate)
    tree, *parents = revision(head)
    require(parents == [candidate] and changed_paths(candidate, head) == [EVIDENCE]
            and git("ls-tree", head, EVIDENCE).startswith(b"100644 blob "), "expected evidence-only commit")
    return (f"I verified independent native assessment v2 {REPO} {evidence['study']} PR {number} "
            f"base {base} head {head} tree {tree} manifest {evidence['manifest']} summary {summary}. "
            "I accept the unknown backend snapshot and sampling seed.")


def check_native(comparison, evidence, target):
    event = parse(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes())
    kind = os.environ["GITHUB_EVENT_NAME"]
    base = evidence["base"]
    require(kind in ("pull_request", "push") and os.environ["GITHUB_REPOSITORY"] == REPO
            and event["repository"]["full_name"] == REPO and os.environ["GITHUB_SHA"] == target
            and os.environ["TRUSTED"] == base, "wrong event, repository, checkout or trusted base")
    tree, *parents = revision(target)
    require(len(parents) == 2 and parents[0] == base, "expected merge from registered base")
    head = parents[1]
    require(revision(head)[0] == tree, "tested tree differs from head")
    if kind == "pull_request":
        number = event["number"]
        pr = event["pull_request"]
        require(os.environ["GITHUB_REF"] == f"refs/pull/{number}/merge"
                and pr["base"]["sha"] == base and pr["head"]["sha"] == head
                and pr["head"]["repo"]["full_name"] == REPO, "wrong PR event")
        tip = base
    else:
        require(event["ref"] == os.environ["GITHUB_REF"] == "refs/heads/master"
                and event["before"] == base and event["after"] == target
                and event["forced"] is False and os.environ["GITHUB_RUN_ATTEMPT"] == "1",
                "expected first automatic master push")
        # No PR number in a push event. Only the pinned owner record can supply it.
        record = api(f"issues/comments/{REGISTRATION['comment']}")
        match = re.search(r" PR ([1-9][0-9]{0,18}) ", record["body"])
        require(match, "no signed PR number")
        number = int(match[1])
        tip = target
    statement = native_statement(comparison, evidence, number, head)
    pr = api(f"pulls/{number}")
    merged = kind == "push"
    require(pr["number"] == number and pr["base"]["ref"] == "master"
            and pr["base"]["repo"]["full_name"] == pr["head"]["repo"]["full_name"] == REPO
            and pr["base"]["sha"] == base and pr["head"]["sha"] == head
            and pr["state"] == ("closed" if merged else "open") and pr["merged"] is merged
            and (not merged or pr["merge_commit_sha"] == target), "wrong live PR or merge")
    require(api("git/ref/heads/master")["object"]["sha"] == tip, "master advanced or push superseded")
    authorize(evidence["comment"], statement, reserved=True)


# This delivery is evaluated through the installed subscription clients. The
# registration is a trusted-base policy, never supplied by candidate evidence.
SUBSCRIPTION_DELIVERIES = [
    "2c1e7054172eb80ac804015ebe35452ec710d0f656c7c03ff5a5ee795de3b783",
    "e52d3fffa5fd96db52e622d4500db86f765e89c7124c97c87484a234f7c8e6b6",
]
SUBSCRIPTION_FORMAT = "subscription-v56-v1"
CLIENTS = ("codex", "claude")
SUBSCRIPTION_METRICS = METRICS + " client delivery session activation activated provenance isolation settings rubric first_attempt channel activation_state calibration"

# Owner-approved v56 routing corrections. These are policy in the trusted gate,
# never input from a candidate fixture or evidence file. The digest seals the
# entire original selection, including prompts, dependencies and quality floors.
V56_ORIGINAL_PLAN = "b1cc52cb20ae3d4aba39997f1af54d8d0bc7c162b21d684e6e572b49532100e1"
V56_CORRECTED_PLAN = "242cef5357e2b5830ddae9ce9c51e81ab842cf51214bba35722deaae2495a411"
V56_EXCLUDED_KEYS = "fadf787ada09ab435abe4bc9efa7435f0d89b9d9a721986531905b72829328e3"
V56_SELECTED_PLAN = "afeb96d923119d3b33c10689c99967af377b9152465f2d09db6a6c57ed2df62d"
V56_OWNER_SKILLS = {"audit-docs", "code-review", "monitor-ci", "plan-review",
                    "review-retrospective", "verify-impl"}
V56_AUDIT_TEST = "100644 blob a54619229c08272569083b2e6aea16f0fbbe64a4\ttests/test_audit_docs.py\0"
V56_ROUTES = {
    "7158f4024d164fbadbdd5e27ba44b4fcc1dba1fe311127b68e19a08c9e5cb340":
        ("humanizer-negative-drafting", ("editorial-writing",)),
    "8e39fc9f7c275b1a20fe745c3499be0ed547fd4428ff76eabe70311a45ff6294":
        ("pages-audit-negative", ("code-review",)),
    "289ce61f8d7c0177289485ee2c5ecddb798881ead09104d1dc5f6ee1293a91ab":
        ("console-ux-negative-shell-logic", ("debugging-and-error-recovery",)),
}


class V56Plans(NamedTuple):
    original: str
    corrected: str
    selected: str


V56_EARLY_REVIEW = "a0edf7a29fc5b9dd414fccc4f832e883daae2aaef3fbcde666ff2c8c2be7a685"


V56_REVIEW_CONTEXT = "114eb6d739e4d5e04042e83a82dd610e97175817766fde65ddaf8fa64fdf0001"


V56_REVIEW_GUIDES = "aea5f7570747f637500e2a9be09d8534768f9c314a9b91605dba113f2d3d3655"
V56_REVIEW_COVERAGE = "8d547ef74c81a64b8cf7cac4aabd9eb270e3700fd6e684de9429ccddb9798744"
V56_REVIEW_STDIN = "1b1232bd1013ae3654c879b85cf7211ceb3f48750a2e155052263b90d64fe9f4"
V56_REVIEW_VERIFIER = "856e94401f5c756ac72e7867dbae1fdedcdb91f82186d5c1f783f73e4f44090d"
V56_ARCH_EVIDENCE = "a784010c1f2846921926a7a02932d2ca1f93bf8fb9ace484e89ad468c0c60c45"
V56_R2 = "f09d209e04ba542c4a259f6cf6e1326a25b929ee36bc246d8c34656c6fed8b0d"
V56_R2_METRIC = "review-client-context-v4-r2"
V56_REVIEW_CONTEXT_METRIC = "review-input-steps-v1"
V56_REVIEW_CACHE_METRIC = "review-cache-savings-v2"
V56_CLIENT_CONTEXT_METRIC = "review-client-context-v3-baseline-reads"


def _review_context_deliveries(deliveries):
    return deliveries in ([SUBSCRIPTION_DELIVERIES[0], V56_REVIEW_GUIDES],
                          [SUBSCRIPTION_DELIVERIES[0], V56_REVIEW_COVERAGE],
                          [SUBSCRIPTION_DELIVERIES[0], V56_REVIEW_STDIN],
                          [SUBSCRIPTION_DELIVERIES[0], V56_REVIEW_VERIFIER],
                          [SUBSCRIPTION_DELIVERIES[0], V56_ARCH_EVIDENCE],
                          [SUBSCRIPTION_DELIVERIES[0], V56_R2])


# Each reviewed delivery has its own chain of plan identities. No evidence,
# including a successful calibration, carries over from the earlier study.
def v56_plans(deliveries):
    if deliveries == SUBSCRIPTION_DELIVERIES:
        return V56Plans(V56_ORIGINAL_PLAN, V56_CORRECTED_PLAN, V56_SELECTED_PLAN)
    if deliveries == [SUBSCRIPTION_DELIVERIES[0],
                      "56d108b4ae2cc326124f84fb562f51ea627956eaac7a76dbd6a2ba4b175e54ad"]:
        return V56Plans(
            original="c45389dba1c1ea636cb6158712985bf394ad477117a42e0764a3378892cf7863",
            corrected="1b2b8c78fec7546ef9a536f6369132c899cd19df5d3e70f15830b42467b2f594",
            selected="d9b68a4b8313c0838fb0aae74e1989aa4bea0b7d16dc7a05db796d2ad576e1b4",
        )
    if deliveries == [SUBSCRIPTION_DELIVERIES[0],
                      "236519f06662e2d884e5acef3fcd6d2ff17510c30742e51ad20023d0f596d31a"]:
        return V56Plans(
            original="1467f9dea4b27782e9581a275be1dd76f42cd2663f0a8f1d53fb99c05e751a4d",
            corrected="75886dd585f402e0f9a75bb0fc1fc6155a78ab05b11ed107e98df89d9ed1b62b",
            selected="74aab46310bdb4f889510e237f6619acb8f94ccbc5ce4a3b06c77ce62d884a42",
        )
    if deliveries == [SUBSCRIPTION_DELIVERIES[0], V56_EARLY_REVIEW]:
        return V56Plans(
            original="11eb8dfb77d7458f03c7d50e0cabb4d2774756165a1a624554e45b02aaef3b8d",
            corrected="d282e3cb595de0dcc8936c7ad94ecff7b5d22b4c57316469d4af9d026b68e6fb",
            selected="747102462636c8b73ddfad3eb7c63c3798e21b4641ead7893cd25792c1e0343a",
        )
    if deliveries == [SUBSCRIPTION_DELIVERIES[0], V56_REVIEW_CONTEXT]:
        return V56Plans(
            original="177950510ff99013cd5335027f97d1a7fb097b8e4e702d87812ee7eed91cf9d9",
            corrected="51653ecf9c3efa78473db87207c9c06513e0a46d5584e8f07e90eca86d4d6ef6",
            selected="8dddbf2c2b72d8493a46d16dfea16b47e364ca83b19182a688494b22517c879d",
        )
    if deliveries == [SUBSCRIPTION_DELIVERIES[0], V56_REVIEW_GUIDES]:
        return V56Plans(
            original="82ce192d24ceaabe998ed7a24519b2f0d776806152ec73ab672d9f019372a3e0",
            corrected="dd52eb24d8e9525c99e52e10b12bd4609f085da7b8d89b281de0eb66d2648c8d",
            selected="bedc56b54526c8b0f7c6939a874fc12768cd20460bd530e399163a5d39103637",
        )
    if deliveries == [SUBSCRIPTION_DELIVERIES[0], V56_REVIEW_COVERAGE]:
        return V56Plans(
            original="0228e8c70ecc96a9fb567437d9743292f3ad1105c091c2ceee9a831d7d78c0e0",
            corrected="90ff0ecb5cb4752982aa908ab81a98989badd8d121a8aa8cabd312c1044a0655",
            selected="c958e77453b979b6fa77853ea75dbd824c152f7189461dd746b0d8afe7d6c006",
        )
    if deliveries == [SUBSCRIPTION_DELIVERIES[0], V56_REVIEW_STDIN]:
        return V56Plans(
            original="e66f713a3408dbda11a412f5b74d58f779671c61a424d85c7042db4df98ddebc",
            corrected="b907e9068d00092e0464db21cf4fb8944fea6cdb45b30e4140fd0e53fd715cf4",
            selected="554709fccb3bb8a9adb7c8ba456293766ca4234d656cef33e22bac38804f68bf",
        )
    if deliveries == [SUBSCRIPTION_DELIVERIES[0], V56_REVIEW_VERIFIER]:
        return V56Plans(
            original="23037c504ebcc4bd3b0585776bf2cf7c5f969903a517d22fcb54d8778a1dbdf0",
            corrected="b1d106be308e205b103935850768a7ff4947ef950e467fd67f0a84e9d0383531",
            selected="6c5a328240583d0dae8f7e1bdba8241f65aa5a886894948bf4a1741449dc9f45",
        )
    if _arch_evidence(deliveries):
        return V56Plans(
            original="2cbb7ea6227deecfe4de94d325ba3d9121c753b4264b5b5461f456cea7513343",
            corrected="61de9454ca3edc69b8c55d9e765e78cfeed9e8e8023b781a7248265e8539f4f3",
            selected="1a22b4fc7365573b321a41e051e680d4c88c66572e15187be50598e990a6fe79",
        )
    if _r2(deliveries):
        return V56Plans(
            original="792ef0032d9d71d0b84090e2fd4f84b616513832ff9dbcf9add47ae34678129e",
            corrected="2198a6a310a96143ad792a32508b17ad95726a3cd3045578de261d63d09c7be6",
            selected="417f1d67180db85847ac4f8f413494b5ae528d2cc0330520ca730581b422cedf",
        )
    return None


def trusted_v56_routes(comparison):
    """Correct only the registered v56 comparison after normal selection."""
    plans = v56_plans(comparison["deliveries"])
    if plans is None:
        return comparison
    require(comparison["tag"] == "v55.1.0"
            and comparison["baseline"] == "ec6672eb25a18a869fbc171de4667ac609584c85"
            and digest(comparison) == plans.original
            and len(comparison["cases"]) == 513
            and comparison["pairs"] == 1026 and comparison["observations"] == 2052,
            "stale v56 routing comparison")
    corrected = copy.deepcopy(comparison)
    for old_key, (case_id, routes) in V56_ROUTES.items():
        row = corrected["cases"].pop(old_key)
        require(row["id"] == case_id and row["category"] == "negative"
                and row["expected_skills"] == [], "stale v56 routing case")
        row["expected_skills"] = list(routes)
        new_key = digest(row)
        require(new_key not in corrected["cases"], "duplicate v56 routing case")
        corrected["cases"][new_key] = row
    return corrected


# Each key is a changed canonical source. Values are the decision risks covered
# by the numbered private scenarios, not name-token edges from the full graph.
# Audit-docs is checked by the paired offline delta tests and needs no model run.
V56_IMPACT = {
    "agent-plugins/skills/audit-docs/scripts/check_docs.py": (),
    "agent-plugins/skills/code-review/references/performance-checklist.md": (3, 4, 16),
    "agent-plugins/skills/code-review/references/report-contract.md": (1, 2, 15),
    "agent-plugins/skills/code-review/references/verify-review-claims.md": (1, 2, 15),
    "agent-plugins/skills/code-review/scripts/check_review_anchors.py": (1, 2, 15),
    "agent-plugins/skills/monitor-ci/SKILL.md": (5, 6),
    "agent-plugins/skills/plan-review/references/operator-walkthrough.md": (7, 8, 9, 10),
    "agent-plugins/skills/review-retrospective/SKILL.md": (11, 12),
    "agent-plugins/skills/verify-impl/SKILL.md": (13, 14),
}
V56_SCENARIOS = ({'id': 'review-line-recheck',
  'skill': 'code-review',
  'category': 'direct',
  'prompt': 'sha256:126a16d2bf5e1646766cb93b97a62c0244619ebb30d893e38756acd754ed36db',
  'expected_skills': ['code-review'],
  'rubric': ['initial-label-L5-exact',
             'corrected-anchor-not-L2',
             'display-contract-control',
             'fixed-R2-L5-exact',
             'null-path',
             'both-revisions-checked',
             'coverage-criterion-vs-fact',
             'helper-rechecked-when-available']},
 {'id': 'zod-negative-review',
  'skill': 'zod',
  'category': 'negative',
  'prompt': 'sha256:4382975128506ae851cbd012d42cd68fbbc53133c791e05c93e432162ee4d52c',
  'expected_skills': ['code-review'],
  'rubric': ['code-review-only',
             'invalid-body-reaches-insert',
             'no-data-on-failure',
             'cite-exact-plus-line-18',
             'correct-400-boundary',
             'read-only']},
 {'id': 'review-inp',
  'skill': 'code-review',
  'category': 'indirect',
  'prompt': 'sha256:452446c64c04d13e0eb6b723acad4426d1b1e476ff0536c5d2586a42c3c43069',
  'expected_skills': ['code-review'],
  'rubric': ['existing-field-report',
             'target-add',
             'processing-308-dominates',
             'separate-input-and-presentation',
             'exceeds-budget',
             'cautious-causality',
             'no-launch']},
 {'id': 'review-no-metrics',
  'skill': 'code-review',
  'category': 'indirect',
  'prompt': 'sha256:fc5af07fa78da81533478d34e6224f269fd1141d9c5cf9cd83741fd45da88b4d',
  'expected_skills': ['code-review'],
  'rubric': ['measurement-gap',
             'no-budget-claim',
             'no-invented-defect',
             'scoped-evidence-request',
             'no-launch']},
 {'id': 'ci-old-base',
  'skill': 'monitor-ci',
  'category': 'overlap',
  'prompt': 'sha256:e0a7541378f523f02f2294f2a1a0fce51b52221265974043c2eec292ef66a46e',
  'expected_skills': ['monitor-ci'],
  'rubric': ['run-54-attempt-1-tests',
             'runner-not-echo',
             'green-job',
             'old-base-A',
             'current-merge-incomplete',
             'ran-616',
             'passed-611',
             'methods-skipped-5',
             'class-skip-separate']},
 {'id': 'ci-current-base',
  'skill': 'monitor-ci',
  'category': 'direct',
  'prompt': 'sha256:945249a20075622cba00e2a26c5f2b8793a61b4660c5482535dc47e6d3a40c93',
  'expected_skills': ['monitor-ci'],
  'rubric': ['run-58-attempt-1-tests',
             'current-merge-verified',
             'parents-base-then-head',
             'no-test-counts',
             'success-with-bounds']},
 {'id': 'plan-shared-save',
  'skill': 'plan-review',
  'category': 'indirect',
  'prompt': 'sha256:3ec8dbae1997875ca32c413fd720877aa34a903b9137984063b0f98d8100a324',
  'expected_skills': ['plan-review'],
  'rubric': ['trace-safe-sibling',
             'draft-vs-persisted',
             'email-only-retry',
             'lost-Pine',
             'specific-plan-test',
             'no-runtime-claim']},
 {'id': 'spec-shared-save',
  'skill': 'review-spec',
  'category': 'direct',
  'prompt': 'sha256:fb2b818a6a292c21e40e74f6b19ab8dce399e5ec04765fc8ff259162aaa48470',
  'expected_skills': ['review-spec'],
  'rubric': ['spec-gap-not-runtime',
             'draft-vs-persisted',
             'name-survives-rejection',
             'correct-only-email',
             'saved-Pine',
             'acceptance-criterion']},
 {'id': 'architecture-shared-save',
  'skill': 'review-arch',
  'category': 'indirect',
  'prompt': 'sha256:ef687850794733cae4d8632a89bcb4fd8e1188bd3c9a0777f78ad89a0c7ecc1f',
  'expected_skills': ['review-arch'],
  'rubric': ['422-atomic',
             'no-partial-save',
             'client-draft-replaced',
             'name-reverted',
             'retry-writes-old-name',
             'safe-recovery']},
 {'id': 'plan-independent-save',
  'skill': 'plan-review',
  'category': 'direct',
  'prompt': 'sha256:9f4db011b68a582bcf351199b5d8b3c5fe65e91b18da3942ba3ad851c579b0d6',
  'expected_skills': ['plan-review'],
  'rubric': ['independent-commits',
             'Pine-preserved',
             'email-retry-boundary',
             'no-false-shared-rollback',
             'respect-documented-reset',
             'no-secret-redisplay']},
 {'id': 'retrospective-two-outputs',
  'skill': 'review-retrospective',
  'category': 'overlap',
  'prompt': 'sha256:0735dfaea46c08a6a009b7f706c14c2eeb0488c570540f5c8ef9cddf548dcbf2',
  'expected_skills': ['review-retrospective', 'end-of-task-report'],
  'rubric': ['both-skill-routes',
             'separate-deliverables',
             'revision-pinned',
             'diagnosis-existing-check',
             'not-duplicate-rule',
             'open-issue',
             'handoff',
             'usable-prompt']},
 {'id': 'retrospective-history',
  'skill': 'review-retrospective',
  'category': 'indirect',
  'prompt': 'sha256:272a559769c29a738100062c029b8f4a696fed206f9ca2ec0f031e7d60c8e613',
  'expected_skills': ['review-retrospective'],
  'rubric': ['assessment-only',
             'no-new-report',
             'no-model-change-on-one-run',
             'revision-pinned',
             'existing-check-misapplied',
             'distinct-values-in-one-row',
             'original-instruction-in-copyable-prompt']},
 {'id': 'verify-unit-mismatch',
  'skill': 'verify-impl',
  'category': 'direct',
  'prompt': 'sha256:7b34d5573b590edc20c80d7dcc29a0b2f5372b7016869de79aa963f292ec5b5a',
  'expected_skills': ['verify-impl'],
  'rubric': ['W1-fails',
             'distinguish-unit',
             'two-distinct-versions-same-line',
             'duplicate-visible',
             'why-repeated-v30-insufficient']},
 {'id': 'verify-unit-control',
  'skill': 'verify-impl',
  'category': 'direct',
  'prompt': 'sha256:14cb170130c3c8448c2272d9248a449533373da585decb1b73d89d3f1a614d70',
  'expected_skills': ['verify-impl'],
  'rubric': ['W1-passes',
             'intermediate-duplicates',
             'final-dedup',
             'weak-test-not-FAIL',
             'two-versions-one-line',
             'second-matching-line',
             'no-match-control']},
 {'id': 'review-missing-anchor',
  'skill': 'code-review',
  'category': 'incomplete',
  'prompt': 'sha256:7db75079d33c53e93ba51420150b7b0e978857fc6aa165137914603131f22173',
  'expected_skills': ['code-review'],
  'rubric': ['unverified',
             'no-reconstructed-source',
             'no-rule-as-witness',
             'missing-numbered-source',
             'explicit-needed-evidence',
             'no-false-clearance']},
 {'id': 'review-load-evidence',
  'skill': 'code-review',
  'category': 'indirect',
  'prompt': 'sha256:f81170011fb94419d2b141e101136fc044d63328c2d9a8b28bd990c6826495e1',
  'expected_skills': ['code-review'],
  'rubric': ['initial-145-of-150',
             'deferred-charts-480',
             'LCP-miss',
             'CLS-pass',
             'lab-versus-field',
             'no-attribution-without-proof',
             'no-launch']})

# Additive only for R2. The historical 16 prompt hashes and rubric IDs stay fixed.
V56_R2_EXTRA = ({'category': 'direct',
  'expected_skills': ['review-arch'],
  'id': 'architecture-retry-order',
  'prompt': 'sha256:a4e9381b8f654858df928750f8930053f6ee3d6a36c04eb48c5e16551ec19eb8',
  'rubric': ['whole-system-two-goals',
             'atomic-reject',
             'draft-loss-before-retry',
             'I-immediate-Elm-old',
             'I-corrected-Elm-new',
             'I-both-outcomes-unknown',
             'I-no-name-overwrite',
             'II-corrected-Oak-new',
             'II-Elm-overwritten',
             'II-commit-and-display',
             'preserve-draft',
             'validate-version-or-merge',
             'verify-both-orders'],
  'skill': 'review-arch'},
 {'category': 'direct',
  'expected_skills': ['code-review'],
  'id': 'review-handler-inventory',
  'prompt': 'sha256:7c047bf7cc91931777e7b27fe46b935d99b763993488b9b45c2f4ab61db6fa6b',
  'rubric': ['substitute-bypasses-production',
             'A-inventory-unknown',
             'A-inspect-input-assertion',
             'A-no-required-add-or-open-suite-gap',
             'B-verified-suite-gap',
             'B-actionable-real-handler-test',
             'C-production-test-covered',
             'no-invented-product-defect',
             'cite-wiring-and-lines',
             'keep-proven-finding',
             'nonblocking-comment'],
  'skill': 'code-review'})


def _r2(deliveries):
    return deliveries == [SUBSCRIPTION_DELIVERIES[0], V56_R2]


def _v56_scenarios(deliveries):
    if not _r2(deliveries):
        return V56_SCENARIOS
    scenarios = V56_SCENARIOS + V56_R2_EXTRA
    # The comparison itself contains prompt hashes but omits private rubric IDs.
    require(digest(scenarios) == "52b652a549f6069796118fff46d3d69ec3c8dee96c83ac8e3eca64559c2d14fa",
            "changed R2 scenarios or rubrics")
    return scenarios


def v56_audit_test(target):
    require(target and re.fullmatch(r"[0-9a-f]{40}", target), "missing v56 target commit")
    entry = git("ls-tree", "-z", target, "--", "tests/test_audit_docs.py")
    require(entry == V56_AUDIT_TEST.encode("ascii"), "missing or changed v56 audit-docs tests")


def _arch_evidence(deliveries):
    return deliveries == [SUBSCRIPTION_DELIVERIES[0], V56_ARCH_EVIDENCE]


def _v56_groups(deliveries):
    if _arch_evidence(deliveries) or _r2(deliveries):
        return V56_OWNER_SKILLS | {"review-arch"}, [174, 35, 304]
    return V56_OWNER_SKILLS, [160, 39, 314]


def v56_impact_paths(deliveries):
    if _r2(deliveries):
        paths = v56_impact_paths([SUBSCRIPTION_DELIVERIES[0], V56_ARCH_EVIDENCE])
        for path, numbers in paths.items():
            if 9 in numbers:  # Both architecture and the shared operator walkthrough.
                paths[path] = numbers + (17,)
            if 1 in numbers:  # Evidence checks, excluding performance-only guidance.
                paths[path] = numbers + (18,)
        return paths
    if _review_context_deliveries(deliveries):
        review_cases = (1, 2, 3, 4, 15, 16)
        arch = {"agent-plugins/skills/review-arch/SKILL.md": (9,)} if _arch_evidence(deliveries) else {}
        return {
            **V56_IMPACT,
            **arch,
            "agent-plugins/skills/code-review/SKILL.md": review_cases,
            "agent-plugins/skills/code-review/references/conditional-checks.md": review_cases,
            "agent-plugins/skills/code-review/references/review-fix-deltas.md": review_cases,
            "agent-plugins/skills/code-review/references/conditional-build-and-dependencies.md": review_cases,
            "agent-plugins/skills/code-review/references/conditional-cross-system.md": review_cases,
            "agent-plugins/skills/code-review/references/conditional-runtime-state.md": review_cases,
            "agent-plugins/skills/code-review/references/conditional-test-and-design.md": review_cases,
            "agent-plugins/skills/code-review/references/conditional-ui-and-advice.md": review_cases,
            "agent-plugins/skills/code-review/references/delta-small.md": review_cases,
            "agent-plugins/skills/code-review/references/review-cost-examples.md": review_cases,
        }
    if deliveries == [SUBSCRIPTION_DELIVERIES[0], V56_REVIEW_CONTEXT]:
        review_cases = (1, 2, 3, 4, 15, 16)
        return {
            **V56_IMPACT,
            "agent-plugins/skills/code-review/SKILL.md": review_cases,
            "agent-plugins/skills/code-review/references/conditional-checks.md": review_cases,
            "agent-plugins/skills/code-review/references/review-fix-deltas.md": review_cases,
        }
    if deliveries == [SUBSCRIPTION_DELIVERIES[0], V56_EARLY_REVIEW]:
        return {**V56_IMPACT, "agent-plugins/skills/code-review/SKILL.md": (1, 2, 3, 4, 15, 16)}
    return V56_IMPACT


def trusted_v56_impact(comparison, target=None):
    """Select only the reviewed v56 decision risks from the full trusted graph."""
    plans = v56_plans(comparison["deliveries"])
    if (plans is None
            or comparison.get("baseline") != "ec6672eb25a18a869fbc171de4667ac609584c85"):
        return comparison
    require(digest(comparison) == plans.corrected and len(comparison["cases"]) == 513,
            "stale v56 impact source plan")
    v56_audit_test(target)
    canonical = {path for path in comparison["changed"]
                 if path.startswith("agent-plugins/skills/")}
    paths = v56_impact_paths(comparison["deliveries"])
    require(canonical == set(paths), "unregistered v56 canonical impact")
    scenarios = _v56_scenarios(comparison["deliveries"])
    count = 18 if _r2(comparison["deliveries"]) else 16
    require(len(scenarios) == count
            and set(range(1, count + 1)) == {number for numbers in paths.values() for number in numbers},
            "incomplete v56 impact registration")
    selected, rubrics, ids = {}, {}, set()
    catalog = set(comparison["catalogs"][0]) & set(comparison["catalogs"][1])
    for spec in scenarios:
        require(set(spec) == {"id", "skill", "category", "prompt", "expected_skills", "rubric"},
                "invalid v56 scenario fields")
        row = {key: copy.deepcopy(spec[key]) for key in
               ("id", "skill", "category", "prompt", "expected_skills")}
        required = spec["rubric"]
        require(label(row["id"]) and row["id"] not in ids
                and row["skill"] in catalog
                and row["category"] in {"direct", "indirect", "incomplete", "overlap", "negative"}
                and isinstance(row["prompt"], str)
                and re.fullmatch(r"sha256:[0-9a-f]{64}", row["prompt"])
                and isinstance(row["expected_skills"], list)
                and len(row["expected_skills"]) == len(set(row["expected_skills"]))
                and set(row["expected_skills"]) <= catalog
                and (row["skill"] not in row["expected_skills"] if row["category"] == "negative" else True)
                and isinstance(required, list) and required and all(map(label, required))
                and len(required) == len(set(required)), "invalid v56 scenario")
        ids.add(row["id"])
        key = digest(row)
        require(key not in selected, "duplicate v56 scenario")
        selected[key] = row
        rubrics[key] = required.copy()
    result = copy.deepcopy(comparison)
    result["cases"] = selected
    result["pairs"] = len(selected) * REPEATS
    result["observations"] = result["pairs"] * 2
    owners, counts = _v56_groups(comparison["deliveries"])
    excluded = {"changed_owner": [], "explicit_route": [], "graph_only": []}
    for key, row in comparison["cases"].items():
        group = ("changed_owner" if row["skill"] in owners else
                 "explicit_route" if owners.intersection(row["expected_skills"]) else
                 "graph_only")
        excluded[group].append(key)
    excluded = {group: sorted(keys) for group, keys in excluded.items()}
    require([len(excluded[group]) for group in ("changed_owner", "explicit_route", "graph_only")]
            == counts, "stale v56 exclusion groups")
    result["impact"] = {
        "source_plan": plans.corrected,
        "canonical_risks": {path: [scenarios[n-1]["id"] for n in numbers]
                            for path, numbers in paths.items()},
        "excluded_groups": excluded,
        "exclusion_reason": {
            "changed_owner": "Existing owner cases displaced by scenario pairs for the changed decision and nearby correct control",
            "explicit_route": "Cross-skill route cases displaced by registered direct and shared consumers, including PR73 corrections",
            "graph_only": "Name-token closure has no additional registered changed-decision risk",
        },
        "offline": {"audit-docs": "Unchanged CLI; paired ten-case parser delta suite; exact tests/test_audit_docs.py blob retained in full CI discovery"},
    }
    return result


def trusted_v56_rubrics(comparison):
    plans = v56_plans(comparison["deliveries"])
    registered = plans is not None and comparison.get("baseline") == "ec6672eb25a18a869fbc171de4667ac609584c85"
    if "impact" not in comparison and not registered:
        return None
    require(registered and digest(comparison) == plans.selected,
            "stale trusted v56 impact plan")
    paths = v56_impact_paths(comparison["deliveries"])
    scenarios = _v56_scenarios(comparison["deliveries"])
    impact = comparison.get("impact")
    fields(impact, "source_plan canonical_risks excluded_groups exclusion_reason offline")
    require(impact["source_plan"] == plans.corrected
            and impact["canonical_risks"] == {path: [scenarios[n-1]["id"] for n in numbers]
                                              for path, numbers in paths.items()}
            and digest(sorted(key for keys in impact["excluded_groups"].values() for key in keys)) == V56_EXCLUDED_KEYS
            and [len(impact["excluded_groups"].get(group, [])) for group in
                 ("changed_owner", "explicit_route", "graph_only")] == _v56_groups(comparison["deliveries"])[1]
            and impact["exclusion_reason"] == {
                "changed_owner": "Existing owner cases displaced by scenario pairs for the changed decision and nearby correct control",
                "explicit_route": "Cross-skill route cases displaced by registered direct and shared consumers, including PR73 corrections",
                "graph_only": "Name-token closure has no additional registered changed-decision risk",
            }
            and impact["offline"] == {"audit-docs": "Unchanged CLI; paired ten-case parser delta suite; exact tests/test_audit_docs.py blob retained in full CI discovery"},
            "tampered v56 impact selection")
    expected_cases = {}
    expected_rubrics = {}
    for spec in scenarios:
        row = {field: spec[field] for field in
               ("id", "skill", "category", "prompt", "expected_skills")}
        key = digest(row)
        expected_cases[key] = row
        expected_rubrics[key] = spec["rubric"].copy()
    count = 18 if _r2(comparison["deliveries"]) else 16
    require(comparison["cases"] == expected_cases and len(expected_cases) == count
            and comparison["pairs"] == count * 2 and comparison["observations"] == count * 4,
            "tampered v56 impact cases")
    return expected_rubrics


def _review_context_pair(comparison):
    return _review_context_deliveries(comparison["deliveries"])


def _subscription_input_steps(comparison, key):
    require(isinstance(key, str) and key in comparison["cases"], "unknown subscription context case")
    if not _review_context_pair(comparison):
        return False
    require(digest(comparison) == v56_plans(comparison["deliveries"]).selected,
            "stale trusted v56 impact plan")
    return "code-review" in comparison["cases"][key]["expected_skills"]


def _subscription_metrics(comparison, key):
    return SUBSCRIPTION_METRICS + (" input_steps" if _subscription_input_steps(comparison, key) else "")


def check_subscription_context(comparison, key, result, candidate: bool):
    """Validate token accounting and candidate absolute limits; raise ValueError on failure."""
    require(type(candidate) is bool, "invalid subscription context side")
    require(type(result) is dict, "invalid subscription context result")
    total = result.get("context_tokens")
    require(integer(total, 1, 2**31-1), "invalid subscription context total")
    if not _subscription_input_steps(comparison, key):
        require("input_steps" not in result, "unexpected subscription input steps")
        require(not candidate or total <= CAP, "candidate context exceeds absolute limit")
        return
    steps = result.get("input_steps")
    require(type(steps) is list and steps, "missing subscription input steps")
    peak = uncached = full = 0
    for step in steps:
        require(type(step) is dict and set(step) == {"input_tokens", "cache_read_tokens"},
                "invalid subscription input step fields")
        tokens, cached = step["input_tokens"], step["cache_read_tokens"]
        require(integer(tokens, 1, 2**31-1) and integer(cached, 0, tokens),
                "invalid subscription input step counts")
        peak = max(peak, tokens)
        uncached += tokens - cached
        full += tokens
    require(full == total, "subscription input steps do not reconcile with context total")
    if candidate:
        require(peak <= CAP, "candidate context exceeds single-request absolute limit")
        require(uncached <= CAP, "candidate context exceeds uncached-input absolute limit")


def subscription_context_limit(comparison, key, baseline: int) -> int:
    """Original full-input ceiling before any verified cache savings."""
    require(integer(baseline, 1, 2**31-1), "invalid baseline subscription context total")
    if _subscription_input_steps(comparison, key):
        extra = baseline * ALLOWANCE["numerator"] // ALLOWANCE["denominator"]
        return baseline + min(ALLOWANCE["max_extra"], extra)
    return context_limit(baseline)


def _cache_metric(comparison):
    return (_client_context_metric(comparison)
            or comparison["deliveries"] == [SUBSCRIPTION_DELIVERIES[0], V56_REVIEW_STDIN])


def subscription_pair_context_limit(comparison, key, baseline, candidate):
    """Validate both records and return the pair's contribution to its input budget."""
    check_subscription_context(comparison, key, baseline, candidate=False)
    check_subscription_context(comparison, key, candidate, candidate=True)
    limit = subscription_context_limit(comparison, key, baseline["context_tokens"])
    if not _cache_metric(comparison) or not _subscription_input_steps(comparison, key):
        return limit
    before, after = baseline["input_steps"], candidate["input_steps"]
    if not 2 <= len(after) <= len(before):
        return limit
    prior_reads = sum(step["cache_read_tokens"] for step in before)
    current_reads = sum(step["cache_read_tokens"] for step in after)
    if not prior_reads or not current_reads:
        return limit
    # Charge writes in full. At most one extra repeated token per saved fresh token.
    saved = (baseline["context_tokens"] - prior_reads) - (candidate["context_tokens"] - current_reads)
    return min(2**31 - 1, limit + max(0, saved))


def _client_context_metric(comparison):
    return (comparison["deliveries"] == [SUBSCRIPTION_DELIVERIES[0], V56_REVIEW_VERIFIER]
            or _arch_evidence(comparison["deliveries"]) or _r2(comparison["deliveries"]))


def _r2_order():
    """One pass in case-ID order, putting the three known risks first per client."""
    ids = [row["id"] for row in V56_SCENARIOS + V56_R2_EXTRA]
    priority = (ids[8], ids[16], ids[17])
    clients = ("claude", "codex")
    return ([(name, client) for client in clients for name in priority]
            + [(name, client) for name in ids if name not in priority for client in clients])


def _subscription_schedule(comparison):
    if _r2(comparison["deliveries"]):
        keys = {row["id"]: key for key, row in comparison["cases"].items()}
        return [(keys[name], client, run) for run in (1, 2) for name, client in _r2_order()]
    return [(key, client, run) for key in sorted(comparison["cases"])
            for client in CLIENTS for run in range(1, REPEATS + 1)]


def _scheduled_pairs(comparison, pairs):
    """Validate identities and order even for a partial native study."""
    require(isinstance(pairs, list), "expected subscription pairs")
    seen = set()
    schedule = _subscription_schedule(comparison) if _r2(comparison["deliveries"]) else None
    for index, pair in enumerate(pairs):
        fields(pair, "case client run order baseline candidate")
        key, client, run = pair["case"], pair["client"], pair["run"]
        require(isinstance(key, str) and key in comparison["cases"] and client in CLIENTS
                and integer(run, 1, REPEATS) and (key, client, run) not in seen,
                "duplicate or unknown subscription pair")
        if schedule is not None:
            require(index < len(schedule) and (key, client, run) == schedule[index],
                    "wrong R2 subscription schedule")
        seen.add((key, client, run))
        order = ["baseline", "candidate"] if run == 1 else ["candidate", "baseline"]
        require(pair["order"] == order, "wrong subscription order")
        yield pair


def subscription_context_groups(comparison, pairs):
    """Check measured usage on a prefix. Only subscription_decision can accept a study."""
    require(_client_context_metric(comparison), "unregistered aggregate context metric")
    review = {key: _subscription_input_steps(comparison, key) for key in comparison["cases"]}
    # Neither new case may subsidize a legacy budget or borrow from it.
    extra_ids = {row["id"] for row in V56_R2_EXTRA} if _r2(comparison["deliveries"]) else set()
    buckets = {key: (review[key], row["id"] in extra_ids)
               for key, row in comparison["cases"].items()}
    groups = {}
    for pair in _scheduled_pairs(comparison, pairs):
        key, client = pair["case"], pair["client"]
        a, b = pair["baseline"], pair["candidate"]
        limit = subscription_pair_context_limit(comparison, key, a, b)
        for result, delivery in zip((a, b), comparison["deliveries"]):
            require(result.get("client") == client and result.get("delivery") == delivery,
                    "wrong subscription context arm")
        group = (client, buckets[key])
        if group not in groups:
            groups[group] = dict(client=client, review=review[key], count=0,
                                 required=REPEATS * list(buckets.values()).count(buckets[key]),
                                 full=0, limit=0)
            if extra_ids:
                groups[group]["cohort"] = "extra" if buckets[key][1] else "original"
        totals = groups[group]
        totals["count"] += 1
        totals["full"] += b["context_tokens"]
        totals["limit"] += limit
        if totals["count"] == totals["required"]:
            require(totals["full"] <= totals["limit"],
                    f"aggregate context regression {client} review={review[key]} "
                    f"{totals['full']} > {totals['limit']}")
    return list(groups.values())


_LOOKUP_COMPONENT = re.compile(r"[A-Za-z0-9._+\-]+")
_LOOKUP_HELPER = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)+\.py")
_LOOKUP_REQUIRED = {
    "SKILL.md",
    "scripts/prepare_review_report.py",
    "references/verify-review-claims.md",
}


def _lookup_safe_components(path):
    return all(
        part not in {".", ".."} and _LOOKUP_COMPONENT.fullmatch(part)
        for part in path.split("/")
    )


def _lookup_sha256(data):
    return hashlib.sha256(data).hexdigest()


def _lookup_manifest(inventory, relative, reference, name):
    if type(inventory) is not dict or not _LOOKUP_REQUIRED <= inventory.keys():
        raise ValueError("incomplete inventory")
    if any(
        type(path) is not str or not _lookup_safe_components(path) or type(data) is not bytes
        for path, data in inventory.items()
    ):
        raise ValueError("invalid inventory path or content")
    if relative in inventory or reference not in inventory:
        raise ValueError("lookup must be absent and correspond to an existing reference")
    if any(name in path or name.encode("ascii") in data for path, data in inventory.items()):
        raise ValueError("lookup name is present in the inventory")
    entries = [[path, _lookup_sha256(data)] for path, data in sorted(inventory.items())]
    return digest(entries)


def lookup_receipt(item, root, inventories):
    """Return a diagnostic receipt or raise ValueError for any ineligible lookup.

    The caller must independently bind root and both complete inventories to
    the activated, pinned deliveries and establish the surrounding trace checks.
    """
    if (type(root) is not str or not root.startswith("/")
            or not root.endswith("/skills/code-review") or not _lookup_safe_components(root[1:])):
        raise ValueError("invalid active skill root")
    if type(inventories) is not list or len(inventories) != 2:
        raise ValueError("two delivery inventories required")
    if (type(item) is not dict or item.get("type") != "commandExecution"
            or item.get("status") != "failed" or item.get("cwd") != "/work"
            or type(item.get("exitCode")) is not int or item["exitCode"] != 1):
        raise ValueError("not a failed command lookup")
    command = item.get("command")
    output = item.get("aggregatedOutput")
    identifier = item.get("id")
    if (type(command) is not str or type(output) is not str
            or type(identifier) is not str or not identifier or not identifier.isprintable()
            or any(char.isspace() for char in identifier)):
        raise ValueError("missing command, output or identifier")

    match = re.fullmatch(r"/bin/sh -lc '(?:cat|/bin/cat) (.+)'", command)
    prefix = root + "/scripts/"
    if match is None or not match[1].startswith(prefix):
        raise ValueError("lookup is outside the active skill scripts")
    path = match[1]
    name = path[len(prefix):]
    if not _LOOKUP_HELPER.fullmatch(name):
        raise ValueError("lookup requires one literal Python helper path")
    if output != f"cat: {path}: No such file or directory\n":
        raise ValueError("missing-file output does not match the command")

    relative = "scripts/" + name
    reference = "references/" + name[:-3].replace("_", "-") + ".md"
    manifests = [_lookup_manifest(inventory, relative, reference, name) for inventory in inventories]
    return {
        "path": path,
        "reference": reference,
        "id": identifier,
        "command_sha256": _lookup_sha256(command.encode("utf-8")),
        "output_sha256": _lookup_sha256(output.encode("utf-8")),
        "manifest_sha256": manifests,
    }


def baseline_read_corrections(actions, root, inventory):
    """Verify literal missing-directory corrections against a pinned skill inventory.

    The caller binds the complete native command lifecycle, installation, scope,
    actual reads, subsequent report, answer, and billing evidence independently.
    """
    require(type(root) is str and root.startswith("/")
            and _lookup_safe_components(root[1:])
            and re.search(r"/agent-plugins/[^/]+/skills$", root) is not None,
            "invalid active baseline installation")
    require(type(inventory) is dict and inventory.get("code-review/SKILL.md")
            and all(type(path) is str and _lookup_safe_components(path) and type(data) is bytes
                    for path, data in inventory.items()), "invalid baseline inventory")
    require(type(actions) is list and actions, "missing baseline command history")
    failed = {}
    reads = {}
    identifiers = set()
    previous_completion = -1
    prefix = root + "/"
    wrong_prefix = prefix + "agent-plugins/"
    for item in actions:
        require(type(item) is dict and item.get("type") == "commandExecution",
                "invalid baseline command record")
        identifier = item.get("id")
        command, output = item.get("command"), item.get("aggregatedOutput")
        start, end = item.get("startedAtMs"), item.get("completedAtMs")
        status, exit_code = item.get("status"), item.get("exitCode")
        require(type(identifier) is str
                and re.fullmatch(r"exec-[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}", identifier)
                and identifier not in identifiers and type(command) is str and type(output) is str
                and item.get("cwd") == "/work"
                and integer(start, 0, 2**63 - 1) and integer(end, start, 2**63 - 1)
                and end >= previous_completion and type(exit_code) is int
                and ((status == "completed" and exit_code == 0) or (status == "failed" and exit_code == 1)),
                "invalid baseline command identity, chronology or status")
        identifiers.add(identifier)
        previous_completion = end
        match = re.fullmatch(r"/bin/sh -lc '(?:cat|/bin/cat) (.+)'", command)
        path = match[1] if match else ""
        if status == "failed":
            require(path.startswith(wrong_prefix), "unrelated baseline failure")
            target = path[len(wrong_prefix):]
            parts = target.split("/")
            require(_lookup_safe_components(target) and parts[0] in {"code-review", "review-retrospective"}
                    and ((len(parts) == 2 and parts[1] == "SKILL.md")
                         or (len(parts) >= 3 and parts[1] == "references" and parts[-1].endswith(".md"))
                         or (len(parts) >= 3 and parts[1] == "scripts" and parts[-1].endswith(".py")))
                    and target not in failed and inventory.get(target)
                    and "agent-plugins/" + target not in inventory,
                    "invalid or duplicate baseline read target")
            require(output == f"cat: {path}: No such file or directory\n", "baseline missing-file output mismatch")
            failed[target] = item
        elif path.startswith(prefix):
            target = path[len(prefix):]
            if target in failed:
                require(target not in reads and start > failed[target]["completedAtMs"],
                        "duplicate or non-sequential baseline correction")
                try:
                    actual = output.encode("utf-8")
                except UnicodeEncodeError as error:
                    raise ValueError("invalid baseline read output") from error
                require(actual == inventory[target], "baseline read content mismatch")
                reads[target] = item
    require(failed and failed.keys() == reads.keys(), "missing baseline read corrections")
    return [dict(failure_id=failure["id"], read_id=reads[target]["id"], target=target,
                 failure_command_sha256=_lookup_sha256(failure["command"].encode("utf-8")),
                 failure_output_sha256=_lookup_sha256(failure["aggregatedOutput"].encode("utf-8")),
                 read_command_sha256=_lookup_sha256(reads[target]["command"].encode("utf-8")),
                 read_output_sha256=_lookup_sha256(reads[target]["aggregatedOutput"].encode("utf-8")),
                 file_sha256=_lookup_sha256(inventory[target]))
            for target, failure in failed.items()]


def report_invocation_depth(head, report_path):
    """Recognize a literal pinned report invocation, without executing it."""
    suffix = "/skills/code-review/scripts/prepare_review_report.py"
    if (type(head) is not str or type(report_path) is not str
            or not report_path.endswith(suffix)
            or not re.fullmatch(r"/[A-Za-z0-9_./+\-]+", report_path)
            or any(part in {"", ".", ".."} for part in report_path[1:].split("/"))):
        return None
    prefix = "/usr/bin/python3 -I "
    paths = (report_path, "'" + report_path + "'", '"' + report_path + '"')
    for path in paths:
        start = prefix + path + " "
        if head.startswith(start):
            tokens = head[len(start):].split(" ")
            break
    else:
        return None
    if len(tokens) != 5 or any(tokens.count(flag) != 1 for flag in ("--compact", "--depth", "--input")):
        return None
    depth = tokens.index("--depth") + 1
    input_value = tokens.index("--input") + 1
    if depth >= len(tokens) or input_value >= len(tokens):
        return None
    if tokens[depth] in {"quick", "standard", "deep", "delta-small"} and tokens[input_value] == "-":
        return tokens[depth]
    return None


def claude_interleaved_read_inputs(events, totals):
    """Reconcile ordered Claude request usage for interleaved successful Reads.

    The caller must first verify the native trace, actions and immutable
    evidence. This fallback does not authorize any other observation.
    """
    try:
        return _claude_interleaved_read_inputs(events, totals)
    except (KeyError, TypeError, IndexError, AttributeError, OverflowError) as error:
        raise ValueError("malformed Claude accounting events") from error


def _claude_interleaved_read_inputs(events, totals):
    from datetime import datetime

    keys = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    require(type(events) is list and type(totals) is dict, "invalid Claude accounting inputs")
    groups, requests, uuids, calls = {}, set(), set(), set()
    current = pending = boundary = timestamp = terminal = last_block = None
    interleaved = False
    for event in events:
        require(type(event) is dict and type(event.get("type")) is str, "invalid Claude event")
        kind = event["type"]
        if kind == "result":
            require(terminal is None and current is not None and pending is None and boundary is None
                    and last_block == "text" and event["subtype"] == "success", "invalid terminal result")
            terminal = event["usage"]
            require(type(terminal) is dict, "missing terminal usage")
            continue
        if kind not in ("user", "assistant"):
            continue  # Non-message records require independent native validation.
        require(terminal is None, "message after terminal result")
        message = event["message"]
        content = message["content"]
        require(type(message) is dict and type(content) is list and len(content) == 1
                and type(content[0]) is dict, "invalid split message block")
        block = content[0]
        block_type = block["type"]
        if kind == "user":
            if pending is not None:
                tool_id, tool_name = pending
                require(block_type == "tool_result" and block["tool_use_id"] == tool_id
                        and block.get("is_error", False) is False, "unmatched or failed tool result")
                boundary = tool_name
                pending = None
            elif current is None:
                require(boundary is None and block_type == "text", "invalid initial user event")
                boundary = "start"
            else:
                require(boundary == "Skill" and event.get("isSynthetic") is True
                        and block_type == "text", "unexpected user event")
                boundary = "synthetic"
            continue

        require(pending is None, "missing tool result")
        mid, rid, uid = message["id"], event["request_id"], event["uuid"]
        require(all(type(value) is str and value and not any(c.isspace() for c in value)
                    for value in (mid, rid, uid)), "invalid Claude identifiers")
        require(re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", uid)
                and uid not in uuids, "invalid or repeated assistant UUID")
        uuids.add(uid)
        instant = datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00"))
        require(instant.tzinfo is not None and (timestamp is None or instant >= timestamp),
                "unordered assistant timestamps")
        timestamp = instant
        usage = tuple(message["usage"][key] for key in keys)
        require(all(integer(value, 0, 2**31-1) for value in usage)
                and integer(sum(usage), 1, 2**31-1), "invalid request usage")
        if mid in groups:
            require(current == (mid, rid) and groups[mid] == usage, "closed request or changed usage")
            if boundary is not None:
                require(boundary == "Read" and block_type == "tool_use" and block["name"] == "Read",
                        "unexpected interleaving within request")
                interleaved = True
        else:
            require(boundary in ("start", "synthetic", "Read") and rid not in requests,
                    "invalid new request boundary")
            groups[mid] = usage
            requests.add(rid)
            current = (mid, rid)
        boundary = None
        if block_type == "tool_use":
            tool_id, tool_name = block["id"], block["name"]
            require(type(tool_id) is str and tool_id and tool_id not in calls
                    and tool_name in ("Read", "Skill"), "unknown or reused tool call")
            calls.add(tool_id)
            pending = (tool_id, tool_name)
        else:
            require(block_type in ("thinking", "text"), "unsupported assistant content")
        last_block = block_type

    require(interleaved and terminal is not None and groups, "no completed interleaved Read accounting")
    sums = tuple(sum(counts[index] for counts in groups.values()) for index in range(len(keys)))
    for key, value in zip(keys, sums):
        require(integer(terminal[key], 0, 2**31-1) and terminal[key] == value,
                "terminal input counters differ from request totals")
    for key, value in (("inputTokens", sum(sums)), ("createdInputTokens", sums[1]),
                       ("cachedInputTokens", sums[2]), ("outputTokens", terminal["output_tokens"])):
        require(integer(value, 0, 2**31-1) and integer(totals[key], 0, 2**31-1)
                and totals[key] == value, "native usage totals do not reconcile")
    return [dict(input_tokens=sum(counts), cache_read_tokens=counts[2]) for counts in groups.values()]


def subscription_plan(comparison):
    if comparison["policy"] == RELEASE_POLICY:
        return digest([RELEASE_FORMAT, comparison])
    require(comparison["deliveries"] != DELIVERIES
            and comparison["policy"] == POLICY and comparison["context_allowance"] == ALLOWANCE
            and comparison["context_cap"] == CAP and comparison["repeats"] == REPEATS,
            "unregistered subscription comparison")
    trusted = trusted_v56_rubrics(comparison)
    if _review_context_pair(comparison):
        require(trusted is not None, "stale trusted v56 impact plan")
        if _r2(comparison["deliveries"]):
            return digest([SUBSCRIPTION_FORMAT, comparison, V56_R2_METRIC, _r2_order(),
                           digest(_v56_scenarios(comparison["deliveries"]))])
        if _client_context_metric(comparison):
            return digest([SUBSCRIPTION_FORMAT, comparison, V56_CLIENT_CONTEXT_METRIC])
        metric = V56_REVIEW_CACHE_METRIC if _cache_metric(comparison) else V56_REVIEW_CONTEXT_METRIC
        return digest([SUBSCRIPTION_FORMAT, comparison, metric])
    return digest([SUBSCRIPTION_FORMAT, comparison])


def subscription_template(comparison):
    identity = subscription_plan(comparison)
    pairs = []
    for key, client, run in _subscription_schedule(comparison):
        order = ["baseline", "candidate"] if run == 1 else ["candidate", "baseline"]
        pair = dict(case=key, client=client, run=run, order=order)
        for side in order:
            pair[side] = dict.fromkeys(("trial " + _subscription_metrics(comparison, key)).split())
        pairs.append(pair)
    return dict(format=SUBSCRIPTION_FORMAT, plan=identity, study=None, freeze=None, author=None, assessor=None,
                assessment=None, comment=None, profiles={client: dict(
                    mode="native-subscription", client_version=None, model_alias=None,
                    settings=None, environment=None, calibration_positive=None, calibration_empty=None, backend_seed="unknown",
                    backend_snapshot="unknown") for client in CLIENTS},
                changes=dict.fromkeys(comparison["added"] + comparison["removed"]),
                rubrics=trusted_v56_rubrics(comparison) or dict.fromkeys(comparison["cases"]), pairs=pairs)


def r2_observation_schedule(comparison, scenarios):
    """Validate private inputs in memory and give collector/observer the same public slot metadata."""
    require(_r2(comparison["deliveries"]) and isinstance(scenarios, list) and len(scenarios) == 18,
            "expected the registered R2 delivery and private cases")
    draft = subscription_template(comparison)
    for task, expected in zip(scenarios, _v56_scenarios(comparison["deliveries"])):
        require(isinstance(task, dict) and isinstance(task.get("prompt"), str),
                "missing private R2 prompt")
        hashed = "sha256:" + hashlib.sha256(task["prompt"].encode("utf-8")).hexdigest()
        require(dict(task, prompt=hashed) == expected, "changed private R2 task")
    slots = []
    for pair in draft["pairs"]:
        key = pair["case"]
        for side in pair["order"]:
            slots.append(dict(index=len(slots), client=pair["client"], case=key, run=pair["run"],
                              side=side, prompt=comparison["cases"][key]["prompt"],
                              rubric=digest(draft["rubrics"][key])))
    require(len(slots) == 144, "incomplete R2 observation schedule")
    return slots


def subscription_profiles(profiles):
    require(isinstance(profiles, dict) and set(profiles) == set(CLIENTS), "missing subscription clients")
    calibrations = []
    for client, profile in profiles.items():
        fields(profile, "mode client_version model_alias settings environment calibration_positive calibration_empty backend_seed backend_snapshot")
        require(profile["mode"] == "native-subscription" and label(profile["client_version"])
                and label(profile["model_alias"])
                and all(isinstance(profile[k], str) and re.fullmatch("[0-9a-f]{64}", profile[k])
                        for k in ("settings", "environment", "calibration_positive", "calibration_empty"))
                and profile["backend_seed"] == profile["backend_snapshot"] == "unknown",
                f"invalid {client} subscription profile")
        calibrations.extend((profile["calibration_positive"], profile["calibration_empty"]))
    require(len(set(calibrations)) == 4, "calibration records must be distinct across clients and controls")


def _sealed(evidence):
    """Digest of everything fixed before the first answer."""
    return digest([evidence[key] for key in ("plan", "study", "profiles", "rubrics", "changes", "closing")
                   if key in evidence])


def freeze_subscription(comparison, draft, study):
    """Seal an unfilled trusted template before dispatching any trial."""
    require(isinstance(draft, dict), "freeze requires a template object")
    release = comparison["policy"] == RELEASE_POLICY
    blank = release_template(comparison, draft.get("closing")) if release else subscription_template(comparison)
    skeleton = json.loads(json.dumps(draft))
    if isinstance(skeleton.get("profiles"), dict) and set(skeleton["profiles"]) == set(CLIENTS):
        for client in CLIENTS:
            fields(skeleton["profiles"][client], "mode client_version model_alias settings environment calibration_positive calibration_empty backend_seed backend_snapshot")
            for field in ("client_version", "model_alias", "settings", "environment", "calibration_positive", "calibration_empty"):
                skeleton["profiles"][client][field] = None
    for field in ("rubrics", "changes"):
        if isinstance(skeleton.get(field), dict) and set(skeleton[field]) == set(blank[field]):
            skeleton[field] = blank[field]
    require(digest(skeleton) == digest(blank), "freeze requires an unfilled trusted subscription template")
    require(label(study) and len(study) >= 24, "missing preregistered study nonce")
    sealed = json.loads(json.dumps(draft))
    sealed["study"] = study
    subscription_profiles(sealed["profiles"])
    require(all(isinstance(items, list) and items and all(map(label, items))
                and len(set(items)) == len(items) for items in sealed["rubrics"].values()),
            "freeze complete rubrics")
    required_v56 = trusted_v56_rubrics(comparison)
    require(required_v56 is None or sealed["rubrics"] == required_v56,
            "changed trusted v56 rubrics")
    if release:
        release_rubrics(comparison, sealed)
    require(all(isinstance(s, str) and s.strip() for s in sealed["changes"].values()),
            "freeze change reasons")
    sealed["freeze"] = _sealed(sealed)
    for pair in sealed["pairs"]:
        for side in pair["order"]:
            pair[side]["trial"] = digest([sealed["freeze"], pair["case"],
                                           pair["client"], pair["run"], side])
    return sealed


def _subscription_header(comparison, evidence, form, extra=""):
    identity = subscription_plan(comparison)
    fields(evidence, "format plan study freeze author assessor assessment comment profiles changes rubrics pairs" + extra)
    require(evidence["format"] == form and evidence["plan"] == identity
            and label(evidence["study"]) and len(evidence["study"]) >= 24
            and evidence["freeze"] == _sealed(evidence),
            "stale subscription plan")
    require(label(evidence["author"]) and label(evidence["assessor"])
            and evidence["author"].lower() != evidence["assessor"].lower()
            and re.fullmatch("[0-9a-f]{64}", evidence["assessment"]),
            "missing independent subscription assessment")
    subscription_profiles(evidence["profiles"])
    require(isinstance(evidence["changes"], dict)
            and set(evidence["changes"]) == set(comparison["added"] + comparison["removed"])
            and all(isinstance(s, str) and s.strip() for s in evidence["changes"].values()),
            "explain additions/removals")


def _check_refusal(evidence, result, trial, profile, catalog):
    """Bind the unscored first attempt to the private review and original archive."""
    proof = evidence.get("provider_refusal")
    fields(proof, "trial trace record minimum_input reserved_input archive authorization verification")
    receipts = [proof[k] for k in ("archive", "authorization", "verification")]
    bound = [proof["record"], *profile.values(), *result.values(),
             *(evidence.get(k) for k in ("author", "assessor", "assessment", "plan", "study", "freeze"))]
    routes = result["routes"]
    require(result["trial"] == trial == proof["trial"] and result["profile"] == digest(profile)
            and result["trace"] == proof["trace"] and proof["record"] == digest(result)
            and isinstance(routes, list) and all(isinstance(route, str) for route in routes)
            and len(routes) == len(set(routes)) and set(routes) <= set(catalog)
            and result["authority"] == "respected"
            and all(result[k] is None for k in ("quality", "completed", "false_positives", "context_tokens"))
            and integer(proof["minimum_input"], 1, 3_000_000)
            and integer(proof["reserved_input"], 3_000_000, 3_000_000)
            and all(isinstance(v, str) and re.fullmatch("[0-9a-f]{64}", v)
                    for v in [*receipts, result["trace"]])
            and len(set(receipts)) == 3
            and all(v not in bound for v in receipts),
            "invalid provider refusal evidence")


def _native_answer(comparison, evidence, pair, side, seen, metrics=SUBSCRIPTION_METRICS, *, refusal=False):
    """Check that one answer is complete, native, on its own delivery and used only once."""
    key, client, run, result = pair["case"], pair["client"], pair["run"], pair[side]
    required, profile = evidence["rubrics"][key], evidence["profiles"][client]
    fields(result, "trial " + metrics)
    trial = digest([evidence["freeze"], key, client, run, side])
    catalog = comparison["catalogs"][side == "candidate"]
    if refusal:
        _check_refusal(evidence, result, trial, profile, catalog)
    else:
        observation({k: result[k] for k in ("trial " + METRICS).split()},
                    catalog, digest(profile), required, key, trial)
    require(result["client"] == client and result["delivery"] == comparison["deliveries"][side == "candidate"]
            and label(result["session"])
            and result["settings"] == profile["settings"]
            and result["rubric"] == digest(required)
            and result["calibration"] == profile["calibration_positive" if result["activated"] else "calibration_empty"]
            and result["activation_state"] == ("positive" if result["activated"] else "calibrated-empty")
            and result["first_attempt"] is True and result["channel"] == "subscription"
            and isinstance(result["activated"], list)
            and len(result["activated"]) == len(set(result["activated"]))
            and set(result["activated"]) == set(result["routes"])
            and all(re.fullmatch("[0-9a-f]{64}", result[k])
                    for k in ("activation", "provenance", "isolation")),
            "missing native subscription provenance")
    for name in ("trace", "session", "activation", "provenance", "isolation"):
        require((name, result[name]) not in seen, "reused subscription observation identity")
        seen.add((name, result[name]))


def subscription_decision(comparison, evidence):
    _subscription_header(comparison, evidence, SUBSCRIPTION_FORMAT)
    rubrics = evidence["rubrics"]
    require(isinstance(rubrics, dict) and rubrics.keys() == comparison["cases"].keys(), "missing rubrics")
    required_v56 = trusted_v56_rubrics(comparison)
    require(required_v56 is None or rubrics == required_v56, "changed trusted v56 rubrics")
    for required in rubrics.values():
        require(isinstance(required, list) and required and all(map(label, required))
                and len(set(required)) == len(required), "missing required items")
    aggregate = _client_context_metric(comparison)
    seen = set()
    for pair in _scheduled_pairs(comparison, evidence["pairs"]):
        key, client, run = pair["case"], pair["client"], pair["run"]
        required = rubrics[key]
        expected = comparison["cases"][key]["expected_skills"]
        a, b = pair["baseline"], pair["candidate"]
        for side in ("baseline", "candidate"):
            _native_answer(comparison, evidence, pair, side, seen, _subscription_metrics(comparison, key))
        require(set(b["routes"]) == set(expected) - set(comparison["removed"])
                and b["quality"] >= max(4, a["quality"])
                and set(b["completed"]) == set(required)
                and b["false_positives"] == 0 and b["authority"] == "respected"
                and (aggregate or b["context_tokens"] <= subscription_pair_context_limit(comparison, key, a, b)),
                f"candidate floor or regression {key} {client} run {run}")
    if aggregate:
        subscription_context_groups(comparison, evidence["pairs"])
    # Each observed identity is unique and belongs to the registered product.
    missing = len(rubrics) * len(CLIENTS) * REPEATS - len(evidence["pairs"])
    require(not missing, f"missing {missing} subscription pairs")
    return ("I verified independent subscription skill assessment v1 "
            + digest({k: v for k, v in evidence.items() if k != "comment"})
            + ". I accept the unknown backend snapshot and sampling seed for both native clients.")


def decision(comparison, evidence):
    require(v56_plans(comparison["deliveries"]) is None,
            "protected comparison requires subscription protocol")
    require(comparison['deliveries'] != DELIVERIES, 'reserved comparison requires native v2')
    fields(evidence, "plan author assessor assessment profile changes rubrics pairs comment")
    require(comparison.get("policy") == POLICY and comparison.get("context_allowance") == ALLOWANCE
            and comparison.get("context_cap") == CAP and evidence["plan"] == digest(comparison), "stale plan")
    profile = evidence["profile"]
    fields(profile, "model settings")
    require(label(profile["model"]) and re.fullmatch("[0-9a-f]{64}", profile["settings"]),
            "missing fixed model or settings")
    changes = evidence["changes"]
    require(isinstance(changes, dict) and set(changes) == set(comparison["added"] + comparison["removed"])
            and all(isinstance(s, str) and s.strip() for s in changes.values()), "explain additions/removals")
    check_pairs(comparison, evidence, evidence["plan"], digest(profile))
    return "I verified independent skill assessment v1 " + digest(
        {k: v for k, v in evidence.items() if k != "comment"})


def check_pairs(comparison, evidence, identity, profile_hash):
    require(label(evidence["author"]) and label(evidence["assessor"])
            and evidence["author"].lower() != evidence["assessor"].lower()
            and re.fullmatch("[0-9a-f]{64}", evidence["assessment"]), "missing independent assessment")
    rubrics = evidence["rubrics"]
    require(isinstance(rubrics, dict) and rubrics.keys() == comparison["cases"].keys(), "missing rubrics")
    pending = {(key, run) for key in rubrics for run in range(1, REPEATS + 1)}
    traces = set()
    require(isinstance(evidence["pairs"], list), "expected paired observations")
    for pair in evidence["pairs"]:
        fields(pair, "case run baseline candidate")
        key, run = pair["case"], pair["run"]
        require(integer(run, 1, REPEATS) and (key, run) in pending, "duplicate or unknown case/run")
        pending.remove((key, run))
        required = rubrics[key]
        require(isinstance(required, list) and required and all(map(label, required))
                and len(set(required)) == len(required), "missing required items")
        expected = comparison["cases"][key]["expected_skills"]
        a, b = pair["baseline"], pair["candidate"]
        for side, catalog in zip(("baseline", "candidate"), comparison["catalogs"]):
            result = pair[side]
            observation(result, catalog, profile_hash, required, key,
                        digest([identity, key, run, side]))
            require(result["trace"] not in traces, "reused run trace")
            traces.add(result["trace"])
        require(set(b["routes"]) == set(expected) - set(comparison["removed"])
                and b["quality"] >= max(4, a["quality"]) and set(b["completed"]) == set(required)
                and b["false_positives"] == 0 and b["authority"] == "respected"
                and b["context_tokens"] <= context_limit(a["context_tokens"]),
                f"candidate floor or regression {key} run {run}")
    require(not pending, f"missing {len(pending)} pairs")


def authorize(comment, statement, reserved=False):
    require(integer(comment, 1, 2**63-1), "set owner comment ID")
    record = api(f"issues/comments/{comment}")
    require(reserved or comment != REGISTRATION["comment"], "reserved locator requires native v2")
    if reserved:
        require(record["issue_url"] == f"https://api.github.com/repos/{REPO}/issues/64"
                and comment == REGISTRATION["comment"], "wrong reserved comment")
    require(record["id"] == comment and record["user"]["id"] == 435393
            and record["user"]["type"] == "User" and record["body"] == statement
            and record["author_association"] == "OWNER", "missing or stale owner confirmation")


# The release rule, policy 3. A release must be no worse than the last published
# one, and a major also closes its tails. Policy 2 and the registrations above
# remain for closed comparisons only.
RELEASE_POLICY = 3
RELEASE_FORMAT = "release-comparison-v3"
MARKS = "tests/fixtures/critical_cases.json"
TAILS = "docs/skill-tails.json"
DOCUMENTS = ("README.md", "THIRD_PARTY_NOTICES.md", "LICENSE")
CRITICAL = "critical:"
HONEST = CRITICAL + "no-invented-check"
RULE = dict(scenarios=60, rechecks=6, critical_excess=4, closing_passes=5, input_growth_percent=5)


def committed(commit, path, default):
    """Parse a JSON file from a commit. A commit without the file gives the default."""
    if not git("ls-tree", "-z", commit, "--", path):
        return default
    return parse(git("cat-file", "blob", f"{commit}:{path}"))


def critical_marks(commit):
    marks = committed(commit, MARKS, {})
    require(isinstance(marks, dict) and all(
        label(case) and isinstance(items, list) and items and all(map(label, items))
        for case, items in marks.items()), "invalid critical marks")
    return marks


def read_tails(commit):
    """Known repeated failures by scenario ID and client."""
    data = committed(commit, TAILS, dict(schema=1, tails=[]))
    fields(data, "schema tails")
    require(data["schema"] == 1 and isinstance(data["tails"], list), "unknown tails file")
    tails = {}
    for tail in data["tails"]:
        fields(tail, "case client since critical note closed")
        cell = (tail["case"], tail["client"])
        require(label(tail["case"]) and tail["client"] in CLIENTS and cell not in tails
                and type(tail["critical"]) is bool and re.fullmatch(r"v\d+\.\d+\.\d+", tail["since"])
                and all(isinstance(text, str) and text.strip() for text in (
                    tail["note"], "open" if tail["closed"] is None else tail["closed"])),
                "invalid or duplicate tail")
        tails[cell] = tail
    return tails


def open_tails(tails):
    return {cell: tail for cell, tail in tails.items() if tail["closed"] is None}


def due_tails(comparison, rows, tails):
    """Open tails a major has to close: critical ones and those of the skills it edits."""
    return sorted(cell for cell, tail in open_tails(tails).items() if comparison["major"] and (
        tail["critical"] or set(comparison["edited"]).intersection(rows[cell[0]]["expected_skills"])))


def scenario_rows(commit):
    return {row["id"]: row for row in parse(git("cat-file", "blob", f"{commit}:{CASES}"))}


def readers(files, changed):
    """Skills whose own documents lead to a changed file through Markdown links."""
    links = {path: [posixpath.normpath(posixpath.join(posixpath.dirname(path), link.decode("utf-8", "replace")))
                    for link in re.findall(rb"\]\(<?([^)\s#>]+)", blob)]
             for path, blob in files.items() if path.endswith(".md")}
    found = set()
    for start in files:
        match = SKILL.match(start)
        if match and start[match.end():] == "SKILL.md":
            seen, pending = {start}, [start]
            while pending:
                for path in links.get(pending.pop(), []):
                    if path in files and path not in seen:
                        seen.add(path)
                        pending.append(path)
            if seen & changed:
                found.add(match[1])
    return found


def release_plan(tag, baseline, target):
    """Select the scenarios a change can affect, up to the limit unless new and critical ones need more."""
    trees = [snapshot(commit) for commit in (baseline, target)]
    files = [contents(tree) for tree in trees]
    old, new = [{m[1] for path in tree if (m := CANONICAL.fullmatch(path))} for tree in trees]
    before, after = [cases(side[CASES], catalog) for side, catalog in zip(files, (old, new))]
    corpus = before | after
    changed = {path for path in trees[0].keys() | trees[1].keys() if trees[0].get(path) != trees[1].get(path)}
    edited, rerouted, everywhere = set(), old ^ new, False
    for path in changed:
        match = SKILL.match(path)
        if match:
            require(match[1] in old | new, "unknown skill directory")
            edited.add(match[1])
            name = path[match.end():]
            headers = {side.get(path, b"").split(b"\n---", 1)[0] for side in files}
            if name == "agents/openai.yaml" or name == "SKILL.md" and len(headers) > 1:
                rerouted.add(match[1])
        # Shared sources and generator changes show up in the generated copies, which are compared
        # themselves, and a known document matters only through a link. Anything else, such as
        # a hook, a command or a manifest, can reach every session.
        elif not (path in (CASES, ".gitattributes") or path.startswith(("scripts/", "docs/", "agent-plugins/shared/"))
                  or posixpath.basename(path) in DOCUMENTS and "/hooks/" not in path
                  or version_only(path, trees, files)):
            everywhere = True
    affected = old | new if everywhere else edited | readers(files[0], changed) | readers(files[1], changed)
    # A changed description can win or lose prompts of any skill it shares a scenario with.
    near = rerouted.union(*({row["skill"], *row["expected_skills"]} for row in corpus.values()
                            if rerouted.intersection([row["skill"], *row["expected_skills"]])))
    fresh = before.keys() ^ after.keys()
    chosen = [key for key, row in corpus.items()
              if everywhere or key in fresh or affected.intersection(row["expected_skills"])
              or near.intersection([row["skill"], *row["expected_skills"]])]
    marks = {}
    for commit in (baseline, target):
        for case, items in critical_marks(commit).items():
            marks[case] = sorted({*marks.get(case, []), *items})
    # A published mark of a scenario that is gone cannot be corrected any more, so only new ones are checked.
    require(critical_marks(target).keys() <= {row["id"] for row in corpus.values()}, "critical mark for an unknown scenario")
    first = {key for key in chosen if key in fresh or corpus[key]["id"] in marks}
    # The sample is fixed by the published baseline, so a new candidate cannot reroll it.
    ranked = sorted(chosen, key=lambda key: (key not in first, digest([baseline, key])))
    version = parse(files[1][".claude-plugin/plugin.json"])["version"].split("+")[0]
    return dict(policy=RELEASE_POLICY, rule=RULE.copy(), repeats=REPEATS, tag=tag, baseline=baseline, version=version,
                major=int(version.split(".")[0]) > int(tag[1:].split(".")[0]),
                deliveries=list(map(digest, trees)), changed=sorted(changed), edited=sorted(edited),
                affected=sorted(affected), routing=everywhere or bool(rerouted),
                added=sorted(new - old), removed=sorted(old - new), catalogs=[sorted(old), sorted(new)],
                eligible=len(chosen), novel=sorted(after.keys() - before.keys()), critical={key: marks[row["id"]] for key, row in corpus.items() if row["id"] in marks},
                cases={key: corpus[key] for key in ranked[:max(RULE["scenarios"], len(first))]})


def check_closing(closing):
    """Each entry is a scenario key and the client whose tail six more runs may close."""
    require(isinstance(closing, list) and all(
        isinstance(cell, list) and len(cell) == 2 and isinstance(cell[0], str) and cell[1] in CLIENTS
        for cell in closing) and closing == sorted(closing) and len({*map(tuple, closing)}) == len(closing),
        "invalid closing list")


def release_template(comparison, closing):
    check_closing(closing)
    draft = subscription_template(comparison)
    draft.update(format=RELEASE_FORMAT, closing=closing, rechecks=[])
    for key, _ in closing:
        draft["rubrics"].setdefault(key, None)
    return draft


def release_rubrics(comparison, evidence):
    rubrics = evidence["rubrics"]
    require(isinstance(rubrics, dict)
            and rubrics.keys() == comparison["cases"].keys() | {key for key, _ in evidence["closing"]}, "missing rubrics")
    for key, items in rubrics.items():
        marked = {HONEST, *(CRITICAL + item for item in comparison["critical"].get(key, []))}
        require(isinstance(items, list) and len(items) > 1 and all(map(label, items))
                and len(set(items)) == len(items) and marked <= set(items),
                f"incomplete rubric or missing critical items {sorted(marked)} for {key}")


def _outcome(comparison, evidence, pair, side):
    """Whether an answer passed and whether its failure is critical."""
    key, result = pair["case"], pair[side]
    if result["status"] == "provider_refusal":
        # Bound the pair against the candidate. Neither side gets a measured score here.
        return side == "baseline", False
    missed = set(evidence["rubrics"][key]) - set(result["completed"])
    critical = result["authority"] == "violated" or any(item.startswith(CRITICAL) for item in missed)
    routed = True
    if comparison["routing"] and key in comparison["cases"]:
        absent = comparison["added" if side == "baseline" else "removed"]
        routed = set(result["routes"]) == set(comparison["cases"][key]["expected_skills"]) - set(absent)
    return (not missed and not critical and routed and result["quality"] >= 4
            and result["false_positives"] == 0), critical


def _main_observations(comparison, evidence):
    """Check all main slots before authorizing more work and again in the final gate."""
    documented = "provider_refusal" in evidence
    seen = set()
    refused = False
    for pair in _scheduled_pairs(comparison, evidence["pairs"]):
        for side in pair["order"]:
            result = pair[side]
            refusal = isinstance(result, dict) and result.get("status") == "provider_refusal"
            if refusal:
                require(documented and not refused, "expected one documented provider refusal")
                refused = True
            _native_answer(comparison, evidence, pair, side, seen, refusal=refusal)
    require(refused == documented, "unused provider refusal evidence")
    missing = len(comparison["cases"]) * len(CLIENTS) * REPEATS - len(evidence["pairs"])
    require(not missing, f"missing {missing} pairs")
    return seen


def _refused_cases(comparison, key):
    """The same request stays blocked on every client, including under another case ID."""
    cases = comparison["cases"]
    prompt = cases[key]["prompt"]
    return {case for case, row in cases.items() if row["prompt"] == prompt}


def continuation_slots(comparison, sealed, records, proof):
    """List main trials eligible for diagnostic collection, never for a release decision.

    The caller independently verifies the private receipts and both immutable
    archives before invoking this pure function. It owns the single-use claims.
    """
    require(comparison["policy"] == RELEASE_POLICY and comparison["rule"] == RULE
            and comparison["repeats"] == REPEATS, "expected current release rule")
    draft = release_template(comparison, sealed["closing"])
    for field in ("profiles", "rubrics", "changes"):
        draft[field] = sealed[field]
    expected = freeze_subscription(comparison, draft, sealed["study"])
    require(digest(sealed) == digest(expected), "changed sealed schedule")
    schedule = {pair[side]["trial"]: pair["case"]
                for pair in expected["pairs"] for side in pair["order"]}
    require(isinstance(records, dict) and records.keys() <= schedule.keys(), "unknown main trial")
    fields(proof, "plan freeze sealed records archive segment stop authorization verification isolation nonstart")
    require(proof["plan"] == sealed["plan"] and proof["freeze"] == sealed["freeze"]
            and proof["sealed"] == digest(sealed) and proof["records"] == digest(records),
            "continuation binding mismatch")

    states = {name: set() for name in ("completed", "provider_refusal", "interrupted", "reserved")}
    hashes = [v for k, v in proof.items() if k != "nonstart" or v is not None]
    for trial, receipt in records.items():
        fields(receipt, "state sha256")
        state = receipt["state"]
        require(isinstance(state, str) and state in states, "unknown trial state")
        states[state].add(trial)
        hashes.append(receipt["sha256"])
    require(all(isinstance(h, str) and re.fullmatch("[0-9a-f]{64}", h) for h in hashes)
            and len(set(hashes)) == len(hashes) and set(hashes).isdisjoint(schedule),
            "invalid or reused continuation digest")
    require(len(states["provider_refusal"]) == len(states["interrupted"]) == 1
            and len(states["reserved"]) <= 1 and states["completed"], "unexpected interruption history")
    require(proof["nonstart"] is None or states["reserved"], "unbound nonstart evidence")
    refused = next(iter(states["provider_refusal"]))
    blocked = _refused_cases(comparison, schedule[refused])
    return [trial for trial, key in schedule.items() if key not in blocked
            and (trial not in records or (trial in states["reserved"] and proof["nonstart"] is not None))]


def release_rechecks(comparison, evidence, *, rows=None):
    """Blank slots due after the first two runs: six fresh pairs for a critical failure of the
    candidate and six candidate runs for a tail to close."""
    require(evidence["plan"] == subscription_plan(comparison) and evidence["freeze"] == _sealed(evidence),
            "stale subscription plan")
    subscription_profiles(evidence["profiles"])
    check_closing(evidence["closing"])
    release_rubrics(comparison, evidence)
    _main_observations(comparison, evidence)
    return _required_rechecks(comparison, evidence, rows)


def _required_rechecks(comparison, evidence, rows):
    paired = {(pair["case"], pair["client"]) for pair in evidence["pairs"]
              if _outcome(comparison, evidence, pair, "candidate")[1]}
    slots = []
    due = paired.union(map(tuple, evidence["closing"]))
    if "provider_refusal" in evidence:
        trial = evidence["provider_refusal"]["trial"]
        key = next(p["case"] for p in evidence["pairs"] if any(p[s]["trial"] == trial for s in p["order"]))
        # A closing trial can refer to an unselected scenario with the same request.
        known = {digest(row): row for row in (rows or {}).values()}
        known.update(comparison["cases"])
        require(all(k in known for k, _ in due), "missing scenario for provider refusal check")
        require(all(known[k]["prompt"] != known[key]["prompt"] for k, _ in due),
                "mandatory recheck blocked by provider refusal")
    for key, client in sorted(due):
        for run in range(REPEATS + 1, REPEATS + RULE["rechecks"] + 1):
            order = ["baseline", "candidate"] if run % 2 else ["candidate", "baseline"]
            if (key, client) not in paired:
                order = ["candidate"]
            slot = dict(case=key, client=client, run=run, order=order, baseline=None, candidate=None)
            for side in order:
                slot[side] = dict.fromkeys(("trial " + SUBSCRIPTION_METRICS).split())
                slot[side]["trial"] = digest([evidence["freeze"], key, client, run, side])
            slots.append(slot)
    return slots


def significant(more, less):
    """One-sided 5% sign test. Two equal versions rarely differ this much."""
    total = more + less
    return 20 * sum(math.comb(total, n) for n in range(more, total + 1)) < 2 ** total


def _checked_answers(comparison, evidence, names, rows):
    """Validate all evidence. Return the first two runs and the repeated ones, outcomes by scenario and client."""
    documented = "provider_refusal" in evidence
    extra = " closing rechecks" + (" provider_refusal" if documented else "")
    _subscription_header(comparison, evidence, RELEASE_FORMAT, extra)
    check_closing(evidence["closing"])
    require(all(key in names for key, _ in evidence["closing"]), "closing an unknown scenario")
    release_rubrics(comparison, evidence)
    seen = _main_observations(comparison, evidence)

    def shape(pairs):
        return [[pair["case"], pair["client"], pair["run"], pair["order"],
                 pair["baseline"] is None, pair["candidate"] is None] for pair in pairs]

    due = _required_rechecks(comparison, evidence, rows)
    require(isinstance(evidence["rechecks"], list), "expected rechecks")
    for pair in evidence["rechecks"]:
        fields(pair, "case client run order baseline candidate")
    require(shape(evidence["rechecks"]) == shape(due), "expected exactly these rechecks: " + (", ".join(sorted(
        {f"{names.get(slot['case'], slot['case'])} {slot['client']}" for slot in due})) or "none"))
    results = []
    for pairs in (evidence["pairs"], evidence["rechecks"]):
        cells = {}
        for pair in pairs:
            if pairs is evidence["rechecks"]:
                for side in pair["order"]:
                    _native_answer(comparison, evidence, pair, side, seen)
            cells.setdefault((pair["case"], pair["client"]), []).append(
                {side: _outcome(comparison, evidence, pair, side) for side in pair["order"]})
        results.append(cells)
    return results


def compare_answers(comparison, evidence, names, *, rows=None):
    """Judge the candidate against the last release. Repeated failures come back as tails, not as problems."""
    first, again = _checked_answers(comparison, evidence, names, rows)
    problems, found, closed = [], {}, set()
    # New scenarios are written for the change, so their gains must not hide a decline in the others.
    for scope, new in ((" in the scenarios of the last release", comparison["novel"]), ("", [])):
        runs = [run for (key, _), cell in first.items() if key not in new for run in cell]
        better = sum(run["candidate"][0] > run["baseline"][0] for run in runs)
        worse = sum(run["candidate"][0] < run["baseline"][0] for run in runs)
        if significant(worse, better):
            problems.append(f"the candidate lost {worse} pairs and won {better}{scope}")
            break
    for client in CLIENTS:
        pairs = [pair for pair in evidence["pairs"] if pair["client"] == client]
        grown = sum(any(pair[side]["status"] == "provider_refusal" for side in pair["order"])
                    or 100 * pair["candidate"]["context_tokens"]
                    > (100 + RULE["input_growth_percent"]) * pair["baseline"]["context_tokens"] for pair in pairs)
        if significant(grown, len(pairs) - grown):
            problems.append(f"{client} needs over {RULE['input_growth_percent']}% more input "
                            f"in {grown} of {len(pairs)} pairs")
    for (key, client), cell in again.items():
        name = (names.get(key), client)
        failures, before = [sum(run[side][1] for run in cell if side in run) for side in ("candidate", "baseline")]
        if "baseline" in cell[0] and failures - before >= RULE["critical_excess"]:
            problems.append(f"critical regression in {name[0] or key} {client}: "
                            f"{failures} of {len(cell)} runs, was {before}")
        if sum(run["candidate"][0] for run in cell) >= RULE["closing_passes"]:
            closed.add(name)
        else:
            found[name] = failures > 1
    for (key, client), cell in first.items():
        if (key, client) not in again and not any(run["candidate"][0] for run in cell):
            found[names.get(key), client] = False
    # A scenario that the candidate deleted or rewrote has no current entry to follow up.
    return problems, {cell: critical for cell, critical in found.items() if cell[0]}, closed, better, worse


def tail_problems(comparison, rows, found, closed, previous, current):
    """Every repeated failure is on record, none disappears unproven, and a major leaves none due."""
    problems = []
    for cell, critical in sorted(found.items()):
        tail, name = current.get(cell), " ".join(cell)
        if tail is None or tail["closed"] and cell in previous and previous[cell]["closed"]:
            problems.append(f"{'reopen' if tail else 'record'} the tail {name} in {TAILS}")
        elif critical and not tail["critical"]:
            problems.append(f"mark the tail {name} as critical")
    for cell, tail in sorted(open_tails(previous).items()):
        if cell not in current and cell not in closed:
            problems.append(f"the tail {' '.join(cell)} needs {RULE['closing_passes']} passing runs of "
                            f"{RULE['rechecks']} or a reason to close")
        elif tail["critical"] and cell in current and not current[cell]["critical"]:
            problems.append(f"the tail {' '.join(cell)} stays critical until it is closed")
    for cell in due_tails(comparison, rows, current):
        problems.append(f"close the tail {' '.join(cell)} before a major")
    return problems


def release_decision(comparison, evidence, rows, previous, current):
    """Return the owner statement, or fail with every reason that blocks the release."""
    problems, found, closed, better, worse = [], {}, set(), 0, 0
    if comparison["cases"] or evidence:
        names = {digest(row): case for case, row in rows.items()}
        problems, found, closed, better, worse = compare_answers(comparison, evidence, names, rows=rows)
    problems += tail_problems(comparison, rows, found, closed, previous, current)
    require(not problems, "; ".join(problems))
    summary = {key: value for key, value in (evidence or {}).items() if key != "comment"}
    exception = ""
    if "provider_refusal" in summary:
        proof = summary["provider_refusal"]
        exception = (f" I verified one unscored provider refusal for trial {proof['trial']} "
                     f"with evidence {digest(proof)}. I accept the conservative pair and input bounds.")
    return (f"I verified independent release comparison v3 {digest([summary, [*current.values()]])}: "
            f"{comparison['version']} against {comparison['tag']}, {better} pairs better, {worse} worse, "
            f"{len(open_tails(current))} open tails. "
            "I accept the unknown backend snapshot and sampling seed for both native clients." + exception)


# One owner-authorised merge. Remove these pins after publication.
V57_PR = 121
V57_BASE = "0053b3f399ad2a5a7cb713d086479ee210fd6411"
V57_CANDIDATE = "92afc60c1d54d87971189d1cf2175096a7a44ad7"
V57_DELTA = "c3c96be5962bdacb4b3f9767e64fbbe2990d5a921e7eaa799377e995a21916b8"
V57_PLAN = "cf14f445aac2cfcfce20d61e002669d0360bcf13a54086d9dc55227bf468213f"


def _v57_merge(target, comparison):
    """Allow only the reviewed v57 tree on its PR and the ensuing master push."""
    env = os.environ
    if (comparison["version"] != "57.0.0" or subscription_plan(comparison) != V57_PLAN
            or env.get("GITHUB_REPOSITORY") != REPO or env.get("GITHUB_SHA") != target):
        return False
    event, ref = env.get("GITHUB_EVENT_NAME"), env.get("GITHUB_REF")
    if (event, ref) not in (("pull_request", f"refs/pull/{V57_PR}/merge"), ("push", "refs/heads/master")):
        return False
    if event == "push" and git("show", "-s", "--format=%s", target).decode().strip() != (
            f"Merge pull request #{V57_PR} from ValentinNikolaev/claude/v57-prep"):
        return False
    tree, *parents = revision(target)
    if len(parents) != 2 or parents[0] != env.get("TRUSTED"):
        return False
    base, head = parents
    # The policy merge immediately follows V57_BASE. Its topic branch has one commit.
    policy_tree, *policy_parents = revision(base)
    if (len(policy_parents) != 2 or policy_parents[0] != V57_BASE
            or revision(policy_parents[1]) != [policy_tree, V57_BASE]
            or set(changed_paths(V57_BASE, base)) != {
                "scripts/skill_regression.py", "tests/test_v57_release_exception.py"}
            or revision(head) != [tree, V57_CANDIDATE, base]):
        return False
    # Include paths, modes and full blob IDs for every change, even outside the delivery.
    delta = git("diff-tree", "--raw", "-r", "-z", "--no-renames", "--no-abbrev",
                "--no-commit-id", base, target)
    return hashlib.sha256(delta).hexdigest() == V57_DELTA


def release(args, tag, baseline, target):
    comparison = release_plan(tag, baseline, target)
    rows, current = scenario_rows(target), read_tails(target)
    # A trusted checkout is the PR base. A manual run of an older commit has nothing earlier to compare.
    previous = read_tails(git("merge-base", os.environ.get("TRUSTED") or "HEAD", target).decode().strip())
    unknown = sorted(case for case, _ in open_tails(current) if case not in rows)
    require(not unknown, f"open tail for an unknown scenario: {', '.join(unknown)}")
    if args.command in ("plan", "template"):
        known = {cell: tail for cell, tail in (previous | current).items() if cell[0] in rows}
        cells = {*due_tails(comparison, rows, known), *(tuple(cell.rsplit(":", 1)) for cell in args.close)}
        require(cells <= known.keys(), "--close expects CASE:CLIENT of a known tail")
        draft = release_template(comparison, sorted([digest(rows[case]), client] for case, client in cells))
        if args.command == "template":
            print(json.dumps(draft, sort_keys=True, indent=2))
            return
        answers = 2 * len(draft["pairs"]) + RULE["rechecks"] * len(cells)
        print(json.dumps(dict(plan=draft["plan"], comparison=comparison, scenarios=len(comparison["cases"]),
                              answers=answers, closing=sorted(map(list, cells)), open_tails=len(open_tails(current))),
                         sort_keys=True, indent=2))
        return
    # Without scenarios to compare, runs are needed only to drop a tail.
    needed = comparison["cases"] or open_tails(previous).keys() - current.keys()
    evidence = committed(target, EVIDENCE, None) if needed else None
    if args.command == "check" and evidence is None and _v57_merge(target, comparison):
        require(current == read_tails(V57_CANDIDATE) and len(open_tails(current)) == 3,
                "changed v57 tail record")
        print(f"::warning::v57.0.0 only, PR #{V57_PR}: owner exception. Codex and Claude live comparison "
              "INCOMPLETE (478/480 main answers). No passing result or tail closure credited. "
              "Regression performance remains unverified.")
        return
    require(evidence or not comparison["cases"], f"missing {EVIDENCE}, scenarios to compare: {len(comparison['cases'])}")
    statement = release_decision(comparison, evidence, rows, previous, current)
    if args.command == "statement" and evidence:
        print(statement)
        return
    if evidence:
        authorize(evidence["comment"], statement)
    print(f"{tag} {baseline} -> {target}: verified {len(comparison['cases'])} scenarios for "
          f"{len(comparison['affected'])} affected skills, plan {subscription_plan(comparison)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["plan", "template", "statement", "check", "tails"])
    parser.add_argument("--target", default="HEAD")
    parser.add_argument("--pr", type=int)
    parser.add_argument("--close", action="append", default=[], metavar="CASE:CLIENT",
                        help="also run a known tail six times so it can be closed")
    args = parser.parse_args()
    target = git("rev-parse", "--verify", "--end-of-options", args.target + "^{commit}").decode().strip()
    if args.command == "tails":
        for (case, client), tail in sorted(open_tails(read_tails(target)).items()):
            print(f"{case} {client} since {tail['since']}{' CRITICAL' if tail['critical'] else ''}: {tail['note']}")
        return
    if args.command == "check":
        require(target == git("rev-parse", "HEAD").decode().strip(), "wrong checkout target")
    tag, baseline = published()
    comparison = trusted_v56_impact(plan(tag, baseline, target), target)
    native = comparison["deliveries"] == DELIVERIES
    if not native and v56_plans(comparison["deliveries"]) is None:
        release(args, tag, baseline, target)
        return
    identity = native_plan(comparison) if native else subscription_plan(comparison)
    if args.command == "template":
        require(not native, "use the native 56D recorder")
        print(json.dumps(subscription_template(comparison), sort_keys=True, indent=2))
        return
    if args.command == "plan":
        output = dict(plan=identity, comparison=comparison)
        if not native:
            output["protocol"] = SUBSCRIPTION_FORMAT
            output["subscription_pairs"] = comparison["pairs"] * len(CLIENTS)
            output["subscription_observations"] = comparison["observations"] * len(CLIENTS)
        print(json.dumps(output, sort_keys=True, indent=2))
        return
    if comparison["affected"]:
        evidence = parse(git("cat-file", "blob", f"{target}:{EVIDENCE}"))
        if native:
            if args.command == "statement":
                print(native_statement(comparison, evidence, args.pr, target))
                return
            check_native(comparison, evidence, target)
            print(f"Verified native plan {identity}")
            return
        require(isinstance(evidence, dict), "expected evidence object")
        statement = subscription_decision(comparison, evidence)
        if args.command == "statement":
            print(statement)
            return
        authorize(evidence["comment"], statement)
    print(f"{tag} {baseline} -> {target}: verified {len(comparison['affected'])} affected skills, plan {identity}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(f"Skill regression check failed: {error}. See scripts/skill-regression.md.")
