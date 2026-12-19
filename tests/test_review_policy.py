"""Pin ownership for paths whose review must not be lost."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
OWNER = "@ValentinNikolaev"


def owner_for(path):
    """Resolve the subset of CODEOWNERS syntax used by this repository."""
    owner = None
    for raw in (ROOT / ".github/CODEOWNERS").read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        pattern, *owners = line.split()
        if pattern == "*" or (pattern.endswith("/") and path.startswith(pattern.lstrip("/"))) or path == pattern.lstrip("/"):
            owner = owners
    return owner


class ReviewPolicyTests(unittest.TestCase):
    def test_high_impact_paths_and_policy_own_themselves(self):
        for path in (
            ".github/workflows/regenerate-skills.yml",
            ".github/CODEOWNERS",
            "agent-plugins/skills/code-review/SKILL.md",
            "agent-plugins/skills/monitor-ci/scripts/monitor.py",
            "scripts/generate_skill_wrappers.py",
            "tests/test_generate_skill_wrappers.py",
            "claude/skills/code-review/SKILL.md",
            "codex/skills/code-review/SKILL.md",
            "REVIEW.md",
            "AGENTS.md",
            "docs/v53-v55-implementation-plan.md",
        ):
            with self.subTest(path=path):
                self.assertEqual(owner_for(path), [OWNER])


if __name__ == "__main__":
    unittest.main()
