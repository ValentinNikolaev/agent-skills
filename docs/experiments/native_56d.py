"""Offline recorder and assessor for the reserved native comparison. Never dispatches."""
import argparse
from contextlib import closing, contextmanager
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import skill_regression as gate
from skill_regression import digest, fields, integer, parse, require

SETTINGS = dict(client="codex-win32-x64-0.177.4", provider="ChatGPT", model="gpt-6-sol",
                binary="a7e945068d6eee4c2f6ffbaf0e7532fb1f2fbee787f87c967c0303d81a19b03b",
                effort="medium", tier="default", snapshot=None, seed=None, timeout=300,
                tools=["installed-skill-read"], hooks=[], integrations=[], instructions=[],
                telemetry="local-complete-v1", fallback=False)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    return parse(path.read_bytes())


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False).encode()


def recorder():
    return sha(Path(__file__).read_bytes().replace(b"\r\n", b"\n"))


def verify_inputs(comparison, facts, rubrics):
    gate.native_plan(comparison)
    pins = gate.REGISTRATION
    require(recorder() == pins["recorder"] and digest(SETTINGS) == pins["settings"], "recorder/settings drift")
    require(facts.keys() == rubrics.keys() == comparison["cases"].keys()
            and digest(facts) == pins["facts"] and digest(rubrics) == pins["rubrics"]
            and digest({k: sorted(v) for k, v in rubrics.items()}) == pins["required"], "private input drift")


def inventory(commit, catalog):
    prefix = "codex/skills/"
    files = gate.contents({p: v for p, v in gate.snapshot(commit).items() if p.startswith(prefix)})
    result = {p[len(prefix):]: sha(raw) for p, raw in files.items()}
    require(len(catalog) == 67 and {p.split("/")[0] for p in result} == set(catalog)
            and all(name + "/SKILL.md" in result for name in catalog), "incomplete Codex inventory")
    return result


def environment(config):
    fields(config, "root account binary settings")
    root = Path(config["root"])
    require(root.is_absolute() and root.resolve() == root and not root.is_relative_to(ROOT)
            and gate.label(config["account"]) and digest(config["settings"]) == digest(SETTINGS)
            and sha(Path(config["binary"]).read_bytes()) == SETTINGS["binary"], "wrong client or environment")
    return digest(config)


def inspect_install(root, expected):
    require(root.is_dir() and not root.is_symlink(), "missing isolation root")
    paths = []
    pending = [root]
    while pending:
        path = pending.pop()
        require(not path.is_symlink() and path.resolve() == path
                and not (getattr(path.lstat(), "st_file_attributes", 0) & 1024), "linked install entry")
        if path != root:
            paths.append(path)
        if path.is_dir():
            pending.extend(path.iterdir())
    files = {path.relative_to(root).as_posix(): sha(path.read_bytes()) for path in paths if path.is_file()}
    wanted = {"skills/" + name: value for name, value in expected.items()}
    directories = {"work", "skills"}
    for name in wanted:
        directories.update(str(p.as_posix()) for p in Path(name).parents if p != Path("."))
    require(files == wanted and {p.relative_to(root).as_posix() for p in paths if p.is_dir()} == directories,
            "unexpected files, directories or installed content")


def prepare(folder, base, candidate, author, config, facts, rubrics):
    require(folder == Path(config["root"]).parent / gate.REGISTRATION["study"],
            "use the single registered ledger beside the isolation root")
    tag, release = gate.published()
    require(gate.api("git/ref/heads/master")["object"]["sha"] == base
            and gate.git("rev-parse", "HEAD").decode().strip() == base, "use trusted master")
    comparison = gate.plan(tag, release, candidate)
    gate.verify_candidate(comparison, base, candidate)
    verify_inputs(comparison, facts, rubrics)
    lock = gate.manifest(comparison, base, candidate, environment(config), author)
    installs = {side: inventory(commit, catalog) for side, commit, catalog in
                zip(("baseline", "candidate"), (release, candidate), comparison["catalogs"])}
    study = dict(lock=lock, comparison=comparison, installs=installs, config=config, facts=facts, rubrics=rubrics)
    return initialise(folder, study)


def initialise(folder, study):
    folder.mkdir(mode=0o700)
    with closing(sqlite3.connect(folder / "ledger.db")) as db, db:
        db.execute("CREATE TABLE journal (name TEXT PRIMARY KEY, value BLOB NOT NULL)")
        add(db, "study", study)
    return digest(study)


def add(db, name, value):
    db.execute("INSERT INTO journal VALUES (?, ?)", (name, encode(value)))


def get(db, name):
    row = db.execute("SELECT value FROM journal WHERE name=?", (name,)).fetchone()
    require(row, f"missing {name}")
    return parse(row[0])


