from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import validate_skills  # noqa: E402


class SkillPackageTests(unittest.TestCase):
    def test_canonical_packages_pass_repository_validator(self) -> None:
        errors = validate_skills.validate_repository(REPO_ROOT)
        self.assertEqual(errors, [], "\n".join(errors))

    def test_every_bundled_python_helper_has_a_safe_help_path(self) -> None:
        scripts = sorted(
            (REPO_ROOT / "agent-plugins" / "skills").glob("*/scripts/*.py")
        ) + sorted((REPO_ROOT / "agent-plugins" / "shared").rglob("*.py"))
        self.assertTrue(scripts, "expected at least one bundled helper")
        for script in scripts:
            with self.subTest(script=script.relative_to(REPO_ROOT)):
                result = subprocess.run(
                    [sys.executable, str(script), "--help"],
                    cwd=REPO_ROOT,
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                self.assertEqual(
                    result.returncode,
                    0,
                    f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}",
                )

    def test_memory_validator_has_one_canonical_source(self) -> None:
        shared = (
            REPO_ROOT
            / "agent-plugins"
            / "shared"
            / "memory"
            / "validate_memory.py"
        )
        self.assertTrue(shared.is_file())
        redundant = sorted(
            (REPO_ROOT / "agent-plugins" / "skills").glob(
                "*/scripts/validate_memory.py"
            )
        )
        self.assertEqual(redundant, [])

    def test_code_review_preserves_actionable_coverage_and_cost_gate(self) -> None:
        skill_dir = (
            REPO_ROOT
            / "agent-plugins"
            / "skills"
            / "code-review"
        )
        skill = (skill_dir / "SKILL.md").read_text(encoding="utf-8")

        for required in (
            "Every `partial` or `uncovered` status must map to at least one missing-test item.",
            "Do not report only that coverage is incomplete.",
            "the potential impact on findings, confidence, or merge verdict",
            "Ask one bundled approval question at the very end",
            "Do not run token-, context-, time-, network-, or compute-intensive extensions",
        ):
            with self.subTest(required=required):
                self.assertIn(required, skill)

        self.assertLess(
            skill.index("## Complete the baseline review first"),
            skill.index("## Offer high-cost checks only after the baseline report"),
        )

        for reference in (
            "accessibility-checklist.md",
            "definition-of-done.md",
            "observability-checklist.md",
            "performance-checklist.md",
            "security-checklist.md",
            "testing-patterns.md",
        ):
            with self.subTest(reference=reference):
                self.assertIn(f"references/{reference}", skill)
                self.assertTrue((skill_dir / "references" / reference).is_file())

        upstream_license = skill_dir / "LICENSE.addyosmani-agent-skills"
        self.assertTrue(upstream_license.is_file())
        self.assertIn(
            "Copyright (c) 2025 Addy Osmani",
            upstream_license.read_text(encoding="utf-8"),
        )

    def test_review_checklist_navigation_and_performance_table(self) -> None:
        from generate_skill_wrappers import markdown_prose_rows

        references = REPO_ROOT / "agent-plugins" / "skills" / "code-review" / "references"
        for name in ("performance-checklist.md", "accessibility-checklist.md"):
            with self.subTest(reference=name):
                text = (references / name).read_text(encoding="utf-8")
                visible = list(markdown_prose_rows(text))
                headings = {
                    line[3:].lower().replace(":", "").replace(" ", "-")
                    for _, line in visible if line.startswith("## ")
                }
                targets = {
                    line.split("](#", 1)[1].removesuffix(")")
                    for _, line in visible if line.startswith("- [") and "](#" in line
                }
                self.assertIn("common-anti-patterns", targets)
                self.assertIn("common-anti-patterns", headings)
                self.assertEqual(targets - headings, set(), "TOC target is not a visible heading")
                self.assertNotIn("tokens truncated", text)

        performance = (references / "performance-checklist.md").read_text(encoding="utf-8")
        visible = list(markdown_prose_rows(performance))
        start = next((offset for offset, line in visible if line == "## Common Anti-Patterns"), None)
        self.assertIsNotNone(start, "missing visible anti-pattern section")
        end = next((offset for offset, line in visible if offset > start and line.startswith("## ")), len(performance))
        section = performance[start:end]
        visible_section = dict(markdown_prose_rows(section))
        header = "| Anti-Pattern | Impact | Fix |"
        header_start = next((offset for offset, line in visible_section.items() if line == header), None)
        self.assertIsNotNone(header_start, "missing visible anti-pattern table header")
        table_lines = []
        offset = header_start
        for line in section[header_start:].splitlines(keepends=True):
            row = line.rstrip("\r\n")
            if not row.startswith("|"):
                break
            self.assertEqual(visible_section.get(offset), row, "table row is hidden")
            table_lines.append(row)
            offset += len(line)
        self.assertGreaterEqual(len(table_lines), 2, "truncated anti-pattern table: missing separator")
        self.assertEqual(table_lines[1], "|---|---|---|")
        self.assertTrue(all(row.endswith("|") for row in table_lines), "missing table boundary")
        cells = [row[1:-1].split("|") for row in table_lines[2:]]
        self.assertEqual([row[0].strip() for row in cells], [
            "N+1 queries", "Unbounded queries", "Missing indexes",
            "Layout thrashing", "Unoptimized images", "Large bundles",
            "Blocking main thread", "Memory leaks",
        ])
        for row in cells:
            self.assertEqual(len(row), 3, "anti-pattern row needs three cells")
            self.assertTrue(all(cell.strip() for cell in row), "empty anti-pattern cell")

    def test_frontmatter_rejects_unparsed_top_level_syntax(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            skill_dir = Path(temporary) / "fixture"
            (skill_dir / "agents").mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "---\n"
                "name: fixture\n"
                "description: Use this fixture to prove strict frontmatter parsing.\n"
                "this is not valid yaml\n"
                "---\n\n# Fixture\n",
                encoding="utf-8",
            )
            (skill_dir / "agents" / "openai.yaml").write_text(
                "interface:\n"
                "  display_name: \"Fixture\"\n"
                "  short_description: \"Validate a strict fixture package\"\n"
                "  default_prompt: \"Use $fixture to validate this package.\"\n",
                encoding="utf-8",
            )
            skill = validate_skills.wrappers.read_source_skill(skill_dir)
            errors = validate_skills.validate_skill(skill)
            self.assertTrue(
                any("expected an unindented" in error for error in errors), errors
            )

    def test_openai_fields_must_be_direct_interface_children(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            skill_dir = Path(temporary) / "fixture"
            (skill_dir / "agents").mkdir(parents=True)
            (skill_dir / "SKILL.md").write_text(
                "---\n"
                "name: fixture\n"
                "description: Use this fixture to prove interface field scoping.\n"
                "---\n\n# Fixture\n",
                encoding="utf-8",
            )
            (skill_dir / "agents" / "openai.yaml").write_text(
                "interface:\n"
                "unrelated:\n"
                "  display_name: \"Fixture\"\n"
                "  short_description: \"Validate a scoped fixture package\"\n"
                "  default_prompt: \"Use $fixture to validate this package.\"\n",
                encoding="utf-8",
            )
            skill = validate_skills.wrappers.read_source_skill(skill_dir)
            errors = validate_skills.validate_openai_yaml(skill)
            for key in ("display_name", "short_description", "default_prompt"):
                self.assertTrue(
                    any(f"interface.{key}" in error for error in errors), errors
                )


if __name__ == "__main__":
    unittest.main()
