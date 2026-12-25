from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import build_release_notes as release_notes  # noqa: E402

NOTE = "# v1.1.0: Shorter answers\n\nThe `alpha` skill now asks first.\n"


class ParseNoteTests(unittest.TestCase):
    def parse(self, note: str) -> tuple[str, str]:
        return release_notes.parse_note(note.encode("utf-8", "surrogateescape"), "1.1.0")

    def test_the_heading_becomes_the_title_and_the_rest_the_text(self) -> None:
        expected = ("v1.1.0: Shorter answers", "The `alpha` skill now asks first.")
        self.assertEqual(self.parse(NOTE), expected)
        # The validator reads the working copy, which can have Windows line endings.
        self.assertEqual(self.parse("\ufeff" + NOTE.replace("\n", "\r\n")), expected)

    def test_ordinary_markdown_is_accepted(self) -> None:
        text = "- “Café” & <b>\n\n| a | b |\n|---|---|\n\n```text\na -- b\n```"
        self.assertEqual(
            self.parse(f"# v1.1.0: {'x' * 80}\n\n{text}\n"), (f"v1.1.0: {'x' * 80}", text)
        )

    def test_a_note_that_must_not_be_published_is_rejected(self) -> None:
        for problem, note in (
            ("first line", NOTE.replace("v1.1.0", "v1.2.0")),
            ("first line", NOTE.replace("v1.1.0", "1.1.0")),
            ("first line", "# v1.1.0\n\nText.\n"),
            ("first line", "# v1.1.0: \n\nText.\n"),
            ("first line", "\n" + NOTE),
            ("first line", f"# v1.1.0: {'x' * 81}\n\nText.\n"),
            ("no text", "# v1.1.0: Shorter answers\n\n \n"),
            ("longer than", NOTE + "x" * release_notes.MAX_NOTE_BYTES),
            ("HTML comments", NOTE + '<!-- release-provenance {"version": "1.1.0"} -->\n'),
            ("HTML comments", NOTE.replace("answers", "answers -->")),
            ("HTML comments", NOTE + "--!>\n"),
            ("code block", NOTE + "```text\nstill open\n"),
            ("invisible", NOTE + "zero\u200bwidth\n"),
            ("invisible", NOTE + "over\rwritten\n"),
            ("invalid UTF-8", NOTE + "\udcff\n"),
        ):
            with self.subTest(problem=problem, note=ascii(note[:60])):
                with self.assertRaisesRegex(ValueError, f"docs/releases/v1.1.0.md: .*{problem}"):
                    self.parse(note)


class ReleaseBodyTests(unittest.TestCase):
    def body(self, path: str, previous_tag: str | None = "v29.2.0") -> str:
        with (
            mock.patch.object(release_notes, "previous_release_tag", return_value=previous_tag),
            mock.patch.object(release_notes, "changed_files", return_value=[("M", path)]),
        ):
            return release_notes.release_body("Written text.", "30.0.0", "HEAD")

    def test_the_text_gets_a_comparison_link_and_no_file_list(self) -> None:
        self.assertEqual(
            self.body("claude/skills/alpha/SKILL.md"),
            "Written text.\n\n[All changes since v29.2.0](https://github.com/ValentinNikolaev/"
            "agent-skills/compare/v29.2.0...v30.0.0)\n",
        )
        self.assertEqual(self.body("README.md", previous_tag=None), "Written text.\n")

    def test_a_changed_marketplace_layout_adds_the_migration_hint(self) -> None:
        self.assertIn(
            "/agent-skills/blob/v30.0.0/docs/marketplace-migration.md",
            self.body("agent-plugins/marketplace-layout.json"),
        )


class CommittedNotesTests(unittest.TestCase):
    def test_every_note_is_valid_and_discloses_a_skipped_comparison(self) -> None:
        guide = (REPO_ROOT / "scripts/skill-regression.md").read_text(encoding="utf-8")
        section = guide.split("## Releases without a live comparison\n")[1].split("\n## ")[0]
        skipped = re.findall(r"^\| v(\d+\.\d+\.\d+) \|", section, re.M)
        self.assertTrue(skipped)
        versions = {path.stem[1:] for path in (REPO_ROOT / "docs/releases").glob("v*.md")}
        for version in sorted(versions.union(skipped)):
            with self.subTest(version=version):
                note = REPO_ROOT / release_notes.note_path(version)
                _title, text = release_notes.parse_note(note.read_bytes(), version)
                if version in skipped:
                    self.assertIn(
                        "/scripts/skill-regression.md#releases-without-a-live-comparison)", text
                    )


if __name__ == "__main__":
    unittest.main()
