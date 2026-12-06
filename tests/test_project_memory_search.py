import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SEARCH = REPO_ROOT / "project-memory" / "search.py"
VALIDATOR = REPO_ROOT / "agent-plugins" / "shared" / "memory" / "validate_memory.py"


class ProjectMemorySearchTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.notes = Path(scratch.name) / "notes"
        self.notes.mkdir()
        index = ["# Test memory", ""]
        for name, description in (
            ("replay-log-integrity", "Verify exact replay log bytes."),
            ("session-end-telemetry", "Check the timeout for session telemetry."),
        ):
            filename = f"{name}.md"
            (self.notes / filename).write_text(
                f"---\nmemory_contract: 1\nname: {name}\ndescription: {description}\n"
                "type: project\nrelated: []\nprovenance:\n"
                "  - kind: repository\n    locator: .\n    retrieved_at: 2026-12-06\n"
                "    revision: fixture\nlast_updated: 2026-12-06\nlast_reviewed: 2026-12-06\n---\n\n"
                f"{description}\n",
                encoding="utf-8",
            )
            index.append(f"- [{filename}]({filename}) — project — {description}")
        (self.notes / "MEMORY.md").write_text("\n".join(index) + "\n", encoding="utf-8")
        (self.notes / "search-ru.json").write_text(json.dumps({
            "replay-log-integrity.md": ["окончан", "строк"],
            "session-end-telemetry.md": ["таймаут", "телеметр"],
        }), encoding="utf-8")

    def run_search(self, query, method="metadata"):
        return subprocess.run(
            [sys.executable, "-I", "-B", str(SEARCH), "--root", str(self.notes),
             "--method", method, "--", query],
            capture_output=True, encoding="utf-8", check=False,
        )

    def assert_files(self, query, expected, method="metadata"):
        result = self.run_search(query, method)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([item["file"] for item in json.loads(result.stdout)["results"]], expected)

    def assert_valid_store(self):
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(VALIDATOR), str(self.notes), "--format", "json"],
            capture_output=True, encoding="utf-8", check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def retire_telemetry_note(self):
        (self.notes / "session-end-telemetry.md").unlink()
        index = self.notes / "MEMORY.md"
        lines = index.read_text(encoding="utf-8").splitlines(keepends=True)
        index.write_text("".join(line for line in lines if "[session-end-telemetry.md]" not in line),
                         encoding="utf-8")

    def test_quoted_frontmatter_preserves_search(self):
        note = self.notes / "session-end-telemetry.md"
        original = note.read_text(encoding="utf-8")
        description = next(line for line in original.splitlines() if line.startswith("description:"))
        for name, new_description in (
            (r'"session\u002dend-telemetry"', r'"polymer\u0020gasket"'),
            ("'session-end-telemetry'", "'polymer technician''s gasket'"),
        ):
            with self.subTest(name=name):
                updated = original.replace("name: session-end-telemetry", f"name: {name}")
                note.write_text(updated.replace(description, f"description: {new_description}"), encoding="utf-8")
                self.assert_valid_store()
                self.assert_files("replay log", ["replay-log-integrity.md"])
                self.assert_files("polymer gasket", ["session-end-telemetry.md"])

    def test_orphan_alias_preserves_search_for_an_active_note(self):
        self.retire_telemetry_note()
        self.assert_valid_store()
        for method in ("metadata", "bm25"):
            with self.subTest(method=method):
                self.assert_files("окончания строк", ["replay-log-integrity.md"], method)
                self.assert_files("таймаут телеметрии", [], method)

    def test_orphan_prefix_cannot_override_an_active_prefix(self):
        self.retire_telemetry_note()
        sidecar = self.notes / "search-ru.json"
        aliases = json.loads(sidecar.read_text(encoding="utf-8"))
        aliases["session-end-telemetry.md"] = ["окончания", "строки"]
        sidecar.write_text(json.dumps(aliases), encoding="utf-8")
        self.assert_files("окончания строки", ["replay-log-integrity.md"])

    def test_invalid_alias_for_an_active_note_is_reported(self):
        sidecar = self.notes / "search-ru.json"
        sidecar.write_text(json.dumps({"replay-log-integrity.md": ["not-cyrillic"]}), encoding="utf-8")
        result = self.run_search("окончания строк")
        self.assertEqual(result.returncode, 2)
        self.assertIn("invalid Russian prefixes for replay-log-integrity.md", result.stderr)

    def test_malformed_alias_key_is_not_treated_as_a_retired_note(self):
        sidecar = self.notes / "search-ru.json"
        for filename in ("replay-log-integrity.md ", "../replay-log-integrity.md", "replay_log_integrity.md"):
            sidecar.write_text(json.dumps({filename: ["окончан", "строк"]}), encoding="utf-8")
            for method in ("metadata", "bm25"):
                with self.subTest(filename=filename, method=method):
                    result = self.run_search("окончания строк", method)
                    self.assertEqual(result.returncode, 2, result.stdout)
                    self.assertIn(f"search-ru.json: invalid note filename {filename!r}", result.stderr)
