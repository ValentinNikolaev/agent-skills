from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HOOK = REPO / "agent-plugins" / "hooks" / "project-tools" / "flow_bootstrap.py"


def usage(i=1, o=1, r=0, w=0):
    return {"input_tokens": i, "output_tokens": o, "cache_read_input_tokens": r, "cache_creation_input_tokens": w}


def prompt(text="a prompt", **extra):
    return {"type": "user", "message": {"content": text}, **extra}


def assistant(mid, use=None, skill=None, **extra):
    content = [{"type": "tool_use", "name": "Skill", "input": {"skill": skill}}] if skill else [{"type": "text", "text": "x"}]
    return {"type": "assistant", "message": {"id": mid, "usage": use or usage(), "content": content}, **extra}


def tool_result():
    return {"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]}}


class SkillReportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def transcript(self, rows, name="t.jsonl"):
        path = self.root / name
        path.write_text("\n".join(r if isinstance(r, str) else json.dumps(r) for r in rows), encoding="utf-8")
        return path

    def report(self, *paths):
        result = subprocess.run([sys.executable, "-I", str(HOOK), "skills", *map(str, paths)],
                                capture_output=True, text=True, encoding="utf-8")
        rows = [line.split(" | ") for line in result.stdout.splitlines() if " | " in line and not line.startswith("skill |")]
        return result, {row[0]: row[1:] for row in rows}

    def test_a_repeated_transcript_path_counts_once(self):
        path = self.transcript([prompt(), assistant("m1", usage(1, 5), skill="example")])
        result, rows = self.report(path, path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[0], "files=1 turns=1 skills=1")
        self.assertEqual(rows["example"], ["1", "1", "0", "0", "1", "0", "0", "5"])

    def test_a_hard_link_to_a_transcript_counts_once(self):
        path = self.transcript([prompt(), assistant("m1", usage(1, 5), skill="example")])
        alias = self.root / "alias.jsonl"
        try:
            os.link(path, alias)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"hard links unavailable: {error}")
        result, rows = self.report(path, alias)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[0], "files=1 turns=1 skills=1")
        self.assertEqual(rows["example"], ["1", "1", "0", "0", "1", "0", "0", "5"])

    def test_two_distinct_transcripts_with_identical_content_both_count(self):
        records = [prompt(), assistant("m1", usage(1, 5), skill="example")]
        first = self.transcript(records, "first.jsonl")
        second = self.transcript(records, "second.jsonl")
        result, rows = self.report(first, second)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines()[0], "files=2 turns=2 skills=1")
        self.assertEqual(rows["example"], ["2", "2", "0", "0", "2", "0", "0", "10"])

    def test_an_unavailable_transcript_reports_an_error_and_keeps_available_totals(self):
        path = self.transcript([prompt(), assistant("m1", usage(1, 5), skill="example")])
        result, rows = self.report(path, self.root / "missing.jsonl")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("missing.jsonl: cannot be read", result.stdout.splitlines())
        self.assertIn("files=1 turns=1 skills=1", result.stdout.splitlines())
        self.assertEqual(rows["example"], ["1", "1", "0", "0", "1", "0", "0", "5"])

    def test_a_tool_call_counts_as_auto_and_takes_the_turn_usage_once_per_message(self):
        path = self.transcript([
            prompt(),
            assistant("m1", usage(2, 10, 100, 5), skill="code-review"),
            assistant("m1", usage(2, 40, 100, 5)),
            tool_result(),
            assistant("m2", usage(3, 7, 200, 0)),
        ])
        result, rows = self.report(path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(rows["code-review"], ["1", "1", "0", "0", "5", "300", "5", "47"])

    def test_a_typed_command_counts_as_user_and_the_next_prompt_starts_a_new_turn(self):
        path = self.transcript([
            prompt("<command-name>/council</command-name>\n<command-args>x</command-args>"),
            {"type": "user", "isMeta": True, "message": {"content": "injected skill body"}},
            assistant("m1", usage(1, 20, 0, 0)),
            prompt("next question"),
            assistant("m2", usage(1, 99, 0, 0)),
        ])
        _, rows = self.report(path)
        self.assertEqual(rows["council"][:3], ["1", "0", "1"])
        self.assertEqual(rows["council"][-1], "20")

    def test_a_background_task_notification_does_not_start_a_new_turn(self):
        notice = {"type": "user", "origin": {"kind": "task-notification"},
                  "message": {"content": "<task-notification>done</task-notification>"}}
        path = self.transcript([prompt(), assistant("m1", usage(1, 5), skill="a"), notice, assistant("m2", usage(1, 7))])
        _, rows = self.report(path)
        self.assertEqual(rows["a"][-1], "12")

    def test_two_skills_in_one_turn_are_marked_shared(self):
        path = self.transcript([prompt(), assistant("m1", usage(1, 5), skill="a"), assistant("m2", usage(1, 5), skill="b")])
        _, rows = self.report(path)
        self.assertEqual(rows["a"][3], "1")
        self.assertEqual(rows["b"][3], "1")
        self.assertEqual(rows["a"][-1], "10")

    def test_subagent_entries_and_broken_lines_are_ignored(self):
        path = self.transcript([prompt(), "not json", assistant("m1", skill="a"),
                                assistant("m2", usage(1, 500), skill="hidden", isSidechain=True)])
        _, rows = self.report(path)
        self.assertEqual(list(rows), ["a"])

    def test_skill_names_are_reduced_to_a_safe_token(self):
        path = self.transcript([prompt(), assistant("m1", skill="x | y\nC:\\Users\\bob\\secret")])
        result, rows = self.report(path)
        self.assertEqual(len(rows), 1)
        name = next(iter(rows))
        self.assertRegex(name, r"^[A-Za-z0-9._:-]+$")
        self.assertNotIn("\n", result.stdout.strip().splitlines()[2])

    def test_the_report_never_prints_prompt_or_reply_text(self):
        path = self.transcript([prompt("SECRET PROMPT"), assistant("m1", skill="a"), {"type": "assistant", "message": {
            "id": "m2", "usage": usage(), "content": [{"type": "text", "text": "SECRET REPLY"}]}}])
        result, _ = self.report(path)
        self.assertNotIn("SECRET", result.stdout + result.stderr)

    def test_a_codex_or_unrecognised_file_fails_loudly(self):
        codex = self.transcript([{"type": "event_msg", "payload": {"type": "token_count"}}], "codex.jsonl")
        result, _ = self.report(codex)
        self.assertEqual(result.returncode, 1)
        self.assertIn("not supported", result.stdout)
        drifted = self.transcript([prompt(), {"type": "assistant", "message": {"id": "m", "content": []}}], "drift.jsonl")
        result, _ = self.report(drifted)
        self.assertEqual(result.returncode, 1)
        self.assertIn("format is not recognised", result.stdout)

    def test_missing_files_and_no_arguments_give_messages_not_tracebacks(self):
        result, _ = self.report(self.root / "absent.jsonl")
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("Traceback", result.stderr)
        helped = subprocess.run([sys.executable, "-I", str(HOOK), "skills"], capture_output=True, text=True)
        self.assertEqual(helped.returncode, 0)
        self.assertIn("usage:", helped.stdout)

    def test_several_files_are_summed_and_a_bad_one_does_not_hide_the_rest(self):
        one = self.transcript([prompt(), assistant("m1", usage(1, 4), skill="a")], "one.jsonl")
        two = self.transcript([prompt(), assistant("m1", usage(1, 6), skill="a")], "two.jsonl")
        result, rows = self.report(one, two, self.root / "absent.jsonl")
        self.assertEqual(rows["a"][0], "2")
        self.assertEqual(rows["a"][-1], "10")
        self.assertEqual(result.returncode, 1)

    def test_odd_field_types_do_not_crash_the_run(self):
        odd = [
            {"type": "assistant", "message": {"id": ["x"], "usage": usage(), "content": []}},
            {"type": "user", "message": "a bare string"},
            {"type": "user", "message": {"content": [{"type": ["x"]}]}},
            {"type": "user", "message": {"content": [{"type": "text", "text": None}]}},
            {"type": "assistant", "message": {"id": {"a": 1}, "usage": usage(), "content": [
                {"type": "tool_use", "name": "Skill", "input": None}, {"type": "tool_use", "name": "Skill",
                                                                       "input": {"skill": 7}}, "text"]}},
        ]
        path = self.transcript([prompt(), assistant("m1", skill="a"), *odd, prompt("<command-name>/z</command-name>")])
        result, rows = self.report(path)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sorted(rows), ["a", "z"])

    def test_unicode_line_separators_inside_json_do_not_drop_entries(self):
        text = "a b c\u0085d"
        path = self.transcript([
            prompt("<command-name>/z</command-name> " + text),
            {"type": "assistant", "message": {"id": "m1", "usage": usage(1, 5), "content": [
                {"type": "text", "text": text}, {"type": "tool_use", "name": "Skill", "input": {"skill": "a"}}]}},
            assistant("m2", usage(1, 5)),
        ])
        _, rows = self.report(path)
        self.assertEqual(rows["a"][-1], "10")
        self.assertEqual(rows["z"][2], "1")

    def test_a_repeated_tool_call_line_counts_once(self):
        line = {"type": "assistant", "message": {"id": "m1", "usage": usage(1, 5), "content": [
            {"type": "tool_use", "id": "toolu_1", "name": "Skill", "input": {"skill": "a"}}]}}
        _, rows = self.report(self.transcript([prompt(), line, line]))
        self.assertEqual(rows["a"][:2], ["1", "1"])

    def test_a_file_without_assistant_entries_is_not_called_a_codex_rollout(self):
        result, _ = self.report(self.transcript([prompt()], "empty.jsonl"))
        self.assertEqual(result.returncode, 1)
        self.assertIn("nothing to report", result.stdout)
        self.assertNotIn("Codex", result.stdout)

    def test_the_output_holds_only_the_header_and_one_row_per_skill(self):
        path = self.transcript([prompt("SECRET"), assistant("m1", skill="a")])
        result, _ = self.report(path)
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), 3, result.stdout)
        self.assertTrue(lines[0].startswith("files=1 turns=1 skills=1"))


if __name__ == "__main__":
    unittest.main()
