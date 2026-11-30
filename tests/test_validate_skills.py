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


if __name__ == "__main__":
    unittest.main()
