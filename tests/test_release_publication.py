from __future__ import annotations

import ast
import json
import hashlib
import os
import re
import subprocess
import tarfile
import sys
import tempfile
import io
import shutil
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import release_publication as publication  # noqa: E402
from validate_skills import imported_modules  # noqa: E402


class FakeProvider:
    def __init__(self, path: Path, manifest: dict):
        self.path = path
        self.manifest = manifest
        self.release = None
        self.tag = None
        self.calls = []
        self.assets = {}

    def gh(self, *_args):
        return []

    def view(self, _tag):
        if self.release is None:
            return None
        result = dict(self.release)
        result["assets"] = [{"name": name} for name in self.assets]
        return result

    def git(self, *_args):
        return self.tag or self.manifest["target"]

    def run(self, args, **_kwargs):
        return mock.Mock(returncode=0 if self.tag else 1, stdout=(self.tag or "").encode())

    def command(self, *args, **_kwargs):
        self.calls.append(args)
        if args[:3] == ("gh", "release", "create"):
            self.release = {"title": args[args.index("--title") + 1],
                            "body": (self.path / "publication-notes.md").read_text(),
                            "draft": True, "target_commitish": self.manifest["target"]}
        elif args[:4] == ("gh", "api", "--method", "POST"):
            self.tag = self.manifest["target"]
        elif args[:3] == ("gh", "release", "upload"):
            path = Path(args[4])
            self.assets[path.name] = path.read_bytes()
        elif args[:3] == ("gh", "release", "download"):
            name = args[5]
            Path(args[7], name).write_bytes(self.assets[name])
        elif args[:3] == ("gh", "release", "edit"):
            if args[4] == "--notes-file":
                self.release["body"] = Path(args[5]).read_text()
            else:
                self.release["draft"] = False
        return b""


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name)
        self.manifest = {"target": "a" * 40, "version": "53.0.0", "title": "v53.0.0: Fixture",
                         "workflow": "automatic", "run": "1", "attempt": "1",
                         "assets": {"agent-plugins-claude-53.0.0.tar.gz": "first",
                                    "agent-plugins-codex-53.0.0.tar.gz": "second"},
                         "notes_sha256": "notes"}
        (self.path / "release-notes.md").write_text("Notes\n")
        for name in self.manifest["assets"]:
            self.make_archive(name, 1)
            self.manifest["assets"][name] = publication.digest(self.path / name)
        body = "Notes\n\n<!-- release-provenance " + json.dumps(self.manifest, sort_keys=True) + " -->\n"
        (self.path / "publication-notes.md").write_text(body)
        self.fake = FakeProvider(self.path, self.manifest)
        for name, value in (("gh", self.fake.gh), ("gh_release", self.fake.view),
                            ("git", self.fake.git), ("command", self.fake.command)):
            patcher = mock.patch.object(publication, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(publication.subprocess, "run", self.fake.run)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(publication, "eligible")
        patcher.start()
        self.addCleanup(patcher.stop)

    def make_archive(self, name, stamp):
        with tarfile.open(self.path / name, "w:gz") as bundle:
            contents = name.encode()
            entry = tarfile.TarInfo("file")
            entry.size = len(contents)
            entry.mtime = stamp
            bundle.addfile(entry, io.BytesIO(contents))

    def test_draft_creation_upload_and_identical_retry(self):
        publication.publish(self.path, self.manifest)
        self.assertFalse(self.fake.release["draft"])
        self.assertEqual(self.fake.release["title"], "v53.0.0: Fixture")
        self.assertEqual(set(self.fake.assets), set(self.manifest["assets"]))
        call_count = len(self.fake.calls)
        publication.publish(self.path, self.manifest)
        self.assertEqual(len(self.fake.calls), call_count + 5)  # verification and final read-back downloads

    def test_another_title_blocks_a_draft_and_a_published_release(self):
        publication.publish(self.path, self.manifest)
        call_count = len(self.fake.calls)
        self.fake.release["title"] = "v53.0.0"
        for draft in (True, False):
            self.fake.release["draft"] = draft
            with self.subTest(draft=draft), self.assertRaisesRegex(ValueError, "title conflicts"):
                publication.publish(self.path, self.manifest)
        self.assertEqual(len(self.fake.calls), call_count)

    def test_read_back_compares_the_title(self):
        def command(*args, **kwargs):
            result = self.fake.command(*args, **kwargs)
            if args[-1] == "--draft=false":
                self.fake.release["title"] = "v53.0.0"
            return result
        with mock.patch.object(publication, "command", command):
            with self.assertRaisesRegex(ValueError, "read-back failed"):
                publication.publish(self.path, self.manifest)

    def test_resume_after_one_upload_from_previous_attempt(self):
        self.fake.release = {"title": self.manifest["title"],
                             "body": (self.path / "publication-notes.md").read_text(),
                             "draft": True, "target_commitish": self.manifest["target"]}
        first = next(iter(self.manifest["assets"]))
        self.fake.assets[first] = (self.path / first).read_bytes()
        for name in self.manifest["assets"]:
            self.make_archive(name, 2)
        retry = dict(self.manifest, run="2", attempt="1")
        retry["assets"] = {name: publication.digest(self.path / name) for name in self.manifest["assets"]}
        publication.publish(self.path, retry)
        self.assertFalse(self.fake.release["draft"])
        self.assertEqual(set(self.fake.assets), set(self.manifest["assets"]))
        publication.publish(self.path, retry)

    def test_conflicting_tag_blocks(self):
        self.fake.tag = "b" * 40
        with self.assertRaisesRegex(ValueError, "Tag points"):
            publication.publish(self.path, self.manifest)

    def test_existing_conflicting_release_with_missing_tag_writes_nothing(self):
        self.fake.release = {"body": "different", "draft": True,
                             "target_commitish": "b" * 40}
        with self.assertRaisesRegex(ValueError, "provenance"):
            publication.publish(self.path, self.manifest)
        self.assertEqual(self.fake.calls, [])

    def test_newer_release_blocks(self):
        self.fake.gh = lambda *_args: [{"tag_name": "v54.0.0"}]
        with mock.patch.object(publication, "gh", self.fake.gh):
            with self.assertRaisesRegex(ValueError, "Newer release"):
                publication.publish(self.path, self.manifest)

    def test_conflicting_asset_blocks(self):
        self.fake.release = {"title": self.manifest["title"],
                             "body": (self.path / "publication-notes.md").read_text(),
                             "draft": True, "target_commitish": self.manifest["target"]}
        first = next(iter(self.manifest["assets"]))
        self.fake.assets[first] = b"wrong"
        with self.assertRaises((ValueError, tarfile.ReadError)):
            publication.publish(self.path, self.manifest)


class EligibilityTests(unittest.TestCase):
    def test_draft_lookup_uses_draft_aware_cli(self):
        response = {"databaseId": 42, "name": "v53.0.0: Fixture", "body": "Notes", "isDraft": True,
                    "targetCommitish": "a" * 40, "assets": []}
        with mock.patch.object(publication.subprocess, "run", return_value=mock.Mock(
            returncode=0, stdout=json.dumps(response).encode())) as runner:
            release = publication.gh_release("v53.0.0")
            self.assertTrue(release["draft"])
            self.assertEqual(release["title"], "v53.0.0: Fixture")
            self.assertEqual(runner.call_args.args[0][:4], ["gh", "release", "view", "v53.0.0"])

    def test_existing_52_3_0_merge_skips_automatic_publication(self):
        manifest = {"target": "a" * 40, "version": "52.3.0", "workflow": "automatic",
                    "before": "b" * 40}
        def fake_git(*args):
            if args[0] == "show":
                return json.dumps({"version": "52.3.0+codex.20261215150458"})
            raise AssertionError(args)
        with mock.patch.object(publication, "gh_release", return_value=None), \
             mock.patch.object(publication, "git", side_effect=fake_git):
            with self.assertRaisesRegex(ValueError, "patch component"):
                publication.eligible(manifest)

    def test_manual_patch_change_skips_but_new_major_is_eligible(self):
        manifest = {"target": "a" * 40, "version": "52.3.1", "workflow": "manual"}
        with mock.patch.object(publication, "gh_release", return_value=None), \
             mock.patch.object(publication, "git", return_value="v52.3.0"), \
             mock.patch.object(publication.subprocess, "run", return_value=mock.Mock(returncode=1)) as runner:
            with self.assertRaisesRegex(ValueError, "patch component"):
                publication.eligible(manifest)
            manifest["version"] = "53.0.0"
            publication.eligible(manifest)
            self.assertEqual(runner.call_count, 2)

    def test_matching_orphan_tag_is_eligible(self):
        manifest = {"target": "a" * 40, "version": "53.0.0", "workflow": "manual"}
        with mock.patch.object(publication, "gh_release", return_value=None), \
             mock.patch.object(publication, "git") as git, \
             mock.patch.object(publication.subprocess, "run", return_value=mock.Mock(
                 returncode=0, stdout=("a" * 40 + "\n").encode())) as runner:
            publication.eligible(manifest)
            runner.assert_called_once_with(
                ["git", "rev-parse", "refs/tags/v53.0.0^{commit}"], capture_output=True)
            git.assert_not_called()

    def test_conflicting_orphan_tag_blocks(self):
        manifest = {"target": "a" * 40, "version": "53.0.0", "workflow": "manual"}
        with mock.patch.object(publication, "gh_release", return_value=None), \
             mock.patch.object(publication, "git") as git, \
             mock.patch.object(publication.subprocess, "run", return_value=mock.Mock(
                 returncode=0, stdout=("b" * 40 + "\n").encode())):
            with self.assertRaisesRegex(ValueError, "Tag points to another revision"):
                publication.eligible(manifest)
            git.assert_not_called()


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / "source"
        self.source.mkdir()
        for platform in ("claude", "codex"):
            (self.source / f".{platform}-plugin").mkdir()
            (self.source / f".{platform}-plugin/plugin.json").write_text(
                json.dumps({"version": "53.0.0"}), encoding="utf-8")
            (self.source / platform).mkdir()
            (self.source / platform / "file.txt").write_text(platform)
        (self.source / "README.md").write_text("Fixture")
        self.prepared = self.root / "prepared"
        publication.package(self.source, self.prepared, "53.0.0")
        (self.prepared / "release-notes.md").write_text("Notes\n")
        self.manifest = {"target": "a" * 40, "version": "53.0.0", "title": "v53.0.0: Fixture",
                         "workflow": "manual",
                         "run": "1", "attempt": "1", "notes_sha256": publication.digest(self.prepared / "release-notes.md"),
                         "assets": {p.name: publication.digest(p) for p in self.prepared.glob("*.tar.gz")}}
        self.write_manifest()

    def write_manifest(self):
        (self.prepared / "release-manifest.json").write_text(json.dumps(self.manifest))

    def verify(self):
        def unpack(_target, destination):
            shutil.copytree(self.source, destination, dirs_exist_ok=True)
        with mock.patch.object(publication, "git", return_value=self.manifest["target"]), \
             mock.patch.object(publication, "command", return_value=b""), \
             mock.patch.object(publication, "unpack_source", side_effect=unpack), \
             mock.patch.object(publication, "render_notes", return_value=("v53.0.0: Fixture", "Notes\n")):
            return publication.verify(self.source, self.prepared, "a" * 40, "1", "1", "manual")

    def test_valid_and_changed_archive_bytes(self):
        self.assertEqual(self.verify()["version"], "53.0.0")
        asset = next(self.prepared.glob("*.tar.gz"))
        asset.write_bytes(asset.read_bytes() + b"tamper")
        with self.assertRaisesRegex(ValueError, "transit"):
            self.verify()

    def test_correlated_asset_hash_and_content_changes_still_fail(self):
        asset = next(self.prepared.glob("*.tar.gz"))
        with tarfile.open(asset, "w:gz") as bundle:
            data = b"wrong"
            entry = tarfile.TarInfo("file")
            entry.size = len(data)
            bundle.addfile(entry, io.BytesIO(data))
        self.manifest["assets"][asset.name] = publication.digest(asset)
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.verify()

    def test_notes_and_provenance_change_fail(self):
        (self.prepared / "release-notes.md").write_text("Wrong\n")
        with self.assertRaisesRegex(ValueError, "notes changed"):
            self.verify()
        (self.prepared / "release-notes.md").write_text("Notes\n")
        self.manifest["target"] = "b" * 40
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "provenance"):
            self.verify()

    def test_title_or_text_that_differs_from_the_committed_note_fails(self):
        notes = self.prepared / "release-notes.md"
        for title, text in (("v53.0.0: Another title", "Notes\n"), ("v53.0.0: Fixture", "Wrong\n")):
            notes.write_text(text)
            self.manifest.update(title=title, notes_sha256=publication.digest(notes))
            self.write_manifest()
            with self.subTest(title=title), self.assertRaisesRegex(ValueError, "trusted generation"):
                self.verify()


