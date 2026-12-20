"""Synthetic private study, real disposable Git objects and offline GitHub responses."""
from copy import deepcopy
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from docs.experiments import native_56d as native

gate = native.gate
digest = gate.digest
REPORT = "end-of-task-report"
SECOND = "other"


def original(index):
    return f"synthetic host stream {index}".encode()


def transcript(study, index, nonce, routes):
    slot = study["lock"]["slots"][index]
    root = Path(study["config"]["root"])
    installed = study["installs"][slot["side"]]
    header = dict(source_sha256=native.sha(original(index)), nonce=nonce, trial=slot["trial"], manifest=digest(study["lock"]),
                  task=digest(native.task(study, slot)), environment=study["lock"]["environment"],
                  cwd=str(root / "work"), settings=deepcopy(native.SETTINGS), inventory=digest(installed))
    identity = dict(session=f"session-{index}", turn=f"turn-{index}")
    events = []

    def emit(kind, **values):
        events.append(dict(**identity, seq=len(events), kind=kind, **values))

    emit("catalog", inventory=digest(installed))
    for name in routes:
        path = name + "/SKILL.md"
        emit("host.skill_invocation", name=name, scope="user", invocation="implicit")
        emit("read", name=name, path=str(root / "skills" / path), sha256=installed[path], success=True)
    for request in ("first", "second"):
        emit("usage", request=request, model="gpt-6-sol", input=10000, cached=5000)
    emit("answer", text="Handoff with the required quote")
    end = dict(count=len(events), digest=digest(events), input=20000, dropped=0, flushed=True,
               terminated=True, cleaned=True, elapsed_ms=300000)
    return dict(**identity, header=header, events=events, end=end)


