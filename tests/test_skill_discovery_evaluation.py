"""Offline controls for native discovery planning and grading."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from scripts import evaluate_skill_discovery as discovery


class DiscoveryEvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = discovery.cases()
        cls.owners = discovery.catalog()

    def test_every_fixture_classifies_in_every_profile(self):
        self.assertEqual({"minimal", "marketplace", "mixed"}, set(discovery.PROFILES))
        self.assertEqual({"codex", "claude"}, set(discovery.HOSTS))
        source = json.loads(discovery.FIXTURES.read_text(encoding="utf-8"))
        source_ids = [case["id"] for case in source]
        self.assertEqual(len(source_ids), len(set(source_ids)))
        self.assertEqual(set(source_ids), {case["id"] for case in self.cases})
        self.assertEqual(len(source), len(self.cases))
        self.assertEqual(67, len(self.owners))
        seen = set()
        for case in self.cases:
            seen.add(case["category"])
            for profile in discovery.PROFILES:
                entry = discovery.plan(case, profile, self.owners)
                self.assertEqual(case["expected_skills"], entry["expected"])
                self.assertEqual(64, len(entry["input_hash"]))
                self.assertIn(case["skill"], entry["installed_skills"])
                self.assertEqual(profile == "mixed", "synthetic-a" in entry["installed_skills"])
        self.assertEqual({"direct", "indirect", "negative", "incomplete", "overlap"}, seen)

    def test_missing_ownership_abstention_and_wrong_selection(self):
        installed = ["admin-dashboard-design", "synthetic-a"]
        self.assertEqual("missing-ownership", discovery.grade(["code-review"], [], installed))
        self.assertEqual("correct-abstention", discovery.grade([], [], installed))
        self.assertEqual("wrong-selection", discovery.grade([], ["synthetic-a"], installed))
        self.assertEqual("wrong-selection", discovery.grade(["admin-dashboard-design"], ["synthetic-a"], installed))
        self.assertEqual("unverified", discovery.grade([], [], installed, instrumented=False))

    def test_ordered_and_unordered_multiskill(self):
        installed = ["code-review", "planning-and-task-breakdown"]
        expected = installed[:]
        observed = list(reversed(installed))
        self.assertEqual("pass", discovery.grade(expected, observed, installed))
        self.assertEqual("wrong-selection", discovery.grade(expected, observed, installed, ordered=True))
        self.assertEqual("pass", discovery.grade(expected, expected, installed, ordered=True))

    def test_native_trace_never_infers_from_prose(self):
        claude = [json.dumps({"type": "system", "subtype": "init"}),
                  json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "I used code-review"}]}}),
                  json.dumps({"type": "result"})]
        self.assertEqual(([], False, "no Skill tool invocation or abstention instrumentation"),
                         discovery.parse_trace("claude", claude))
        claude.insert(1, json.dumps({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Skill", "input": {"skill": "agent-plugins:code-review"}}]}}))
        self.assertEqual((["code-review"], True, None), discovery.parse_trace("claude", claude))
        codex = [json.dumps({"type": "thread.started"}),
                 json.dumps({"type": "item.completed", "item": {"type": "agent_message", "text": "Using code-review"}}),
                 json.dumps({"type": "turn.completed"})]
        self.assertFalse(discovery.parse_trace("codex", codex)[1])
        codex.insert(1, json.dumps({"type": "item.completed", "item": {"type": "skill_invocation", "skill": "code-review"}}))
        self.assertEqual(["code-review"], discovery.parse_trace("codex", codex)[0])
        self.assertTrue(discovery.parse_trace("codex", codex)[1])

    def test_isolated_codex_bundle_identity_and_calibration(self):
        case = next(row for row in self.cases if row["id"] == "admin-dashboard-design-operational-queue")
        selection = discovery.plan(case, "minimal", self.owners)
        with tempfile.TemporaryDirectory() as temp:
            bundle = Path(temp) / "bundle"
            manifest = discovery.export_bundle(bundle, case, selection, "codex", "model", "medium", "codex 1.0")
            self.assertTrue((bundle / "workspace/codex-home/skills/admin-dashboard-design/SKILL.md").exists())
            self.assertNotIn("expected", json.dumps(manifest))
            self.assertNotIn("expected", (bundle / "manifest.json").read_text(encoding="utf-8"))
            trace = bundle / "trace.jsonl"
            trace.write_text("\n".join(json.dumps(e) for e in [
                {"type": "thread.started"},
                {"type": "item.completed", "item": {"type": "skill_invocation", "skill": "admin-dashboard-design"}},
                {"type": "turn.completed"}]), encoding="utf-8")
            receipt = {key: manifest[key] for key in ("identity", "host", "host_version", "model", "effort", "profile", "input_hash")}
            receipt.update(trace_hash=discovery.sha(trace), returncode=0, reason=None)
            (bundle / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
            self.assertEqual("unverified", discovery.import_bundle(bundle, case, self.owners, manifest["identity"])["result"])
            calibration = {"host": "codex", "host_version": "codex 1.0",
                           "event_schema": "codex-skill-invocation-v1", "evidence": "isolated pilot trace",
                           "reviewer": "test reviewer", "control_trace_hashes": ["test-positive", "test-negative"]}
            self.assertEqual("pass", discovery.import_bundle(bundle, case, self.owners, manifest["identity"], calibration)["result"])
            with self.assertRaisesRegex(ValueError, "original export identity mismatch"):
                discovery.import_bundle(bundle, case, self.owners, "wrong", calibration)
            with self.assertRaisesRegex(ValueError, "calibration"):
                discovery.import_bundle(bundle, case, self.owners, manifest["identity"],
                                        {**calibration, "host_version": "codex 2.0"})
            (bundle / "receipt.json").write_text(json.dumps({**receipt, "input_hash": "bad"}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "receipt input_hash mismatch"):
                discovery.import_bundle(bundle, case, self.owners, manifest["identity"], calibration)
            (bundle / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
            original = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
            (bundle / "manifest.json").write_text(json.dumps({**original, "plugins": []}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "bundle identity mismatch"):
                discovery.import_bundle(bundle, case, self.owners, manifest["identity"], calibration)
            (bundle / "manifest.json").write_text(json.dumps(original), encoding="utf-8")
            extra = bundle / "workspace/codex-home/skills/unlisted/SKILL.md"
            extra.parent.mkdir()
            extra.write_text("unexpected", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "bundle file set mismatch"):
                discovery.import_bundle(bundle, case, self.owners, manifest["identity"], calibration)
            extra.unlink()
            extra.parent.rmdir()
            (bundle / "prompt.txt").write_text("changed", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "bundle file mismatch"):
                discovery.import_bundle(bundle, case, self.owners, manifest["identity"], calibration)

    def test_isolated_entry_point_passes_only_host_key(self):
        case = self.cases[0]
        selection = discovery.plan(case, "minimal", self.owners)
        with tempfile.TemporaryDirectory() as temp:
            bundle = Path(temp) / "bundle"
            discovery.export_bundle(bundle, case, selection, "codex", "model", "medium", "codex 1.0")
            calls = []
            def fake_run(argv, **kwargs):
                calls.append((argv, kwargs["env"]))
                return subprocess.CompletedProcess(argv, 0, "codex 1.0" if len(calls) == 1 else
                    '{"type":"thread.started"}\n{"type":"turn.completed"}\n', "")
            with mock.patch.object(os, "environ", {**os.environ, "OPENAI_API_KEY": "openai-secret",
                                                  "ANTHROPIC_API_KEY": "anthropic-secret"}), mock.patch.object(
                                                    discovery.subprocess, "run", side_effect=fake_run):
                receipt = discovery.execute_bundle(bundle, 5)
            self.assertEqual(0, receipt["returncode"])
            self.assertEqual("openai-secret", calls[1][1]["OPENAI_API_KEY"])
            self.assertNotIn("ANTHROPIC_API_KEY", calls[1][1])
            self.assertEqual(str(bundle / "workspace"), calls[1][1]["HOME"])

    def test_malformed_native_event_fails_closed(self):
        self.assertEqual("invalid native event schema", discovery.parse_trace("claude", ["null"])[2])
        self.assertEqual("invalid native event schema", discovery.parse_trace("claude", [
            '{"type":"assistant","message":null}'])[2])

    def test_staged_workspace_contains_no_keys(self):
        case = self.cases[0]
        selection = discovery.plan(case, "mixed", self.owners)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            discovery.stage(path, selection, "claude")
            self.assertTrue((path / "plugins/synthetic-a/skills/synthetic-a/SKILL.md").exists())
            self.assertFalse(any(path.rglob("auth.json")))
            self.assertFalse(any(path.rglob("hooks")))
            self.assertNotIn(case["prompt"], "\n".join(p.read_text(encoding="utf-8") for p in
                path.rglob("SKILL.md")))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            discovery.stage(path, selection, "codex")
            self.assertTrue((path / "codex-home/skills/synthetic-b/SKILL.md").exists())

    def test_dry_run_prompt_matrix_and_live_guard(self):
        script = discovery.ROOT / "scripts/evaluate_skill_discovery.py"
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "matrix.json"
            result = subprocess.run([sys.executable, str(script), "--output", str(output)],
                                    capture_output=True, text=True, check=True)
            self.assertEqual("", result.stdout)
            rows = json.loads(output.read_text(encoding="utf-8"))
            source = json.loads(discovery.FIXTURES.read_text(encoding="utf-8"))
            expected = {(case["id"], profile, host) for case in source
                        for profile in discovery.PROFILES for host in discovery.HOSTS}
            actual = [(row["case_id"], row["profile"], row["host"]) for row in rows]
            self.assertEqual(len(expected), len(actual))
            self.assertEqual(expected, set(actual))
            self.assertFalse(any("observation" in row for row in rows))
            guarded = subprocess.run([sys.executable, str(script), "--live", "--case", self.cases[0]["id"]],
                                     capture_output=True, text=True)
            self.assertNotEqual(0, guarded.returncode)
            self.assertIn("explicit model and output path", guarded.stderr)

    def test_codex_fails_closed_before_host_launch(self):
        case = self.cases[0]
        selection = discovery.plan(case, "minimal", self.owners)
        with mock.patch.object(discovery.subprocess, "run") as called:
            result = discovery.run_one(case, selection, "codex", "model", "medium", 5)
        called.assert_not_called()
        self.assertEqual("unverified", result["result"])
        self.assertIn("read confinement", result["unverified_reason"])

    def test_missing_claude_binary_is_unverified(self):
        case = self.cases[0]
        selection = discovery.plan(case, "minimal", self.owners)
        with mock.patch.object(discovery.subprocess, "run", side_effect=FileNotFoundError):
            result = discovery.run_one(case, selection, "claude", "model", "medium", 5)
        self.assertEqual("unverified", result["result"])
        self.assertEqual("FileNotFoundError", result["unverified_reason"])
        self.assertIsNone(result["host_version"])

    def test_completed_paid_cell_survives_interruption(self):
        case = self.cases[0]
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "results.json"
            args = ["discovery", "--live", "--case", case["id"], "--host", "claude",
                    "--profile", "minimal", "--profile", "marketplace", "--model", "model",
                    "--output", str(output)]
            with mock.patch.object(sys, "argv", args), mock.patch.object(
                    discovery, "run_one", side_effect=[{"result": "unverified"}, KeyboardInterrupt]):
                with self.assertRaises(KeyboardInterrupt):
                    discovery.main()
            rows = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(1, len(rows))
            self.assertEqual("unverified", rows[0]["observation"]["result"])


if __name__ == "__main__":
    unittest.main()