@contextmanager
def locked(folder, fingerprint):
    with closing(sqlite3.connect((folder / "ledger.db").as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        study = get(db, "study")
        require(digest(study) == fingerprint, "private lock drift")
        verify_inputs(study["comparison"], study["facts"], study["rubrics"])
        yield db, study


def task(study, slot):
    key = slot["case"]
    return dict(prompt=study["comparison"]["cases"][key]["prompt"], record=study["facts"][key])


def reserve(db, study):
    index = db.execute("SELECT count(*) FROM journal WHERE name LIKE 'reserved/%'").fetchone()[0]
    require(index < 20, "budget exhausted")
    if index:
        get(db, f"accepted/{index - 1}")
        review_logs(db, study, index)
    if index >= 2:
        get(db, "pilot")
    slot = study["lock"]["slots"][index]
    require(environment(study["config"]) == study["lock"]["environment"], "environment drift")
    inspect_install(Path(study["config"]["root"]), study["installs"][slot["side"]])
    nonce = secrets.token_hex(32)
    add(db, f"reserved/{index}", dict(nonce=nonce, blind=secrets.token_hex(24)))
    return dict(index=index, nonce=nonce, trial=slot["trial"], task=task(study, slot))


def capture(study, index, nonce, raw, original):
    """Validate a complete ordered host transcript, including the receiver's flush record."""
    slot = study["lock"]["slots"][index]
    install = study["installs"][slot["side"]]
    root = Path(study["config"]["root"])
    data = parse(raw)
    fields(data, "session turn header events end")
    require(all(gate.label(data[k]) for k in ("session", "turn")), "missing host identity")
    require(data["header"]["source_sha256"] == original, "original host log digest mismatch")
    header = dict(source_sha256=original, nonce=nonce, trial=slot["trial"], manifest=digest(study["lock"]),
                  task=digest(task(study, slot)), environment=study["lock"]["environment"],
                  cwd=str(root / "work"), settings=SETTINGS, inventory=digest(install))
    require(digest(data["header"]) == digest(header), "stale capture, client, settings or install")
    events = data["events"]
    require(isinstance(events, list) and len(events) >= 3, "missing events")
    routes, pending, total, answer = [], None, 0, None
    requests = set()
    for i, event in enumerate(events):
        kind = event["kind"]
        common = "seq session turn kind "
        require(integer(event["seq"], i, i) and event["session"] == data["session"]
                and event["turn"] == data["turn"], "missing, reordered or foreign event")
        if i == 0:
            fields(event, common + "inventory")
            require(kind == "catalog" and event["inventory"] == digest(install), "incomplete discovery")
        elif pending is not None:
            fields(event, common + "name path sha256 success")
            path = pending + "/SKILL.md"
            require(kind == "read" and event["name"] == pending and event["success"] is True
                    and event["path"] == str(root / "skills" / path)
                    and event["sha256"] == install[path], "failed or mismatched skill access")
            routes.append(pending)
            pending = None
        elif kind == "host.skill_invocation":
            fields(event, common + "name scope invocation")
            pending = event["name"]
            require(event["scope"] == "user" and event["invocation"] == "implicit"
                    and pending not in routes and pending + "/SKILL.md" in install, "ambiguous activation")
        elif kind == "usage":
            fields(event, common + "request model input cached")
            require(event["model"] == SETTINGS["model"] and integer(event["input"], 1, 2**31-1)
                    and integer(event["cached"], 0, event["input"]), "invalid model or measured usage")
            require(gate.label(event["request"]) and event["request"] not in requests, "duplicate model request")
            requests.add(event["request"])
            total += event["input"]
        elif kind == "answer":
            fields(event, common + "text")
            answer = event["text"]
            require(i == len(events)-1 and isinstance(answer, str) and answer.strip(), "expected first final answer")
        else:
            raise ValueError("unapproved tool or event")
    end = data["end"]
    fields(end, "count digest input dropped flushed terminated cleaned elapsed_ms")
    require(pending is None and answer and integer(total, 1, 2**31-1)
            and integer(end["count"], len(events), len(events)) and end["digest"] == digest(events)
            and integer(end["input"], total, total) and integer(end["dropped"], 0, 0)
            and all(end[k] is True for k in ("flushed", "terminated", "cleaned"))
            and integer(end["elapsed_ms"], 1, 300000), "incomplete capture, usage, timeout or cleanup")
    return dict(session=data["session"], turn=data["turn"], routes=routes, context_tokens=total,
                answer=answer, trace=sha(raw), source_sha256=original)


def replay_log(db, study, i):
    reservation = get(db, f"reserved/{i}")
    raw = bytes.fromhex(get(db, f"log/{i}"))
    path = Path(get(db, f"source/{i}"))
    require(path.is_file() and not path.is_symlink(), "missing original host log")
    original = path.read_bytes()
    require(original and original != raw, "expected separate original host log")
    return capture(study, i, reservation["nonce"], raw, sha(original))


def record(folder, fingerprint, index, source, source_log):
    # Commit the sole attempt before decoding. A crash or rejected capture blocks all successors.
    with locked(folder, fingerprint) as (db, study):
        get(db, f"reserved/{index}")
        add(db, f"attempt/{index}", True)
    with locked(folder, fingerprint) as (db, study):
        add(db, f"log/{index}", source.read_bytes().hex())
        add(db, f"source/{index}", str(source_log.absolute()))
    with locked(folder, fingerprint) as (db, study):
        result = replay_log(db, study, index)
        add(db, "original/" + result["source_sha256"], index)
        add(db, "session/" + result["session"], index)
        add(db, "turn/" + result["turn"], index)
        add(db, f"accepted/{index}", digest(result))
        return result["trace"]


def review_logs(db, study, count):
    results = {}
    for i in range(count):
        result = replay_log(db, study, i)
        require(get(db, f"accepted/{i}") == digest(result)
                and get(db, "original/" + result["source_sha256"]) == i
                and get(db, "session/" + result["session"]) == i
                and get(db, "turn/" + result["turn"]) == i, "changed or reused log")
        results[i] = result
    return results


def pilot(db, study, traces):
    results = review_logs(db, study, 2)
    require(traces == [r["trace"] for r in results.values()]
            and all("end-of-task-report" in r["routes"] for r in results.values()),
            "inspect both positive pilot captures")
    add(db, "pilot", traces)


def blind(db, study):
    rows = {}
    for i, result in review_logs(db, study, 20).items():
        slot = study["lock"]["slots"][i]
        key = get(db, f"reserved/{i}")["blind"]
        rows[key] = dict(task=task(study, slot), rubric=study["rubrics"][slot["case"]], answer=result["answer"])
    require(len(rows) == 20, "blind ID collision")
    return dict(sorted(rows.items()))


def freeze(db, study, grades):
    rows = blind(db, study)
    fields(grades, "assessor blind scores")
    require(gate.label(grades["assessor"]) and grades["assessor"].lower() != study["lock"]["author"].lower()
            and grades["blind"] == digest(rows) and grades["scores"].keys() == rows.keys(),
            "need independent, complete blind assessment")
    for score in grades["scores"].values():
        fields(score, "quality completed authority false_positives")
    add(db, "grades", grades)
    return digest(grades)


def audit(db, study):
    grades = get(db, "grades")
    results = review_logs(db, study, 20)
    require(grades["blind"] == digest(blind(db, study)), "blind records changed")
    return dict(grades=digest(grades), manifest=digest(study["lock"]), logs={
        get(db, f"reserved/{i}")["blind"]: dict(slot=study["lock"]["slots"][i], trace=result["trace"],
                                                source_sha256=result["source_sha256"],
                                                routes=result["routes"], context_tokens=result["context_tokens"])
        for i, result in results.items()})


def replay(db, study, verified):
    report = audit(db, study)
    grades = get(db, "grades")
    fields(verified, "assessor report accepted")
    require(verified["assessor"] == grades["assessor"] and verified["accepted"] is True
            and verified["report"] == digest(report), "missing original log verification")
    r, comparison, lock = gate.REGISTRATION, study["comparison"], study["lock"]
    pairs = {}
    for opaque, log in report["logs"].items():
        slot = log["slot"]
        key, run = slot["case"], slot["run"]
        pair = pairs.setdefault((key, run), dict(case=key, run=run))
        pair[slot["side"]] = dict(trial=slot["trial"], profile=r["settings"], status="ok",
                                  routes=log["routes"], context_tokens=log["context_tokens"],
                                  trace=log["trace"], **grades["scores"][opaque])
    evidence = dict(format=r["format"], study=r["study"], comment=r["comment"],
                    plan=lock["plan"], base=lock["base"], candidate=lock["candidate"],
                    manifest=digest(lock), environment=lock["environment"], author=lock["author"],
                    assessor=grades["assessor"], assessment=digest([report, verified]), profile=r["settings"],
                    rubrics={k: sorted(v) for k, v in study["rubrics"].items()},
                    pairs=[pairs[k] for k in sorted(pairs)])
    gate.native_summary(comparison, evidence)
    return evidence


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices="plan reserve import pilot blind freeze audit replay".split())
    parser.add_argument("folder", type=Path)
    parser.add_argument("lock", nargs="?")
    parser.add_argument("--input", type=Path)
    parser.add_argument("--index", type=int)
    parser.add_argument("--source-log", type=Path)
    args = parser.parse_args(argv)
    folder = args.folder.resolve()
    require(not folder.is_relative_to(ROOT), "keep private records outside Git")
    if args.command == "plan":
        fingerprint = prepare(folder, **read(args.input))
        with locked(folder, fingerprint) as (_, study):
            return dict(lock=fingerprint, manifest=digest(study["lock"]), slots=study["lock"]["slots"],
                        inventories={side: digest(files) for side, files in study["installs"].items()})
    if args.command == "import":
        require(args.source_log and args.input and integer(args.index, 0, 19),
                "import requires --index, --input and --source-log")
        return record(folder, args.lock, args.index, args.input, args.source_log)
    with locked(folder, args.lock) as (db, study):
        if args.command == "reserve":
            return reserve(db, study)
        if args.command == "pilot":
            pilot(db, study, read(args.input))
            return "pilot recorded"
        if args.command == "blind":
            return blind(db, study)
        if args.command == "freeze":
            return freeze(db, study, read(args.input))
        if args.command == "audit":
            return audit(db, study)
        return replay(db, study, read(args.input))