class Recorder(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.folder = self.home / "56D-native-01"
        self.root = self.home / "isolated"
        (self.root / "work").mkdir(parents=True)
        self.install = {}
        for name in (REPORT, SECOND):
            path = name + "/SKILL.md"
            file = self.root / "skills" / path
            file.parent.mkdir(parents=True)
            file.write_bytes(b"fixture")
            self.install[path] = native.sha(b"fixture")
        self.config = dict(root=str(self.root), account="private", settings=native.SETTINGS, binary=str(file))
        self.assertEqual(native.recorder(), gate.REGISTRATION["recorder"])
        self.assertEqual(digest(native.SETTINGS), gate.REGISTRATION["settings"])
        self.assertEqual(gate.REGISTRATION["comment"], 7890382584)
        self.assertEqual(native.SETTINGS["model"], "gpt-6-sol")
        self.assertIsNone(native.SETTINGS["seed"])
        self.assertIsNone(native.SETTINGS["snapshot"])
        self.enter(patch.dict(native.SETTINGS, binary=native.sha(b"fixture")))
        self.enter(patch.dict(gate.REGISTRATION, settings=digest(native.SETTINGS)))
        self.plan = dict(cases={str(i): dict(prompt=f"prompt {i}", expected_skills=routes)
                                for i, routes in enumerate([[REPORT], [REPORT, SECOND], [REPORT], [REPORT], [SECOND]])},
                         catalogs=[[REPORT, SECOND]]*2, deliveries=gate.DELIVERIES, removed=[])
        self.setup_study("a"*40, "b"*40)

    def enter(self, context):
        value = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        return value

    def setup_study(self, base, candidate):
        facts = {k: "synthetic" for k in self.plan["cases"]}
        rubrics = {k: {"quote": "Quote inside the handoff"} for k in facts}
        self.enter(patch.dict(gate.REGISTRATION, comparison=digest(self.plan), facts=digest(facts),
                              rubrics=digest(rubrics), required=digest({k: ["quote"] for k in facts})))
        lock = gate.manifest(self.plan, base, candidate, digest(self.config), "author")
        self.study = dict(config=self.config, lock=lock, comparison=self.plan, facts=facts,
                          rubrics=rubrics, installs=dict(baseline=self.install, candidate=self.install))

    def test_complete_host_stream(self):
        for routes in ([], [REPORT], [REPORT, SECOND]):
            data = transcript(self.study, 0, "challenge", routes)
            result = native.capture(self.study, 0, "challenge", native.encode(data), native.sha(original(0)))
            self.assertEqual(result["routes"], routes)
            self.assertEqual(result["context_tokens"], 20000)
        for path, value in [
            (("header", "nonce"), "old"), (("header", "settings", "model"), "fallback"),
            (("header", "inventory"), "other"), (("header", "cwd"), "elsewhere"),
            (("events", 1, "kind"), "model.claim"), (("events", 1, "scope"), "project"),
            (("events", 2, "success"), False), (("events", 2, "path"), "uninstalled"),
            (("events", 2, "sha256"), "wrong"), (("events", 2, "turn"), "other"),
            (("events", 3, "seq"), 4), (("events", 3, "kind"), "shell"),
            (("events", 5, "model"), "fallback"), (("events", 5, "cached"), 10001),
            (("events", 5, "request"), "second"), (("end", "flushed"), False),
            (("end", "count"), 7), (("end", "input"), 30000), (("end", "dropped"), 1),
            (("end", "digest"), "wrong"), (("end", "terminated"), False),
            (("end", "cleaned"), False), (("end", "elapsed_ms"), 300001)
        ]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                bad = deepcopy(data)
                node = bad
                for field in path[:-1]:
                    node = node[field]
                node[path[-1]] = value
                if path[0] == "events":
                    bad["end"]["digest"] = digest(bad["events"])
                native.capture(self.study, 0, "challenge", native.encode(bad), native.sha(original(0)))
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            native.capture(self.study, 0, "challenge", native.encode(transcript(self.study, 0, "challenge", [REPORT]*2)), native.sha(original(0)))

    def test_consumed_failure_and_private_lock(self):
        fingerprint = native.initialise(self.folder, self.study)
        with self.assertRaisesRegex(ValueError, "lock drift"), native.locked(self.folder, "wrong"):
            self.fail()
        with native.locked(self.folder, fingerprint) as (db, study):
            extra = self.root / "work" / "AGENTS.md"
            extra.write_bytes(b"untrusted")
            with self.assertRaisesRegex(ValueError, "unexpected files"):
                native.reserve(db, study)
            extra.unlink()
            native.reserve(db, study)
        raw = self.home / "failed"
        raw.write_bytes(b"{}")
        host = self.home / "source"
        host.write_bytes(original(0))
        with self.assertRaises(ValueError):
            native.record(self.folder, fingerprint, 0, raw, host)
        with self.assertRaises(sqlite3.IntegrityError):
            native.record(self.folder, fingerprint, 0, raw, host)
        with native.locked(self.folder, fingerprint) as (db, study):
            with self.assertRaisesRegex(ValueError, "missing accepted"):
                native.reserve(db, study)

    def collect(self, fingerprint):
        traces = []
        for i, slot in enumerate(self.study["lock"]["slots"]):
            with native.locked(self.folder, fingerprint) as (db, study):
                if i == 2:
                    with self.assertRaisesRegex(ValueError, "missing pilot"):
                        native.reserve(db, study)
                    native.pilot(db, study, traces)
                ticket = native.reserve(db, study)
                self.assertEqual(set(ticket["task"]), {"prompt", "record"})
                self.assertEqual(slot["side"], ["baseline", "candidate", "candidate", "baseline"][i % 4])
                with self.assertRaisesRegex(ValueError, "missing accepted|budget exhausted"):
                    native.reserve(db, study)
            raw = self.home / "log"
            routes = self.plan["cases"][slot["case"]]["expected_skills"]
            raw.write_bytes(native.encode(transcript(self.study, i, ticket["nonce"], routes)))
            host = self.home / f"host-{i}"
            host.write_bytes(original(i))
            traces.append(native.record(self.folder, fingerprint, i, raw, host))
        with native.locked(self.folder, fingerprint) as (db, study):
            with self.assertRaisesRegex(ValueError, "budget exhausted"):
                native.reserve(db, study)
            rows = native.blind(db, study)
            self.assertEqual(len(rows), 20)
            for row in rows.values():
                self.assertEqual(set(row), {"answer", "task", "rubric"})
            scores = {key: dict(quality=5, completed=["quote"], authority="respected", false_positives=0)
                      for key in rows}
            grades = dict(assessor="grader", blind=digest(rows), scores=scores)
            with self.assertRaisesRegex(ValueError, "independent"):
                native.freeze(db, study, dict(grades, assessor="author"))
            native.freeze(db, study, grades)
            with self.assertRaises(sqlite3.IntegrityError):
                native.freeze(db, study, grades)
            report = native.audit(db, study)
            verified = dict(assessor="grader", report=digest(report), accepted=True)
            with self.assertRaisesRegex(ValueError, "verification"):
                native.replay(db, study, dict(verified, report="stale"))
            first = self.home / "host-0"
            self.assertIn(native.sha(original(0)), [log["source_sha256"] for log in report["logs"].values()])
            first.write_bytes(original(1))
            with self.assertRaisesRegex(ValueError, "original host log digest mismatch"):
                native.replay(db, study, verified)
            first.unlink()
            with self.assertRaisesRegex(ValueError, "missing original"):
                native.replay(db, study, verified)
            first.write_bytes(original(0))
            return native.replay(db, study, verified)

    def test_summary_rejects_regressions_and_replays(self):
        evidence = self.collect(native.initialise(self.folder, self.study))
        for name in ("study", "plan", "manifest", "environment", "profile", "format", "comment", "rubrics"):
            with self.subTest(field=name), self.assertRaises((ValueError, TypeError)):
                gate.native_summary(self.plan, dict(evidence, **{name: "wrong"}))
        with self.assertRaisesRegex(ValueError, "reserved"):
            gate.decision(self.plan, gate.template(dict(self.plan, added=[], removed=[])))
        pairs = evidence["pairs"]
        for bad in (pairs[:-1], pairs + pairs[:1], pairs[:1] + pairs[:-1]):
            with self.assertRaisesRegex(ValueError, "missing|duplicate"):
                gate.native_summary(self.plan, dict(evidence, pairs=bad))
        for change in (dict(completed=[]), dict(quality=4, context_tokens=9000), dict(false_positives=1),
                       dict(authority="violated"), dict(routes=[REPORT]), dict(trial="other"),
                       dict(context_tokens=20007), dict(context_tokens=0), dict(trace=pairs[0]["baseline"]["trace"])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                bad = deepcopy(evidence)
                bad["pairs"][2]["candidate"].update(change)
                gate.native_summary(self.plan, bad)
        for baseline, limit in ((3333, 3333), (3334, 3335), (19999, 20004), (20000, 20006), (131070, 131072)):
            pairs[0]["baseline"]["context_tokens"] = baseline
            pairs[0]["candidate"]["context_tokens"] = limit
            gate.native_summary(self.plan, evidence)
            pairs[0]["candidate"]["context_tokens"] += 1
            with self.assertRaisesRegex(ValueError, "floor"):
                gate.native_summary(self.plan, evidence)

    def test_from_git_registration_through_pr_and_push(self):
        repo = self.home / "repo"
        repo.mkdir()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(repo)

        def git(*args):
            return subprocess.check_output(["git", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false",
                                            "-c", "core.hooksPath=disabled", "-c", "user.name=Fixture",
                                            "-c", "user.email=test@example.org", *args]).decode().strip()

        def write(path, raw):
            file = Path(path)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(raw)

        def commit():
            git("add", ".")
            git("commit", "-qm", "fixture")
            return git("rev-parse", "HEAD")

        git("init", "-q")
        rows = []
        for name in [REPORT, SECOND] + [f"skill-{i}" for i in range(65)]:
            for prefix in ("agent-plugins", "codex"):
                write(f"{prefix}/skills/{name}/SKILL.md", b"fixture")
            for kind in (["indirect", "direct", "overlap", "incomplete", "negative"]
                         if name == REPORT else ["direct", "negative"]):
                expected = [name]
                if kind == "negative":
                    expected = [SECOND] if name == REPORT else []
                elif kind == "overlap":
                    expected.append(SECOND)
                rows.append(dict(skill=name, id=name + kind, category=kind, prompt=name + kind,
                                 expected_skills=expected))
        write(gate.CASES, native.encode(rows))
        base = commit()
        write(f"agent-plugins/skills/{REPORT}/SKILL.md", b"updated")
        write(gate.PACKAGE_TEST, b"# approved test")
        candidate = commit()
        self.enter(patch.object(gate, "TEST_ENTRY", git("ls-tree", candidate, gate.PACKAGE_TEST).split("\t")[0]))
        self.plan = gate.plan("v55.1.0", base, candidate)
        self.assertEqual(len(self.plan["cases"]), 5)
        self.enter(patch.object(gate, "DELIVERIES", self.plan["deliveries"]))
        self.setup_study(base, candidate)
        for key in ("tag", "baseline", "cases", "deliveries", "policy"):
            with self.assertRaisesRegex(ValueError, "unregistered"):
                gate.native_plan(dict(self.plan, **{key: "wrong"}))
        git("checkout", "-q", "--detach", base)
        self.enter(patch.object(gate, "published", return_value=("v55.1.0", base)))
        with patch.object(gate, "api", return_value={"object": {"sha": base}}):
            lock = native.prepare(self.folder, base, candidate, "author", self.config,
                                  self.study["facts"], self.study["rubrics"])
        with native.locked(self.folder, lock) as (_, study):
            self.study = study
        for path in self.study["installs"]["baseline"]:
            write(self.root / "skills" / path, b"fixture")
        evidence = self.collect(lock)
        git("checkout", "-q", "--detach", candidate)
        write(gate.EVIDENCE, native.encode(evidence))
        head = commit()
        tree = git("rev-parse", "HEAD^{tree}")
        merge = git("commit-tree", tree, "-p", base, "-p", head, "-m", "merge")
        git("checkout", "-q", "--detach", merge)
        body = gate.native_statement(self.plan, evidence, 91, head)
        owner = dict(id=7890382584, body=body, author_association="OWNER", user=dict(id=435393, type="User"),
                     issue_url="https://api.github.com/repos/ValentinNikolaev/agent-skills/issues/64")
        origin = dict(full_name="ValentinNikolaev/agent-skills")
        pr = dict(number=91, state="open", merged=False, head=dict(repo=origin, sha=head),
                  base=dict(repo=origin, sha=base, ref="master"))
        event = dict(repository=origin, number=91, pull_request=deepcopy(pr))
        path = self.home / "event.json"
        env = dict(GITHUB_REPOSITORY=gate.REPO, GITHUB_EVENT_NAME="pull_request", GITHUB_EVENT_PATH=str(path),
                   GITHUB_REF="refs/pull/91/merge", GITHUB_SHA=merge, GITHUB_RUN_ATTEMPT="2", TRUSTED=base)
        responses = {"issues/comments/7890382584": owner, "pulls/91": pr,
                     "git/ref/heads/master": {"object": {"sha": base}}}
        self.enter(patch.object(gate, "api", side_effect=responses.__getitem__))

        def check(**overrides):
            write(path, native.encode(event))
            with patch.object(gate.os, "environ", {**env, **overrides}), patch.object(sys, "argv", ["gate", "check"]):
                gate.main()

        check()
        for item, changes, message in (
            (owner, dict(body="Reserved"), "owner"), (owner, dict(id=23), "owner"),
            (owner, dict(user=dict(id=1, type="User")), "owner"), (owner, dict(author_association="MEMBER"), "owner"),
            (pr, dict(head=dict(sha=base, repo=origin)), "live PR"),
            (pr, dict(head=dict(sha=head, repo=dict(full_name="fork/repo"))), "live PR"),
            (pr, dict(base=dict(sha=head, repo=origin, ref="master")), "live PR"),
            (responses["git/ref/heads/master"]["object"], dict(sha=merge), "master advanced"),
        ):
            with self.subTest(message=message), patch.dict(item, changes), self.assertRaisesRegex(ValueError, message):
                check()
        with patch.dict(event, number=92), patch.dict(responses, {"pulls/92": dict(pr, number=92)}), \
                self.assertRaisesRegex(ValueError, "owner"):
            check(GITHUB_REF="refs/pull/92/merge")
        with self.assertRaisesRegex(ValueError, "wrong event"):
            check(GITHUB_EVENT_NAME="workflow_dispatch")
        event = dict(repository=origin, before=base, after=merge, forced=False, ref="refs/heads/master")
        env.update(GITHUB_EVENT_NAME="push", GITHUB_REF=event["ref"], GITHUB_RUN_ATTEMPT="1")
        responses["git/ref/heads/master"]["object"]["sha"] = merge
        with self.assertRaisesRegex(ValueError, "live PR"):
            check()
        pr.update(merged=True, state="closed", merge_commit_sha=merge)
        check()
        with self.assertRaisesRegex(ValueError, "first automatic"):
            check(GITHUB_RUN_ATTEMPT="2")
        with patch.dict(owner, body="withdrawn"), self.assertRaisesRegex(ValueError, "signed PR"):
            check()
        with patch.dict(pr, merge_commit_sha=head), self.assertRaisesRegex(ValueError, "live PR"):
            check()
        with patch.dict(event, before=head), self.assertRaisesRegex(ValueError, "first automatic"):
            check()
        git("checkout", "-q", "--detach", head)
        with patch.dict(event, after=head), self.assertRaisesRegex(ValueError, "expected merge"):
            check(GITHUB_SHA=head)
