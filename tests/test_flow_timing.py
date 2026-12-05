from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "agent-plugins" / "skills" / "flow-timing" / "scripts" / "flow_log.py"


class FlowLogTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name) / "task"

    def run_log(self, *args):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), str(self.folder), *args],
                              capture_output=True, text=True, encoding="utf-8")

    def lines(self):
        return (self.folder / "timing.log").read_text(encoding="utf-8").splitlines()

    def test_start_and_end_write_the_pipe_format_and_create_the_folder(self):
        started = self.run_log("start", "--session", "a1", "--stage", "review fixes", "--type", "work")
        self.assertEqual(started.returncode, 0, started.stderr)
        ended = self.run_log("end", "--stage", "review fixes")
        self.assertEqual(ended.returncode, 0, ended.stderr)
        first, second = self.lines()
        self.assertRegex(first, r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d \| a1 \| review fixes \| start \| work$")
        self.assertTrue(second.endswith("| a1 | review fixes | end | work"))

    def test_a_time_before_the_epoch_is_skipped_not_fatal(self):
        self.folder.mkdir(parents=True)
        (self.folder / "timing.log").write_text("1969-12-31T23:00:00 | s | st | start | work\n", encoding="utf-8")
        for action in (("summary",), ("open",)):
            result = self.run_log(*action)
            self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(self.run_log("start", "--session", "a", "--stage", "x", "--type", "work").returncode, 0)

    def test_a_leading_tilde_in_the_task_folder_is_expanded(self):
        home = self.folder.parent / "fakehome"
        home.mkdir()
        env = {**__import__("os").environ, "HOME": str(home), "USERPROFILE": str(home)}
        result = subprocess.run([sys.executable, "-I", str(SCRIPT), "~/tl", "start", "--session", "a", "--stage", "x",
                                 "--type", "work"], capture_output=True, text=True, encoding="utf-8", env=env,
                                cwd=self.folder.parent)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((home / "tl" / "timing.log").is_file())
        self.assertFalse((self.folder.parent / "~").exists())

    def test_end_takes_session_and_type_from_start_unless_overridden(self):
        self.run_log("start", "--session", "a1", "--stage", "wait", "--type", "user")
        self.run_log("end", "--stage", "wait", "--type", "blocked")
        self.assertTrue(self.lines()[-1].endswith("| a1 | wait | end | blocked"))

    def test_end_refuses_without_an_open_stage_and_when_ambiguous(self):
        result = self.run_log("end", "--stage", "nothing")
        self.assertEqual(result.returncode, 1)
        self.assertIn("no open stage", result.stdout)
        for session in ("a1", "a2"):
            self.run_log("start", "--session", session, "--stage", "build", "--type", "work")
        ambiguous = self.run_log("end", "--stage", "build")
        self.assertEqual(ambiguous.returncode, 1)
        self.assertIn("name the session", ambiguous.stdout)
        self.assertEqual(self.run_log("end", "--stage", "build", "--session", "a2").returncode, 0)
        self.assertEqual(self.run_log("open").stdout.strip(), "a1 | build | work")

    def test_separator_and_line_breaks_in_names_cannot_split_a_line(self):
        self.run_log("start", "--session", "a1", "--stage", "x | y\nz", "--type", "work")
        (line,) = self.lines()
        self.assertEqual(len(line.split(" | ")), 5)
        self.assertIn("x / y z", line)
        self.assertEqual(self.run_log("end", "--stage", "x | y\nz").returncode, 0)

    def test_invalid_type_and_unknown_command_fail_without_writing(self):
        bad = self.run_log("start", "--session", "a1", "--stage", "s", "--type", "play")
        self.assertNotEqual(bad.returncode, 0)
        self.assertEqual(self.run_log("frobnicate").returncode, 2)
        self.assertFalse((self.folder / "timing.log").exists())

    def test_summary_totals_minutes_and_lists_open_stages(self):
        self.folder.mkdir(parents=True)
        (self.folder / "timing.log").write_text(
            "\n".join([
                "2026-12-05T09:00:00+02:00 | a1 | build | start | work",
                "2026-12-05T09:30:00+02:00 | a1 | build | end | work",
                "2026-12-05T09:30:00+02:00 | a1 | approval | start | user",
                "2026-12-05T09:40:00+02:00 | a1 | approval | end | user",
                "garbage line",
                "not-a-time | a1 | x | start | work",
                "2026-12-05T09:45:00+02:00 | a2 | deploy | start | blocked",
                "",
            ]),
            encoding="utf-8",
        )
        out = self.run_log("summary").stdout
        self.assertIn("'work': 30", out)
        self.assertIn("'user': 10", out)
        self.assertIn("OPEN stages", out)
        self.assertIn("a2  deploy  blocked", out)
        self.assertNotIn("garbage", out)

    def test_summary_without_a_log_does_not_create_the_folder(self):
        result = self.run_log("summary")
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "no timing.log"))
        self.assertFalse(self.folder.exists())

    def test_summary_keeps_elapsed_time_across_an_offset_change(self):
        self.folder.mkdir(parents=True)
        (self.folder / "timing.log").write_text(
            "2026-03-29T01:30:00+02:00 | a1 | night | start | work\n"
            "2026-03-29T03:30:00+03:00 | a1 | night | end | work\n",
            encoding="utf-8",
        )
        self.assertIn("'work': 60", self.run_log("summary").stdout)


    def test_a_repeated_start_closes_newest_first_and_open_agrees_with_summary(self):
        for _ in range(2):
            self.run_log("start", "--session", "a", "--stage", "s", "--type", "work")
        self.assertEqual(len(self.run_log("open").stdout.strip().splitlines()), 2)
        self.assertEqual(self.run_log("end", "--stage", "s").returncode, 0)
        self.assertEqual(len(self.run_log("open").stdout.strip().splitlines()), 1)
        self.assertEqual(self.run_log("end", "--stage", "s", "--session", "a").returncode, 0)
        self.assertEqual(self.run_log("open").stdout.strip(), "")

    def test_the_type_given_to_end_is_the_type_summed(self):
        self.folder.mkdir(parents=True)
        (self.folder / "timing.log").write_text(
            "2026-12-05T09:00:00+02:00 | a1 | w | start | user\n"
            "2026-12-05T09:10:00+02:00 | a1 | w | end | blocked\n",
            encoding="utf-8")
        out = self.run_log("summary").stdout
        self.assertIn("'blocked': 10", out)
        self.assertNotIn("'user'", out)

    def test_open_end_and_summary_read_the_same_lines(self):
        self.folder.mkdir(parents=True)
        (self.folder / "timing.log").write_text(
            "bad | a | w | start | work\n"
            "2026-12-05T09:00:00 | a | w | start | work\n"
            "2026-12-05T09:30:00+02:00 | a | w | end | work\n", encoding="utf-8")
        self.assertEqual(self.run_log("open").stdout.strip(), "")
        out = self.run_log("summary")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("by type", out.stdout)

    def test_help_exits_cleanly(self):
        result = subprocess.run([sys.executable, "-I", str(SCRIPT), "--help"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("Usage", result.stdout)


if __name__ == "__main__":
    unittest.main()
