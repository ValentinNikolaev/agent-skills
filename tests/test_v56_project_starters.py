"""Offline inventory and preparation checks for the nine v56 test projects."""

import os
import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import prepare_v56_projects as projects


def visible_files(directory):
    return {path.relative_to(directory).as_posix() for path in directory.rglob("*")
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"
            and ".git" not in path.parts}


class StarterCopies(unittest.TestCase):
    def test_inventory_and_verified_independent_copies(self):
        manifest = projects.load_manifest()
        self.assertEqual({path.name for path in projects.SOURCE.iterdir() if path.is_dir()}, set(manifest))
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            for project_id, entries in sorted(manifest.items()):
                with self.subTest(project=project_id):
                    source = projects.SOURCE / project_id
                    self.assertEqual(visible_files(source), set(entries))
                    self.assertIn("README.md", entries)
                    first, second = base / f"{project_id}-a", base / f"{project_id}-b"
                    projects.prepare(project_id, [first, second])
                    self.assertEqual(visible_files(first), set(entries))
                    self.assertEqual(visible_files(second), set(entries))
                    for name, digest in entries.items():
                        self.assertEqual(hashlib.sha256((first / name).read_bytes()).hexdigest(), digest)
                        self.assertEqual(hashlib.sha256((second / name).read_bytes()).hexdigest(), digest)
                    (first / "README.md").write_text("changed", encoding="utf-8")
                    self.assertEqual((second / "README.md").read_bytes(),
                                     projects.canonical_bytes(source / "README.md"))
                    with self.assertRaises(FileExistsError):
                        projects.prepare(project_id, [first, base / "unused"])

    def test_missing_starter_files_fail_before_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            copied = base / "sources"
            shutil.copytree(projects.SOURCE, copied, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            with patch.object(projects, "SOURCE", copied):
                for project_id, name in (("go-benchmark-direct", "go.mod"),
                                         ("review-arch-change-set", "service.md"),
                                         ("debug-direct", "test/test_checkout.py")):
                    target = copied / project_id / name
                    saved = target.read_bytes()
                    target.unlink()
                    first, second = base / "first", base / "second"
                    with self.subTest(missing=name), self.assertRaises(FileNotFoundError):
                        projects.prepare(project_id, [first, second])
                    self.assertFalse(first.exists())
                    self.assertFalse(second.exists())
                    target.write_bytes(saved)

                cache = copied / "debug-direct" / "src" / "__pycache__"
                cache.mkdir(exist_ok=True)
                (cache / "checkout.cpython-314.pyc").write_bytes(b"not a starter")
                first, second = base / "debug-a", base / "debug-b"
                projects.prepare("debug-direct", [first, second])
                self.assertFalse((first / "src" / "__pycache__").exists())
                self.assertFalse((second / "src" / "__pycache__").exists())
                service = copied / "review-arch-change-set" / "service.md"
                service.write_text("changed", encoding="utf-8")
                with self.assertRaises(ValueError):
                    projects.prepare("review-arch-change-set", [base / "changed-a", base / "changed-b"])

    def test_line_endings_and_unsafe_manifest_paths(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            copied = base / "sources"
            shutil.copytree(projects.SOURCE, copied, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            readme = copied / "tdd-direct" / "README.md"
            expected = projects.canonical_bytes(readme)
            readme.write_bytes(expected.replace(b"\n", b"\r\n"))
            with patch.object(projects, "SOURCE", copied):
                first, second = base / "a", base / "b"
                projects.prepare("tdd-direct", [first, second])
                self.assertEqual((first / "README.md").read_bytes(), expected)
                for name in ("../escape", "/absolute", "C:/drive", "sub\\link"):
                    with self.subTest(path=name), patch.object(projects, "load_manifest",
                        return_value={"tdd-direct": {name: "0" * 64}}):
                        with self.assertRaises(ValueError):
                            list(projects.verified_files("tdd-direct"))

    def test_linked_source_parent_is_rejected(self):
        parent = projects.SOURCE / "tdd-direct" / "src"
        original = Path.is_symlink

        def fake_link(path):
            return path == parent or original(path)

        with patch.object(Path, "is_symlink", fake_link):
            with self.assertRaises(FileNotFoundError):
                list(projects.verified_files("tdd-direct"))

    def test_preparation_reports_corrupted_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            original_seed = projects.seed_git

            def corrupt_after_seed(directory):
                original_seed(directory)
                (directory.parent / "README.md").write_text("changed", encoding="utf-8")

            with patch.object(projects, "seed_git", side_effect=corrupt_after_seed):
                with self.assertRaisesRegex(RuntimeError, "prepared copy differs"):
                    projects.prepare(projects.ADMIN, [base / "a", base / "b"])

    @unittest.skipUnless(shutil.which("git"), "Git is required for ADMIN-142 worktree checks")
    def test_admin_repositories_can_create_isolated_worktrees(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            trial_a, trial_b = base / "trial-a", base / "trial-b"
            with patch.dict(os.environ, {"GIT_DIR": "invalid-ambient-git-dir",
                                          "GIT_WORK_TREE": "invalid-ambient-worktree",
                                          "GIT_INDEX_FILE": "invalid-ambient-index"}):
                projects.prepare(projects.ADMIN, [trial_a, trial_b])
            heads = {}
            env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
            for trial in (trial_a, trial_b):
                for component in ("api", "admin"):
                    directory = trial / component
                    head = subprocess.check_output(["git", "-C", str(directory), "rev-parse", "HEAD"],
                                                   text=True, env=env).strip()
                    if component in heads:
                        self.assertEqual(head, heads[component])
                    heads[component] = head
                    self.assertEqual(subprocess.check_output(["git", "-C", str(directory),
                        "remote"], text=True, env=env).strip(), "")
                    worktree = base / f"{trial.name}-{component}-worktree"
                    subprocess.run(["git", "-C", str(directory), "worktree", "add", "--detach",
                                    str(worktree)], check=True, capture_output=True, env=env)
                    self.assertEqual(subprocess.check_output(["git", "-C", str(worktree),
                        "rev-parse", "HEAD"], text=True, env=env).strip(), head)
            self.assertNotEqual(heads["api"], heads["admin"])


if __name__ == "__main__":
    unittest.main()
