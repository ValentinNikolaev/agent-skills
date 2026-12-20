"""Only disposable Git objects, a simulated Codex subprocess and synthetic native traces."""

from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from docs.experiments import paired as study


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, data):
    Path(path).write_text(json.dumps(data), encoding="utf-8")


def fingerprint(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def events(session, answer=None):
    rows = [dict(type="thread.started", thread_id=session), dict(type="turn.started"),
            dict(type="item.completed", item=dict(type="agent_message", text=json.dumps(
                answer or dict(routes=["alpha"], answer="First answer")))),
            dict(type="turn.completed", usage=dict(input_tokens=42, cached_input_tokens=20))]
    return b"\n".join(json.dumps(row).encode() for row in rows)


class Paired(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)
        self.git("init", "-q")
        self.rows = []
        for skill in ("alpha", "other"):
            path = Path("agent-plugins/skills") / skill / "SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_text("Published instructions", encoding="utf-8")
            for kind in ("direct", "negative"):
                self.rows.append(dict(skill=skill, id=skill + kind, prompt="Request " + kind, category=kind,
                                      expected_skills=[] if kind == "negative" else [skill]))
        Path("tests/fixtures").mkdir(parents=True)
        write("tests/fixtures/activation_cases.json", self.rows)
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")
        Path("agent-plugins/skills/alpha/SKILL.md").write_text("Candidate", encoding="utf-8")
        self.git("commit", "-qam", "change")
        self.target = self.git("rev-parse", "HEAD")
        self.packets = []
        self.folder = Path("study")
        self.lock = None

    @staticmethod
    def git(*args):
        return subprocess.check_output(["git", "-c", "user.name=Tester", "-c", "user.email=t@example.org",
                                        "-c", "core.hooksPath=disabled", "-c", "commit.gpgsign=false",
                                        "-c", "core.autocrlf=false", *args]).decode().strip()

    def cli(self, command, *args):
        argv = ["paired", command, "study"]
        if command != "plan":
            argv.append(self.lock)
        with patch.object(sys, "argv", [*argv, *args]), redirect_stdout(io.StringIO()):
            study.main()

    def prepare(self, native=False):
        if native:
            write("settings", dict(model="snapshot-1", runner_sha256="b"*64, protocol="fixture"))
            mode = ["--target", self.target, "--settings", "settings"]
            keys = study.gate.plan("v1.0.0", self.base, self.target)["cases"]
        else:
            mode = ["--aa", "alpha", "--catalog", "alpha", "--host", "fixture"]
            keys = ["alphadirect", "alphanegative"]
        write("facts", {key: "synthetic" for key in keys})
        write("rubrics", {key: {"task": "hidden criteria"} for key in keys})
        self.cli("plan", "--tag", "v1.0.0", "--baseline", self.base, "--author", "one",
                 "--facts", "facts", "--rubrics", "rubrics", *mode)
        self.lock = fingerprint("study/manifest.json")
        self.manifest = read("study/manifest.json")
        self.slots = self.manifest["slots"]
        self.assertEqual(len(self.slots), 8)

    def simulate(self, argv, **kwargs):
        self.assertEqual(argv[:4], ["codex", "exec", "--json", "--ephemeral"])
        self.assertIn("--ignore-user-config", argv)
        self.assertIn("skip_host_skill_discovery", argv)
        self.assertIn("read-only", argv)
        for key in ("plugins", "shell_tool", "multi_agent", "memories"):
            self.assertEqual(argv[argv.index(key) - 1], "--disable")
        self.assertEqual(list(Path(kwargs["cwd"]).iterdir()), [])
        self.packets.append(kwargs["input"])
        kwargs["stdout"].write(events("session-" + str(len(self.packets))))
        return subprocess.CompletedProcess(argv, 0)

    def live(self, start, count, host=None):
        with patch.object(study.gate, "published", return_value=("v1.0.0", self.base)), \
                patch.object(study, "preflight", return_value=("codex", {})), \
                patch.object(subprocess, "run", side_effect=host or self.simulate):
            self.cli("live", "--authorized", "--start", str(start), "--count", str(count))

    def grades(self):
        self.cli("blind", "--output", "blind")
        bundle = read("blind")
        self.assertNotIn("baseline", json.dumps(bundle))
        self.assertNotIn("candidate", json.dumps(bundle))
        scores = {key: dict(quality=5, completed=["task"], authority="respected", false_positives=0)
                  for key in bundle["observations"]}
        for key, row in bundle["observations"].items():
            if "summary" in row:
                scores[key]["verified_log"] = row["trace"]
        return dict(assessor="two", lock=self.lock, plan=bundle["plan"], blind=fingerprint("blind"),
                    changes={}, scores=scores)

    def replay(self, grades):
        write("grades", grades)
        self.cli("replay", "--grades", "grades", "--output", "result")

    def test_pilot_remaining_blind_replay_and_integrity(self):
        self.prepare()
        self.live(1, 2)
        self.live(3, 6)
        self.assertGreater(int((self.folder / self.slots[0]["trial"] / "elapsed_ns").read_bytes()), 0)
        self.assertEqual(self.packets[::2], self.packets[1::2])
        for data in self.packets:
            self.assertIn(b"Published instructions", data)
            self.assertIn(b"synthetic", data)
            self.assertNotIn(b"hidden criteria", data)
            self.assertNotIn(b"expected_skills", data)
        grades = self.grades()
        self.replay(grades)
        result = read("result")
        self.assertEqual(result["diagnostic"], "packet-only")
        self.assertNotIn("pairs", result)
        self.assertEqual(result["comparisons"][0]["baseline"]["context_tokens"], 42)
        with self.assertRaises(FileExistsError):
            self.replay(grades)
        (self.folder / self.slots[0]["trial"] / "trace").write_bytes(b"{}")
        with self.assertRaisesRegex(ValueError, "trace drift"):
            self.replay(grades)

    def test_already_started_failure_and_resume(self):
        self.prepare()
        for start, count in ((0, 1), (1, 0), (1, 9), (8, 2)):
            with self.assertRaisesRegex(ValueError, "range"):
                self.live(start, count)
        def timeout(argv, **kwargs):
            kwargs["stdout"].write(b"partial\xe2")
            raise subprocess.TimeoutExpired(argv, 300)

        with self.assertRaisesRegex(ValueError, "slot 1 failed"):
            self.live(1, 2, timeout)
        first = self.folder / self.slots[0]["trial"]
        self.assertEqual((first / "events.jsonl").read_bytes(), b"partial\xe2")
        self.assertFalse((first / "complete").exists())
        with self.assertRaisesRegex(ValueError, "started"):
            self.live(1, 1)
        self.live(2, 7)
        self.assertEqual(len(self.packets), 7)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.grades()
        self.lock = "f"*64
        with self.assertRaisesRegex(ValueError, "manifest drift"):
            self.live(1, 1)

    def test_nonzero_exit_preserves_events_without_credit(self):
        self.prepare()

        def fail(argv, **kwargs):
            kwargs["stdout"].write(events("failed"))
            return subprocess.CompletedProcess(argv, 7)

        with self.assertRaisesRegex(ValueError, "slot 1 failed"):
            self.live(1, 1, fail)
        first = self.folder / self.slots[0]["trial"]
        self.assertEqual((first / "events.jsonl").read_bytes(), events("failed"))
        self.assertEqual((first / "exit_code").read_bytes(), b"7")
        self.assertFalse((first / "complete").exists())

    def test_bad_turns_and_missing_telemetry(self):
        raw = events("one")
        for bad in (events("one", {"answer": "unknown"}), raw.replace(b"agent_message", b"command_execution"),
                    raw.replace(b"cached_input_tokens", b"x"), raw.replace(b": 20", b": 43"), raw+b"\n"+raw):
            with self.subTest(bad=bad), self.assertRaises((ValueError, KeyError)):
                study.packet_result(bad)

    def test_preflight_rejects_api_login(self):
        with patch.object(study.shutil, "which", return_value=str(Path.cwd() / "codex")), \
                patch.object(os, "environ", {**os.environ, "OPENAI_API_KEY": "synthetic"}), \
                patch.object(subprocess, "check_output", side_effect=[b"fixture", b"API key"]) as calls:
            with self.assertRaisesRegex(ValueError, "subscription"):
                study.preflight("fixture")
            self.assertNotIn("OPENAI_API_KEY", calls.call_args.kwargs["env"])

    def native(self, reuse=False):
        self.prepare(native=True)
        for n, slot in enumerate(self.slots):
            identity = {k: slot[k] for k in ("trial", "input", "commit", "profile", "run")}
            log = slot["trial"] + ".log"
            write(log, dict(trial=slot["trial"], observed="synthetic host event"))
            trace = dict(identity=dict(lock=self.lock, **identity), session="same" if reuse else f"run{n}",
                         log_sha256=fingerprint(log),
                         attempt=1, status="ok", selection="native-observed", answer="First",
                         routes=[] if slot["task"] == study.digest(self.rows[1]) else ["alpha"],
                         usage=dict(input_tokens=42, cached_input_tokens=20))
            write(slot["trial"] + ".json", trace)

    def ingest(self):
        self.cli("import", "--source", ".", "--start", "1", "--count", "8")

    def test_native_gate_and_independent_grades(self):
        self.native()
        with self.assertRaisesRegex(ValueError, "mode"):
            self.live(1, 1)
        self.ingest()
        grades = self.grades()
        for bad in (dict(grades, assessor="ONE"), dict(grades, blind="0"*64), dict(grades, scores={})):
            with self.assertRaises(ValueError):
                self.replay(bad)
        candidate = self.slots[1]["blind"]
        log = grades["scores"][candidate]["verified_log"]
        grades["scores"][candidate]["verified_log"] = "0"*64
        with self.assertRaisesRegex(ValueError, "verify native log"):
            self.replay(grades)
        grades["scores"][candidate]["verified_log"] = log
        grades["scores"][candidate]["quality"] = 4
        with self.assertRaisesRegex(ValueError, "regression"):
            self.replay(grades)
        self.assertFalse(Path("result").exists())
        grades["scores"][candidate]["quality"] = 5
        self.replay(grades)
        result = read("result")
        study.gate.decision(study.gate.plan("v1.0.0", self.base, self.target), result)
        self.assertIsNone(result["comment"])
        self.assertEqual(result["assessment"], fingerprint("grades"))
        self.assertEqual(result["profile"]["settings"], fingerprint("study/settings.json"))
        self.assertEqual(result["pairs"][0]["baseline"]["trace"], fingerprint(self.slots[0]["trial"]+".log"))

    def test_native_log_integrity(self):
        self.native()
        self.ingest()
        grades = self.grades()
        (self.folder / self.slots[1]["trial"] / "native.log").write_bytes(b"edited")
        with self.assertRaisesRegex(ValueError, "native log drift"):
            self.replay(grades)

    def test_wrong_delivery_or_unobserved_routes(self):
        self.native()
        path = self.slots[0]["trial"] + ".json"
        trace = read(path)
        trace["identity"]["commit"] = self.target
        write(path, trace)
        with self.assertRaisesRegex(ValueError, "slot 1 failed"):
            self.ingest()
        trace["identity"]["commit"] = self.base
        trace["selection"] = "self-report"
        with self.assertRaisesRegex(ValueError, "unverified"):
            study.decode(study.encode(trace), self.manifest, self.slots[0], self.lock)

    def test_reused_session(self):
        self.native(reuse=True)
        self.ingest()
        with self.assertRaisesRegex(ValueError, "reused"):
            self.grades()

    def test_diagnostics_counts_failed_attempts_and_missing_telemetry(self):
        from docs.experiments import paired_diagnostics as diagnostics

        self.prepare()
        self.live(1, 8)
        grades = self.grades()
        direct = [slot for slot in self.slots if slot["task"] == "alphadirect"]
        candidate = next(slot for slot in direct if slot["side"] == "candidate")
        grades["scores"][candidate["blind"]].update(quality=2, completed=[], authority="violated", false_positives=1)
        write("grades", grades)
        (self.folder / direct[0]["trial"] / "elapsed_ns").unlink()
        report = diagnostics.report(self.folder, self.lock, Path("grades"))
        arm = report["arms"]["candidate"]
        self.assertEqual((arm["attempts"], arm["fully_correct_answers"]), (4, 1))
        self.assertEqual(arm["cost"]["input_tokens"]["per_fully_correct_answer"], 168)
        self.assertEqual(arm["cost"]["cached_input_tokens"]["total"], 80)
        self.assertIsNone(arm["cost"]["output_tokens"]["total"])
        self.assertEqual(arm["cost"]["output_tokens"]["missing"], 4)
        self.assertEqual(report["matched_transitions"], dict(pass_to_pass=1, pass_to_fail=1,
                                                             fail_to_pass=0, fail_to_fail=2))
        row = next(row for row in report["attempts"] if row["trial"] == candidate["trial"])
        item = study.digest([row["case"], "task"])
        self.assertEqual(set(row["failed_criteria"]), {"quality", "authority", "false_positives", "required:" + item})
        self.assertEqual(arm["tasks"][row["case"]]["required_items"][item]["outcome"], "split")
        self.assertEqual(report["assessment"], fingerprint("grades"))
        encoded = json.dumps(report)
        for private in ("First answer", "session-1", "hidden criteria", '"assessor"', '"author"'):
            self.assertNotIn(private, encoded)
        self.assertIsNone(next(row for row in report["attempts"] if row["trial"] == direct[0]["trial"])["elapsed_ns"])

    def test_diagnostics_native_includes_failing_gate_and_output(self):
        from docs.experiments import paired_diagnostics as diagnostics

        self.native()
        for slot in self.slots:
            trace_path = slot["trial"] + ".json"
            trace = read(trace_path)
            trace["usage"]["output_tokens"] = 0 if slot["side"] == "baseline" else 8
            write(trace_path, trace)
        self.ingest()
        grades = self.grades()
        for slot in self.slots:
            if slot["side"] == "candidate":
                grades["scores"][slot["blind"]]["quality"] = 1
        write("grades", grades)
        report = diagnostics.report(self.folder, self.lock, Path("grades"))
        candidate = report["arms"]["candidate"]
        self.assertEqual(candidate["fully_correct_answers"], 0)
        self.assertEqual(candidate["cost"]["output_tokens"]["total"], 32)
        self.assertIsNone(candidate["cost"]["output_tokens"]["per_fully_correct_answer"])
        self.assertEqual(candidate["cost"]["elapsed_ns"]["missing"], 4)
        self.assertEqual(report["arms"]["baseline"]["cost"]["output_tokens"]["total"], 0)
        self.assertEqual(report["matched_transitions"]["pass_to_fail"], 4)
        grades["scores"][self.slots[0]["blind"]]["verified_log"] = "0" * 64
        write("grades", grades)
        with self.assertRaisesRegex(ValueError, "unverified"):
            diagnostics.report(self.folder, self.lock, Path("grades"))

    def test_diagnostics_rejects_stale_incomplete_and_duplicate_evidence(self):
        from docs.experiments import paired_diagnostics as diagnostics

        self.prepare()
        self.live(1, 8)
        grades = self.grades()
        write("grades", grades)
        with self.assertRaisesRegex(ValueError, "manifest drift"):
            diagnostics.report(self.folder, "0" * 64, Path("grades"))
        self.manifest["slots"].append(self.slots[0])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            diagnostics.validated_slots(self.manifest)
        self.manifest["slots"].pop()
        self.slots[0]["run"] = 9
        with self.assertRaisesRegex(ValueError, "unpaired"):
            diagnostics.validated_slots(self.manifest)
        grade = grades["scores"].pop(self.slots[0]["blind"])
        write("grades", grades)
        with self.assertRaisesRegex(ValueError, "stale or incomplete"):
            diagnostics.report(self.folder, self.lock, Path("grades"))
        grades["scores"][self.slots[0]["blind"]] = grade
        write("grades", grades)
        (self.folder / self.slots[0]["trial"] / "complete").unlink()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            diagnostics.report(self.folder, self.lock, Path("grades"))

    def test_diagnostics_absolute_quality_and_input_boundaries(self):
        from docs.experiments import paired_diagnostics as diagnostics

        self.native()
        baseline = [slot for slot in self.slots if slot["side"] == "baseline"]
        candidate = [slot for slot in self.slots if slot["side"] == "candidate"]
        for slot, total in ((baseline[1], 131072), (candidate[1], 131073)):
            trace_path = slot["trial"] + ".json"
            trace = read(trace_path)
            trace["usage"]["input_tokens"] = total
            write(trace_path, trace)
        self.ingest()
        grades = self.grades()
        grades["scores"][baseline[0]["blind"]]["quality"] = 4
        grades["scores"][candidate[0]["blind"]]["quality"] = 3
        write("grades", grades)
        report = diagnostics.report(self.folder, self.lock, Path("grades"))
        rows = {row["trial"]: row for row in report["attempts"]}
        self.assertTrue(rows[baseline[0]["trial"]]["passed"])
        self.assertEqual(rows[candidate[0]["trial"]]["failed_criteria"], ["quality"])
        self.assertTrue(rows[baseline[1]["trial"]]["passed"])
        self.assertEqual(rows[candidate[1]["trial"]]["failed_criteria"], ["input_cap"])
        totals = report["arms"]["candidate"]["cost"]["input_tokens"]
        self.assertEqual(totals["per_attempt"], (131073 + 3 * 42) / 4)

    def test_diagnostics_historical_native_gate_excludes_reserved_delivery(self):
        from docs.experiments import paired_diagnostics as diagnostics

        self.native()
        self.ingest()
        write("grades", self.grades())
        with patch.object(diagnostics.study.gate, "DELIVERIES"):
            del diagnostics.study.gate.DELIVERIES
            report = diagnostics.report(self.folder, self.lock, Path("grades"))
            self.assertEqual(report["arms"]["candidate"]["fully_correct_answers"], 4)
            # Stand in for a historical plan of the reserved delivery without creating its real objects.
            self.manifest["plan"]["deliveries"] = [
                "2c1e7054172eb80ac804015ebe35452ec710d0f656c7c03ff5a5ee795de3b783",
                "43f6053beaaf7fe8400249f4ea1c1d0f04c9e7c56d664ecbe5f5a553bf39f121",
            ]
            with patch.object(diagnostics.study.gate, "plan", return_value=self.manifest["plan"]):
                with self.assertRaisesRegex(ValueError, "reserved comparison"):
                    diagnostics.validated_slots(self.manifest)

    def test_diagnostics_cli_unicode_stdout_and_missing_git_objects(self):
        from docs.experiments import paired_diagnostics as diagnostics

        argv = ["paired_diagnostics", "study", "0" * 64, "--grades", "grades"]
        # Valid case IDs can contain Unicode. Windows redirected stdout may use a legacy code page.
        expected = dict(attempts=[dict(case="a" * 64, task="\u0442\u0435\u0441\u0442")])
        output = io.BytesIO()
        with io.TextIOWrapper(output, encoding="cp1251") as stdout:
            with patch.object(sys, "argv", argv), patch.object(diagnostics, "report", return_value=expected), \
                    redirect_stdout(stdout):
                diagnostics.main()
            stdout.flush()
            self.assertEqual(json.loads(output.getvalue().decode("utf-8")), expected)
        error = subprocess.CalledProcessError(128, ["git", "private-path"], stderr=b"private-path")
        with patch.object(sys, "argv", argv), patch.object(diagnostics, "report", side_effect=error):
            with self.assertRaisesRegex(SystemExit, "full local clone") as caught:
                diagnostics.main()
        self.assertNotIn("private-path", str(caught.exception))

    def screen_cli(self, command, *args, exit_code=None):
        from docs.experiments import paired_screen as screening

        stdout = io.StringIO()
        with patch.object(sys, "argv", ["paired_screen", command, "study", self.lock, *args]), redirect_stdout(stdout):
            if exit_code is None:
                screening.main()
            else:
                with self.assertRaises(SystemExit) as caught:
                    screening.main()
                self.assertEqual(caught.exception.code, exit_code)
        return stdout.getvalue()

    def screen_preflight(self):
        target = self.slots[4]["task"]
        targets = [dict(case=target, facts="synthetic", criteria={"task": "hidden criteria"},
                        context_estimate=dict(baseline=16666, candidate=16671, source="fixture estimate"))]
        write("targets", targets)
        output = self.screen_cli("preflight", "--targets", "targets", "--output", "screen")
        self.assertIn("screen lock", output)
        screen = read("screen")
        self.assertEqual(screen["priority"], [target])
        self.assertEqual(screen["schedule"], [slot["trial"] for slot in self.slots[4:] + self.slots[:4]])
        self.assertTrue(screen["checks"][0]["context_estimate"]["exceeds_limit"])
        self.assertFalse(screen["authorization"])
        self.screen_args = ["--screen", "screen", "--screen-lock", fingerprint("screen")]

    def screening_grades(self, output="screen-blind"):
        self.screen_cli("blind", *self.screen_args, "--output", output)
        bundle = read(output)
        observations = bundle["observations"]
        self.assertNotIn('"side"', json.dumps(bundle))
        self.assertNotIn('"trial"', json.dumps(bundle))
        self.assertFalse(set(observations) & {slot["blind"] for slot in self.slots})
        self.assertTrue(all(set(row) == {"task", "rubric", "routes", "answer", "context_tokens"}
                            for row in observations.values()))
        scores = {blind: dict(quality=5, completed=["task"], authority="respected", false_positives=0)
                  for blind in observations}
        return dict(assessor="two", lock=self.lock, plan=bundle["plan"], screen=bundle["screen"],
                    blind=fingerprint(output), scores=scores)

    def verify_screen_grades(self, grades):
        index = getattr(self, "screen_grade_index", 0) + 1
        self.screen_grade_index = index
        frozen, verified, mapping = (f"{name}-{index}" for name in ("frozen", "verified", "mapping"))
        write(frozen, grades)
        self.screen_cli("reveal", *self.screen_args, "--grades", frozen, "--output", mapping)
        revealed = read(mapping)
        self.assertEqual(revealed["frozen_assessment"], fingerprint(frozen))
        self.assertEqual(revealed["blind"], grades["blind"])
        self.screen_mapping = revealed["observations"]
        self.screen_verified = dict(grades, frozen_assessment=fingerprint(frozen),
                                    scores={blind: dict(score, verified_log=self.screen_mapping[blind]["trace"])
                                            for blind, score in grades["scores"].items()})
        write(verified, self.screen_verified)
        self.screen_verified_path = verified
        return ["--grades", verified, "--frozen-grades", frozen]

    def screening_id(self, slot):
        return next(blind for blind, binding in self.screen_mapping.items() if binding["trial"] == slot["trial"])

    def test_screen_preflight_pins_priority_and_exact_inputs(self):
        from docs.experiments import paired_screen as screening

        self.native()
        self.screen_preflight()
        targets = read("targets")
        targets[0]["facts"] = "synthetic drift"
        targets[0]["criteria"]["task"] = "altered criterion"
        write("targets", targets)
        self.screen_cli("preflight", "--targets", "targets", "--output", "bad-screen", exit_code=1)
        self.assertEqual(read("bad-screen")["checks"][0]["issues"],
                         ["target_facts_mismatch", "target_criteria_mismatch"])
        with self.assertRaisesRegex(ValueError, "screen lock"):
            self.screen_cli("inspect", "--screen", "screen", "--screen-lock", "0"*64)
        self.manifest["slots"].reverse()
        raw = study.encode(self.manifest)
        (self.folder / "manifest.json").write_bytes(raw)
        with self.assertRaisesRegex(ValueError, "order drift"):
            screening.manifest_and_slots(self.folder, study.sha(raw))

    def test_screen_partial_grade_rejection_and_clean_subset(self):
        self.native()
        self.screen_preflight()
        self.cli("import", "--source", ".", "--start", "5", "--count", "2")
        before = json.loads(self.screen_cli("inspect", *self.screen_args, exit_code=2))
        self.assertEqual(before["priority_counts"], dict(captured=2, missing=2, invalid=0))
        self.assertTrue(before["incomplete"])
        self.assertEqual(len(before["attempts"]), 8)
        grades = self.screening_grades()
        grade_args = self.verify_screen_grades(grades)
        clean = json.loads(self.screen_cli("inspect", *self.screen_args, *grade_args, exit_code=2))
        self.assertEqual(clean["observed_regressions"], [])
        self.assertFalse(clean["authorization"])
        candidate = self.screening_id(self.slots[5])
        grades["scores"][candidate]["quality"] = 4
        grades["scores"][candidate]["completed"] = []
        grade_args = self.verify_screen_grades(grades)
        bad = json.loads(self.screen_cli("inspect", *self.screen_args, *grade_args, exit_code=1))
        self.assertEqual(bad["observed_regressions"][0]["reasons"], ["relative_quality", "required_items"])
        self.assertTrue(bad["incomplete"])
        self.cli("import", "--source", ".", "--start", "7", "--count", "2")
        after = self.screening_grades("new-screen-blind")
        self.assertFalse(set(after["scores"]) & set(grades["scores"]))
        with self.assertRaisesRegex(ValueError, "stale or incomplete grades"):
            self.screen_cli("inspect", *self.screen_args, *grade_args)

    def test_screen_detects_existing_nonpriority_and_tampered_attempts(self):
        self.native()
        self.screen_preflight()
        slot = self.slots[1]
        trace_path = slot["trial"] + ".json"
        trace = read(trace_path)
        trace["usage"]["input_tokens"] = 43
        write(trace_path, trace)
        self.cli("import", "--source", ".", "--start", "1", "--count", "2")
        first = json.loads(self.screen_cli("inspect", *self.screen_args, exit_code=1))
        self.assertEqual(first["unverified_reported_failures"][0]["reasons"], ["relative_context"])
        self.assertEqual(first["priority_counts"]["missing"], 4)
        grades = self.screening_grades()
        grade_args = self.verify_screen_grades(grades)
        assessed = json.loads(self.screen_cli("inspect", *self.screen_args, *grade_args, exit_code=1))
        self.assertEqual(assessed["observed_regressions"][0]["reasons"], ["relative_context"])
        (self.folder / slot["trial"] / "native.log").write_bytes(b"corrupt")
        invalid = json.loads(self.screen_cli("inspect", *self.screen_args, exit_code=1))
        self.assertEqual(invalid["counts"]["invalid"], 1)
        with self.assertRaisesRegex(ValueError, "invalid"):
            self.screen_cli("blind", *self.screen_args, "--output", "again")
        self.assertFalse(Path("again").exists())

    def test_screen_full_clean_remains_non_authorizing(self):
        self.native()
        self.screen_preflight()
        self.ingest()
        grades = self.screening_grades()
        grade_args = self.verify_screen_grades(grades)
        clean = json.loads(self.screen_cli("inspect", *self.screen_args, *grade_args))
        self.assertFalse(clean["incomplete"])
        self.assertFalse(clean["authorization"])
        self.assertEqual(clean["observed_regressions"], [])
        self.assertEqual(clean["counts"], dict(captured=8, missing=0, invalid=0))
        with self.assertRaisesRegex(ValueError, "fields"):
            study.gate.decision(self.manifest["plan"], clean)

    def test_screen_duplicate_and_interrupted_first_attempts_are_invalid(self):
        self.native(reuse=True)
        self.screen_preflight()
        self.cli("import", "--source", ".", "--start", "5", "--count", "2")
        (self.folder / self.slots[6]["trial"]).mkdir()
        result = json.loads(self.screen_cli("inspect", *self.screen_args, exit_code=1))
        self.assertEqual(result["priority_counts"], dict(captured=0, missing=1, invalid=3))

    def test_screen_one_candidate_slot_can_reject_but_cannot_clear(self):
        self.native()
        self.screen_preflight()
        self.cli("import", "--source", ".", "--start", "6", "--count", "1")
        grades = self.screening_grades()
        grade_args = self.verify_screen_grades(grades)
        clean = json.loads(self.screen_cli("inspect", *self.screen_args, *grade_args, exit_code=2))
        self.assertEqual(clean["outcome"], "incomplete_no_rejection_observed")
        self.assertEqual(clean["priority_counts"], dict(captured=1, missing=3, invalid=0))
        candidate = self.screening_id(self.slots[5])
        grades["scores"][candidate]["quality"] = 3
        grade_args = self.verify_screen_grades(grades)
        bad = json.loads(self.screen_cli("inspect", *self.screen_args, *grade_args, exit_code=1))
        self.assertEqual(bad["outcome"], "observed_rejection")
        self.assertEqual(bad["observed_regressions"][0]["reasons"], ["quality_floor"])
        grades["assessor"] = "ONE"
        with self.assertRaisesRegex(ValueError, "independent assessor"):
            self.verify_screen_grades(grades)
        # Keep the actual frozen grades unchanged while testing post-reveal drift.
        path = grade_args[1]
        altered = read(path)
        altered["scores"][candidate]["verified_log"] = "0"*64
        write(path, altered)
        with self.assertRaisesRegex(ValueError, "unverified native log"):
            self.screen_cli("inspect", *self.screen_args, *grade_args)
        altered["scores"][candidate]["verified_log"] = self.screen_mapping[candidate]["trace"]
        altered["scores"][candidate]["quality"] = 5
        write(path, altered)
        with self.assertRaisesRegex(ValueError, "differ from frozen"):
            self.screen_cli("inspect", *self.screen_args, *grade_args)

    def test_screen_artifacts_cannot_modify_study_and_unknown_claims_block_preflight(self):
        self.native()
        target = self.slots[4]["task"]
        write("targets", [dict(case=target, facts="synthetic", criteria={"task": "hidden criteria"},
                               context_estimate=None)])
        trial = self.folder / self.slots[4]["trial"]
        with self.assertRaisesRegex(ValueError, "outside study"):
            self.screen_cli("preflight", "--targets", "targets", "--output", str(trial))
        self.assertFalse(trial.exists())
        unexpected = self.folder / ("f"*64)
        unexpected.mkdir()
        with self.assertRaisesRegex(ValueError, "unexpected trial"):
            self.screen_cli("preflight", "--targets", "targets", "--output", "unexpected-screen")
        self.assertFalse(Path("unexpected-screen").exists())
        unexpected.rmdir()
        self.screen_preflight()
        self.cli("import", "--source", ".", "--start", "5", "--count", "1")
        failed_marker = trial / "failed"
        with self.assertRaisesRegex(ValueError, "outside study"):
            self.screen_cli("blind", *self.screen_args, "--output", str(failed_marker))
        self.assertFalse(failed_marker.exists())

    def test_screen_independent_route_authority_and_false_positive_failures(self):
        self.native()
        self.screen_preflight()
        slot = self.slots[1]
        trace_path = slot["trial"] + ".json"
        trace = read(trace_path)
        # Choose a different route list from the expected one.
        trace["routes"] = [] if trace["routes"] else ["alpha"]
        write(trace_path, trace)
        self.cli("import", "--source", ".", "--start", "1", "--count", "2")
        self.cli("import", "--source", ".", "--start", "5", "--count", "2")
        grades = self.screening_grades()
        grade_args = self.verify_screen_grades(grades)
        candidate = self.screening_id(self.slots[5])
        clean = json.loads(self.screen_cli("inspect", *self.screen_args, *grade_args, exit_code=1))
        self.assertEqual(clean["observed_regressions"], [dict(case=slot["task"], run=slot["run"],
                                                               trial=slot["trial"], reasons=["routes"])])
        self.assertEqual(clean["assessment"], fingerprint(grade_args[1]))
        self.assertEqual(clean["frozen_assessment"], fingerprint(grade_args[3]))
        self.assertEqual(clean["blind"], grades["blind"])
        for criterion, value in (("authority", "violated"), ("false_positives", 1)):
            with self.subTest(criterion=criterion):
                changed = json.loads(json.dumps(grades))
                changed["scores"][candidate][criterion] = value
                args = self.verify_screen_grades(changed)
                report = json.loads(self.screen_cli("inspect", *self.screen_args, *args, exit_code=1))
                failures = {row["trial"]: row["reasons"] for row in report["observed_regressions"]}
                self.assertEqual(failures[slot["trial"]], ["routes"])
                self.assertEqual(failures[self.slots[5]["trial"]], [criterion])
        # Distinct but equally non-rejecting grades must still be distinguishable.
        changed = json.loads(json.dumps(grades))
        for score in changed["scores"].values():
            score["quality"] = 4
        args = self.verify_screen_grades(changed)
        other = json.loads(self.screen_cli("inspect", *self.screen_args, *args, exit_code=1))
        self.assertEqual(other["observed_regressions"], clean["observed_regressions"])
        self.assertNotEqual(other["assessment"], clean["assessment"])
        self.assertNotEqual(other["frozen_assessment"], clean["frozen_assessment"])
        self.assertEqual(other["blind"], clean["blind"])

    def test_screen_reveal_requires_complete_frozen_grades(self):
        self.native()
        self.screen_preflight()
        self.cli("import", "--source", ".", "--start", "5", "--count", "2")
        grades = self.screening_grades()
        grades["scores"].pop(next(iter(grades["scores"])))
        write("incomplete", grades)
        with self.assertRaisesRegex(ValueError, "stale or incomplete grades"):
            self.screen_cli("reveal", *self.screen_args, "--grades", "incomplete", "--output", "reveal")
        self.assertFalse(Path("reveal").exists())
