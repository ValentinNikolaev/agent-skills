from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import release_push_versions as push  # noqa: E402
import check_release_reproducibility as reproducibility  # noqa: E402


class PushVersionTests(unittest.TestCase):
    def git(self, root: Path, *args: str) -> str:
        return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()

    def commit(self, root: Path, claude: str, codex: str) -> str:
        for platform, version in (("claude", claude), ("codex", codex)):
            path = root / f".{platform}-plugin/plugin.json"
            path.parent.mkdir(exist_ok=True)
            path.write_text(json.dumps({"version": version}), encoding="utf-8")
        self.git(root, "add", ".")
        self.git(root, "commit", "-qm", "fixture")
        return self.git(root, "rev-parse", "HEAD")

    def test_exact_push_range_and_missing_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.git(root, "init", "-q")
            self.git(root, "config", "user.name", "Fixture")
            self.git(root, "config", "user.email", "fixture@example.invalid")
            before = self.commit(root, "1.0.0", "1.0.0")
            event = self.commit(root, "1.1.0", "1.1.0+codex.1")
            later = self.commit(root, "1.2.0", "1.2.0")
            previous_cwd = Path.cwd()
            try:
                import os
                os.chdir(root)
                with self.assertRaisesRegex(ValueError, "Checkout does not match"):
                    push.versions(before, event)
                self.git(root, "checkout", "-q", event)
                self.assertEqual(push.versions(before, event)["claude_current"], "1.1.0")
                self.assertEqual(push.versions(before, event)["codex_previous"], "1.0.0")
                self.assertEqual(push.versions(push.ZERO_SHA, event)["claude_previous"], "none")
                with self.assertRaisesRegex(ValueError, "Missing push base"):
                    push.versions("", event)
                with self.assertRaisesRegex(ValueError, "Unreadable Git"):
                    push.versions("a" * 40, event)
                self.assertEqual(self.git(root, "rev-parse", "HEAD"), event)
                self.assertNotEqual(event, later)
            finally:
                os.chdir(previous_cwd)

    def test_isolated_reproducibility_rejects_changes_without_writing_checkout(self) -> None:
        import os
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.git(root, "init", "-q")
            self.git(root, "config", "user.name", "Fixture")
            self.git(root, "config", "user.email", "fixture@example.invalid")
            scripts = root / "scripts"
            scripts.mkdir()
            (scripts / "generate_skill_wrappers.py").write_text(
                "from pathlib import Path\n"
                "import sys\n"
                "if '--check' not in sys.argv:\n"
                "    Path('generated.txt').write_text('drift')\n",
                encoding="utf-8",
            )
            (root / "generated.txt").write_text("committed", encoding="utf-8")
            self.git(root, "add", ".")
            self.git(root, "commit", "-qm", "fixture")
            event = self.git(root, "rev-parse", "HEAD")
            previous_cwd = Path.cwd()
            try:
                os.chdir(root)
                with self.assertRaisesRegex(ValueError, "Generation changes committed content"):
                    reproducibility.check(event)
                self.assertEqual((root / "generated.txt").read_text(encoding="utf-8"), "committed")
            finally:
                os.chdir(previous_cwd)


if __name__ == "__main__":
    unittest.main()
