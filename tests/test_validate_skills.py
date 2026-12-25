from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import generate_skill_wrappers as generator  # noqa: E402
import validate_skills as validator  # noqa: E402


def make_skill(root: Path, words: int, lines: int = 1) -> generator.SourceSkill:
    directory = root / "alpha"
    (directory / "agents").mkdir(parents=True)
    (directory / "SKILL.md").write_text(
        "---\nname: alpha\ndescription: Fixture skill used to test the body size checks.\n---\n\n"
        + "\n".join(" ".join(["word"] * (words // lines)) for _ in range(lines))
        + "\n",
        encoding="utf-8",
    )
    (directory / "agents" / "openai.yaml").write_text(
        "interface:\n"
        '  display_name: "Alpha"\n'
        '  short_description: "Fixture skill for size tests"\n'
        '  default_prompt: "Use $alpha now."\n',
        encoding="utf-8",
    )
    return generator.read_source_skill(directory)


class BodySizeCeilingTests(unittest.TestCase):
    def errors_for(self, words: int, ceiling: int, lines: int = 1) -> list[str]:
        with tempfile.TemporaryDirectory() as temporary:
            skill = make_skill(Path(temporary), words, lines)
            with mock.patch.object(validator, "MAX_SKILL_BODY_WORDS", ceiling):
                return validator.validate_skill(skill)

    def test_body_at_the_ceiling_passes(self) -> None:
        self.assertEqual(self.errors_for(words=100, ceiling=100), [])

    def test_body_over_the_ceiling_fails_even_with_few_long_lines(self) -> None:
        errors = self.errors_for(words=101, ceiling=100, lines=1)
        self.assertEqual(len(errors), 1)
        self.assertIn("alpha/SKILL.md: body has 101 words", errors[0])
        self.assertIn("100-word ceiling", errors[0])

    def test_line_cap_still_applies_independently(self) -> None:
        errors = self.errors_for(words=600, ceiling=10_000, lines=600)
        self.assertEqual(len(errors), 1)
        self.assertIn("500-line guidance", errors[0])

    def test_stop_slop_is_not_required_and_not_canonical(self) -> None:
        self.assertFalse((REPO_ROOT / "agent-plugins" / "skills" / "stop-slop").exists())
        text = (REPO_ROOT / "scripts" / "validate_skills.py").read_text(encoding="utf-8")
        self.assertNotIn("stop-slop", text)


class RoutingBudgetTests(unittest.TestCase):
    def test_thematic_marketplace_requires_an_ownership_map(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            index = root / ".claude-plugin/marketplace.json"
            index.parent.mkdir()
            index.write_text(
                json.dumps({"plugins": [{"name": "agent-plugins", "source": "./plugins/agent-plugins"}]}),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(generator.GenerationError, "marketplace-layout.json"):
                validator.routing_chars_by_plugin(root, [make_skill(root, 1)])

    def test_ci_exit_code_at_and_above_one_plugins_limit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            shutil.copytree(REPO_ROOT / "agent-plugins", root / "agent-plugins")
            fixtures = root / "tests/fixtures"
            fixtures.mkdir(parents=True)
            shutil.copy(REPO_ROOT / "tests/fixtures/activation_cases.json", fixtures)
            shutil.copy(REPO_ROOT / "THIRD_PARTY_NOTICES.md", root)
            layout_path = root / "agent-plugins/marketplace-layout.json"
            layout = json.loads(layout_path.read_text(encoding="utf-8"))
            names = layout["development"]["skills"]
            per_skill, extra = divmod(10_000, len(names))
            for index, name in enumerate(names):
                path = root / "agent-plugins/skills" / name / "SKILL.md"
                body = generator.read_source_skill(path.parent).body
                size = per_skill + int(index < extra) - len(name)
                path.write_text(
                    f"---\nname: {name}\ndescription: {'é' * size}\n---\n{body}", encoding="utf-8"
                )

            def validate() -> subprocess.CompletedProcess[str]:
                return subprocess.run(
                    [sys.executable, str(REPO_ROOT / "scripts/validate_skills.py"),
                     "--repo-root", str(root)],
                    capture_output=True, text=True,
                )

            # Development alone is at 10,000; all the other plugins add to the total.
            result = validate()
            self.assertEqual(result.returncode, 0, result.stderr)

            path = root / "agent-plugins/skills" / names[0] / "SKILL.md"
            text = path.read_text(encoding="utf-8").replace("description: ", "description: x", 1)
            path.write_text(text, encoding="utf-8")
            result = validate()
            self.assertEqual(result.returncode, 1)
            self.assertIn("development: 10,001 routing characters", result.stderr)
            self.assertIn("1 error(s)", result.stderr)


class ReleaseNoteTests(unittest.TestCase):
    def errors(self, version: str, **notes: str) -> list[str]:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for platform in ("claude", "codex"):
                manifest = root / f".{platform}-plugin/plugin.json"
                manifest.parent.mkdir()
                manifest.write_text(
                    json.dumps({"version": f"{version}+{platform}.20261225000000"}), encoding="utf-8"
                )
            (root / "docs/releases").mkdir(parents=True)
            for tag, heading in {"v56.7.0": "v56.7.0: Earlier release", **notes}.items():
                (root / f"docs/releases/{tag}.md").write_text(f"# {heading}\n\nText.\n", encoding="utf-8")
            return validator.validate_release_note(root)

    def test_a_new_major_or_minor_needs_its_note(self) -> None:
        for version in ("57.0.0", "56.8.0", "57.0.1"):
            with self.subTest(version=version):
                [error] = self.errors(version)
                self.assertIn(f"docs/releases/v{version}.md: this version will be published", error)
                self.assertEqual(self.errors(version, **{f"v{version}": f"v{version}: Headline"}), [])

    def test_a_patch_is_not_published_and_needs_no_note(self) -> None:
        self.assertEqual(self.errors("56.7.0"), [])
        self.assertEqual(self.errors("56.7.1"), [])

    def test_a_note_under_the_wrong_name_or_heading_fails(self) -> None:
        [error] = self.errors("57.0.0", **{"v57.0.1": "v57.0.1: Headline"})
        self.assertIn("docs/releases/v57.0.0.md: this version will be published", error)
        [error] = self.errors("57.0.0", **{"v57.0.0": "v56.7.0: Copied heading"})
        self.assertIn("docs/releases/v57.0.0.md: the first line must be", error)

    def test_the_repository_check_includes_the_note(self) -> None:
        with (
            mock.patch.object(validator, "validate_skill", return_value=[]),
            mock.patch.object(validator, "scan_local_paths", return_value=[]),
            mock.patch.object(validator, "note_path", return_value="docs/releases/none.md"),
        ):
            [error] = validator.validate_repository(REPO_ROOT)
        self.assertIn("docs/releases/none.md: this version will be published", error)


class LocalPathScanTests(unittest.TestCase):
    def scan(self, text: str, denylist: tuple[str, ...] = ()) -> list[str]:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "skills"
            (root / "alpha").mkdir(parents=True)
            (root / "alpha" / "SKILL.md").write_text(text, encoding="utf-8")
            return validator.scan_local_paths(root, denylist)

    def test_flags_drive_home_and_host_directories(self) -> None:
        for sample, label in (
            ("open C:\\work\\repo", "drive-letter"),
            ("see D:/data/file", "drive-letter"),
            ("at /Users/anna/project/x", "Unix home"),
            ("at /home/bob/x", "Unix home"),
            ("copy to ~/.claude/skills", "host configuration"),
            ("C:\\Users\\anna\\x", "Windows user directory"),
        ):
            with self.subTest(sample=sample):
                errors = self.scan(sample)
                self.assertTrue(any(label in error for error in errors), errors)

    def test_ordinary_text_urls_and_regexes_pass(self) -> None:
        for sample in (
            "see https://example.com/a/b and http://x.y/z",
            "pattern (?<![\\w:/\\\\]) matches paths",
            "run python \"<skill-dir>/scripts/tool.py\"",
            "the /users/{id}/orders route",
        ):
            with self.subTest(sample=sample):
                self.assertEqual(self.scan(sample), [])

    def test_marker_allows_an_intentional_example(self) -> None:
        self.assertEqual(self.scan("example C:\\work\\repo local-path-ok"), [])

    def test_private_denylist_terms_match_case_insensitively(self) -> None:
        errors = self.scan("Mentions the Secret-Repo name", denylist=("secret-repo",))
        self.assertEqual(len(errors), 1)
        self.assertIn("private denylist", errors[0])
        self.assertNotIn("secret-repo", errors[0].lower().replace("private denylist term matched", ""))

    def test_denylist_file_reading(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "deny.txt"
            path.write_text("# comment\n\nAlpha-Co\n  Beta  \n", encoding="utf-8")
            terms, errors = validator.read_private_denylist(str(path))
            self.assertEqual((terms, errors), (["alpha-co", "beta"], []))
            self.assertEqual(validator.read_private_denylist(None), ([], []))
            _, errors = validator.read_private_denylist(str(Path(temporary) / "missing.txt"))
            self.assertEqual(len(errors), 1)

    def test_repository_sources_are_clean(self) -> None:
        self.assertEqual(validator.scan_local_paths(REPO_ROOT / "agent-plugins" / "skills"), [])
        self.assertEqual(validator.scan_local_paths(REPO_ROOT / "agent-plugins" / "shared"), [])


class PluginOwnershipTests(unittest.TestCase):
    def build(self, text: str, same_plugin: bool = False) -> list[str]:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            skills_root = root / "agent-plugins" / "skills"
            for name in ("alpha", "beta"):
                directory = skills_root / name
                (directory / "agents").mkdir(parents=True)
                body = text if name == "alpha" else "No dependency here."
                (directory / "SKILL.md").write_text(
                    f"---\nname: {name}\ndescription: Fixture skill number {name} for ownership checks.\n---\n\n{body}\n",
                    encoding="utf-8",
                )
            layout = {"one": {"description": "One", "skills": ["alpha"]},
                      "two": {"description": "Two", "skills": ["beta"]}}
            if same_plugin:
                layout = {"one": {"description": "One", "skills": ["alpha", "beta"]}}
            (root / "agent-plugins" / "marketplace-layout.json").write_text(json.dumps(layout), encoding="utf-8")
            skills = generator.discover_skills(skills_root, [])
            return validator.validate_plugin_ownership(root, skills)

    def test_script_of_another_plugin_is_rejected(self) -> None:
        for text in (
            'Run python "<beta-dir>/scripts/tool.py" first.',
            "Use skills/beta/scripts/tool.py directly.",
            "Call beta/scripts/tool.py from here.",
        ):
            with self.subTest(text=text):
                errors = self.build(text)
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("alpha/SKILL.md: references a script of beta", errors[0])

    def test_own_scripts_and_same_plugin_references_pass(self) -> None:
        self.assertEqual(self.build('Run python "<skill-dir>/scripts/tool.py".'), [])
        self.assertEqual(self.build('Run python "<beta-dir>/scripts/tool.py".', same_plugin=True), [])
        self.assertEqual(self.build("A beta-like word and betascripts/x are fine."), [])

    def test_repository_has_no_cross_plugin_script_references(self) -> None:
        source_root = REPO_ROOT / "agent-plugins" / "skills"
        skills = generator.discover_skills(source_root, [])
        self.assertEqual(validator.validate_plugin_ownership(REPO_ROOT, skills), [])


if __name__ == "__main__":
    unittest.main()
