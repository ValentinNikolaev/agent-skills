"""Independent offline diagnostic cases, including evidence from interrupted runs."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from docs.experiments import subscription_diagnostics as diag


class AttemptDiagnostics(unittest.TestCase):
    def setUp(self):
        binding = dict(id="r", session="s", policy="p", client="codex")
        self.pre = dict(binding, time=1, observation="watch", startup_origins={"client": [1]})
        usage = dict(inputTokens=10, cachedInputTokens=2, outputTokens=3, totalTokens=13)
        event = dict(method="thread/tokenUsage/updated", params=dict(tokenUsage=dict(last=usage, total=usage)))
        item = dict(type="commandExecution", startedAtMs=3001, completedAtMs=3002, durationMs=0)
        self.trace = dict(binding, start=2, end=4, status="completed", after="watch", events=[event],
                          reads=["begin", "private:name", "end"], turns=dict(data=[dict(items=[item])]),
                          origin_capture=dict(complete=True),
                          origins=dict(client=[1], calls=[dict(kind="tool", name="private:name", at="2.994113")]))

    def test_zero_duration_crossing_tick_is_visible_alongside_other_errors(self):
        self.trace.update(id="other", events=[], after="wrong")
        report = diag.Report()
        diag.attempt(report, "attempt.1", self.pre, self.trace)
        self.assertEqual(set(report.issues), {("failed", name) for name in
                         ["source.window", "binding.id", "codex.usage", "watch.selftest"]})

    def test_collapsed_clock_cannot_hide_opener_outside_turn(self):
        self.trace["turns"]["data"][0]["items"][0]["completedAtMs"] = 3001
        self.assertIsNone(diag.opener_window(self.trace))
        self.trace["origins"]["calls"][0]["at"] = "1.990"
        self.assertFalse(diag.opener_window(self.trace))

    def test_opposite_codex_counter_errors_do_not_cancel(self):
        def row(count, total):
            return dict(method="thread/tokenUsage/updated", params=dict(tokenUsage=dict(
                last=dict(inputTokens=10, cachedInputTokens=2, outputTokens=3, totalTokens=count),
                total=total)))

        one = dict(inputTokens=10, cachedInputTokens=2, outputTokens=3, totalTokens=12)
        two = dict(inputTokens=20, cachedInputTokens=4, outputTokens=6, totalTokens=26)
        self.assertFalse(diag.codex_usage([row(12, one), row(14, two)]))
        usage = self.trace["events"][0]["params"]["tokenUsage"]
        usage["last"]["cachedInputTokens"] = 1
        usage["total"] = dict(usage["last"], cachedInputTokens=True)
        self.assertFalse(diag.codex_usage(self.trace["events"]))

    def test_claude_zero_message_and_boolean_total_are_invalid(self):
        zero = dict(input_tokens=0, cache_creation_input_tokens=0, cache_read_input_tokens=0)
        msg = dict(type="assistant", message=dict(id="id", usage=zero))
        result = dict(type="result", usage=zero)
        self.assertFalse(diag.claude_usage([msg, result]))
        msg["message"]["usage"] = dict(zero, input_tokens=1)
        result["usage"] = dict(zero, input_tokens=True)
        self.assertFalse(diag.claude_usage([msg, result]))

    def test_argument_errors_omit_paths(self):
        stream = io.StringIO()
        with redirect_stderr(stream), self.assertRaises(SystemExit) as exc:
            diag.main(["--attempt", "pre", "trace", "/private/study.json"])
        self.assertEqual(exc.exception.code, 2)
        self.assertNotIn("/private", stream.getvalue())

    def test_incomplete_capture_blocks_dependent_checks(self):
        self.trace.pop("origins")
        self.trace["origin_capture"]["complete"] = False
        report = diag.Report()
        diag.attempt(report, "attempt.1", self.pre, self.trace)
        self.assertIn(("failed", "source.complete"), report.issues)
        self.assertIn(("blocked", "source.window"), report.issues)

    def test_multiple_commands_require_manual_assignment(self):
        self.trace["turns"]["data"][0]["items"] *= 2
        report = diag.Report()
        diag.attempt(report, "attempt.1", self.pre, self.trace)
        self.assertEqual(report.issues, {("manual", "source.window"): ["attempt.1"]})

    def test_claude_counts_each_message_once(self):
        usage = dict(input_tokens=2, cache_creation_input_tokens=1, cache_read_input_tokens=3)
        message = dict(type="assistant", message=dict(id="same", usage=usage))
        result = dict(type="result", subtype="success", usage=usage)
        self.assertTrue(diag.claude_usage([message, message, result]))
        different = dict(type="assistant", message=dict(id="same", usage=dict(usage, input_tokens=3)))
        self.assertFalse(diag.claude_usage([message, different, result]))

    def test_cli_continues_after_corrupt_input_without_leaking_or_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = [b'{"private":1,"private":2}', json.dumps(self.pre).encode(), json.dumps(self.trace).encode()]
            files = [root / f"private-{i}" for i in range(len(data))]
            for path, content in zip(files, data):
                path.write_bytes(content)
            bad, pre, trace = map(str, files)
            stream = io.StringIO()
            with redirect_stdout(stream), patch("subprocess.Popen", side_effect=AssertionError):
                code = diag.main(["--study", bad, bad, "--attempt", pre, bad, "--attempt", pre, trace])
            self.assertEqual(code, 1)
            self.assertNotIn("private", stream.getvalue())
            issues = json.loads(stream.getvalue())["issues"]
            self.assertTrue(any(x["check"] == "trace" for x in issues))
            self.assertTrue(any(x["check"] == "source.window" and "attempt.2" in x["locations"] for x in issues))
            self.assertEqual([path.read_bytes() for path in files], data)
            self.assertEqual(set(root.iterdir()), set(files))