class CommittedNoteTests(unittest.TestCase):
    """Prepare and verify a release of a real repository."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name) / "repo"
        self.prepared = Path(temporary.name) / "prepared"
        self.repo.mkdir()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.repo)
        self.git("init", "-q")
        self.commit("1.0.0")
        self.git("tag", "v1.0.0")

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
             "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args], text=True).strip()

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode())

    def commit(self, version, note=None):
        for client in ("claude", "codex"):
            self.write(f".{client}-plugin/plugin.json", json.dumps({"version": version}))
            self.write(f"{client}/file.txt", client)
        self.write("README.md", "Fixture")
        if note is not None:
            self.write(f"docs/releases/v{version}.md", note)
        self.git("add", ".")
        self.git("commit", "-qm", version)
        self.git("update-ref", "refs/remotes/origin/master", "HEAD")
        return self.git("rev-parse", "HEAD")

    def release(self, target):
        publication.prepare(self.repo, self.prepared, target, "1", "1", "manual")
        return publication.verify(self.repo, self.prepared, target, "1", "1", "manual")

    def test_the_note_of_the_target_commit_becomes_title_and_body(self):
        target = self.commit("1.1.0", "# v1.1.0: Shorter answers\n\nWritten text.\n")
        self.write("docs/releases/v1.1.0.md", "# v1.1.0: Not committed\n\nOther text.\n")
        self.assertEqual(self.release(target)["title"], "v1.1.0: Shorter answers")
        self.assertEqual((self.prepared / "release-notes.md").read_text(encoding="utf-8"),
                         "Written text.\n\n[All changes since v1.0.0](https://github.com/ValentinNikolaev/"
                         "agent-skills/compare/v1.0.0...v1.1.0)\n")

    def test_a_missing_or_unusable_note_stops_the_release(self):
        with self.assertRaisesRegex(ValueError, r"docs/releases/v1\.1\.0\.md is missing"):
            self.release(self.commit("1.1.0"))
        with self.assertRaisesRegex(ValueError, "HTML comments"):
            self.release(self.commit("1.2.0", "# v1.2.0: Shorter answers\n\n<!-- hidden -->\n"))
        self.assertFalse((self.prepared / "release-manifest.json").exists())


class WorkflowWiringTests(unittest.TestCase):
    def test_only_shared_publish_jobs_have_write_permission(self):
        root = Path(__file__).resolve().parents[1]
        for name in ("manual-release.yml", "regenerate-skills.yml"):
            workflow = (root / ".github/workflows" / name).read_text(encoding="utf-8")
            self.assertEqual(workflow.count("contents: write"), 1)
            self.assertIn("contents: read", workflow)
            self.assertIn("group: combined-release-publication", workflow)
            self.assertIn("actions/upload-artifact@v4", workflow)
            self.assertIn("actions/download-artifact@v4", workflow)
            self.assertIn("scripts/release_publication.py publish", workflow)
        manual = (root / ".github/workflows/manual-release.yml").read_text(encoding="utf-8")
        self.assertIn("github.ref == 'refs/heads/master'", manual)
        for name in ("manual-release.yml", "regenerate-skills.yml"):
            workflow = (root / ".github/workflows" / name).read_text(encoding="utf-8")
            self.assertRegex(workflow, r"(?m)^ +ref: [0-9a-f]{40}$")
            self.assertIn("preparation_attempt", workflow)

    def test_the_pinned_publisher_has_the_current_scripts(self):
        root = Path(__file__).resolve().parents[1]

        def git(*args):
            return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)

        if git("rev-parse", "HEAD").returncode:
            self.skipTest("needs a Git checkout")
        workflows = "".join((root / ".github/workflows" / name).read_text(encoding="utf-8")
                            for name in ("manual-release.yml", "regenerate-skills.yml"))
        pin, *others = re.findall(r"^ +ref: ([0-9a-f]{40})$", workflows, re.M)
        self.assertEqual(others, [pin], "Both workflows must pin the same commit.")
        guide = "See docs/release-publication-recovery.md."
        self.assertEqual(git("merge-base", "--is-ancestor", pin, "HEAD").returncode, 0,
                         f"The pinned commit {pin} is not in this history. {guide}")
        scripts, pending = set(), {"release_publication"}
        while pending:
            path = root / f"scripts/{pending.pop()}.py"
            if path.is_file() and path not in scripts:
                scripts.add(path)
                pending |= imported_modules(ast.parse(path.read_text(encoding="utf-8")))
        changed = git("diff", "--name-only", pin, "--", *map(str, scripts))
        self.assertEqual((changed.returncode, changed.stdout), (0, ""),
                         f"The publisher still runs the scripts of {pin}. Move the pin. {guide}")


if __name__ == "__main__":
    unittest.main()
