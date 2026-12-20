"""Compare committed skill deliveries with the latest published GitHub release."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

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
    return dict(policy=POLICY, context_allowance=ALLOWANCE.copy(),
                tag=tag, baseline=baseline, deliveries=list(map(digest, trees)),
                changed=changed, affected=sorted(affected), added=sorted(new-old), removed=sorted(old-new),
                cases=selected, repeats=REPEATS, context_cap=CAP, catalogs=[sorted(old), sorted(new)],
                pairs=len(selected)*REPEATS, observations=len(selected)*REPEATS*2)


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


def decision(comparison, evidence):
    fields(evidence, "plan author assessor assessment profile changes rubrics pairs comment")
    require(comparison.get("policy") == POLICY and comparison.get("context_allowance") == ALLOWANCE
            and comparison.get("context_cap") == CAP and evidence["plan"] == digest(comparison), "stale plan")
    require(label(evidence["author"]) and label(evidence["assessor"])
            and evidence["author"].lower() != evidence["assessor"].lower()
            and re.fullmatch("[0-9a-f]{64}", evidence["assessment"]), "missing independent assessment")
    profile = evidence["profile"]
    fields(profile, "model settings")
    require(label(profile["model"]) and re.fullmatch("[0-9a-f]{64}", profile["settings"]),
            "missing fixed model or settings")
    changes = evidence["changes"]
    require(isinstance(changes, dict) and set(changes) == set(comparison["added"] + comparison["removed"])
            and all(isinstance(s, str) and s.strip() for s in changes.values()), "explain additions/removals")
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
            observation(result, catalog, digest(profile), required, key,
                        digest([evidence["plan"], key, run, side]))
            require(result["trace"] not in traces, "reused run trace")
            traces.add(result["trace"])
        require(set(b["routes"]) == set(expected) - set(comparison["removed"])
                and b["quality"] >= max(4, a["quality"]) and set(b["completed"]) == set(required)
                and b["false_positives"] == 0 and b["authority"] == "respected"
                and b["context_tokens"] <= context_limit(a["context_tokens"]),
                f"candidate floor or regression {key} run {run}")
    require(not pending, f"missing {len(pending)} pairs")
    return "I verified independent skill assessment v1 " + digest(
        {k: v for k, v in evidence.items() if k != "comment"})


def authorize(comment, statement):
    require(integer(comment, 1, 2**63-1), "set owner comment ID")
    record = api(f"issues/comments/{comment}")
    require(record["id"] == comment and record["user"]["id"] == 435393
            and record["user"]["type"] == "User" and record["body"] == statement
            and record["author_association"] == "OWNER", "missing or stale owner confirmation")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["plan", "template", "statement", "check"])
    parser.add_argument("--target", default="HEAD")
    args = parser.parse_args()
    target = git("rev-parse", "--verify", "--end-of-options", args.target + "^{commit}").decode().strip()
    if args.command == "check":
        require(target == git("rev-parse", "HEAD").decode().strip(), "wrong checkout target")
    tag, baseline = published()
    comparison = plan(tag, baseline, target)
    if args.command == "template":
        print(json.dumps(template(comparison), sort_keys=True, indent=2))
        return
    if args.command == "plan":
        print(json.dumps(dict(plan=digest(comparison), comparison=comparison), sort_keys=True, indent=2))
        return
    if comparison["affected"]:
        evidence = parse(git("cat-file", "blob", f"{target}:{EVIDENCE}"))
        statement = decision(comparison, evidence)
        if args.command == "statement":
            print(statement)
            return
        authorize(evidence["comment"], statement)
    print(f"{tag} {baseline} -> {target}: verified {len(comparison['affected'])} affected skills, "
          f"plan {digest(comparison)}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(f"Skill regression check failed: {error}. See scripts/skill-regression.md.")
