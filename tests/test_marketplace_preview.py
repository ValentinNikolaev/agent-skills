from __future__ import annotations

import json
import re
import sys
import tempfile
import tarfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import generate_skill_wrappers as wrappers
import thematic_marketplace as preview
import package_marketplace


def local_destinations(path):
    for line in wrappers.markdown_prose_lines(path.read_text(encoding="utf-8-sig")):
        for match in wrappers.MARKDOWN_LINK_RE.finditer(line):
            target = wrappers.normalize_link_target(match[1])
            if not target or target.startswith(("#", "/", "$")) or re.match(r"[a-z][a-z0-9+.-]*:", target, re.I):
                continue
            filename, _, anchor = target.partition("#")
            yield (path.parent / filename).resolve(), anchor


class MarketplacePreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.output = Path(temp.name) / "marketplace"
        cls.layout = preview.build(REPO, cls.output)

    def test_clients_agree_on_public_skills_and_namespaces(self):
        names = set()
        for index in (".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json"):
            catalog = json.loads((self.output / index).read_text(encoding="utf-8"))
            self.assertEqual(catalog["name"], wrappers.MARKETPLACE_NAME)
            self.assertEqual({entry["name"] for entry in catalog["plugins"]}, self.layout.keys())
            for entry in catalog["plugins"]:
                source = entry["source"]
                location = self.output / (source if isinstance(source, str) else source["path"])
                client = "claude" if index.startswith(".claude") else "codex"
                manifest = json.loads((location / f".{client}-plugin/plugin.json").read_text(encoding="utf-8"))
                self.assertEqual(entry["name"], manifest["name"])
                discovery = location / manifest["skills"]
                actual = {p.parent.name for p in discovery.rglob("SKILL.md")}
                self.assertEqual(actual, set(self.layout[entry["name"]]["skills"]))
                names.update((entry["name"], skill) for skill in actual)
        self.assertIn(("agent-plugins", "code-review"), names)
        self.assertEqual(len(names), len({skill for _, skill in names}))
        canonical = REPO / wrappers.DEFAULT_SOURCE_DIR
        self.assertEqual({skill for _, skill in names}, {p.parent.name for p in canonical.glob("*/SKILL.md")})

    def test_install_guide_lists_every_public_owner_and_v37_rollback(self):
        guide = (REPO / "docs/marketplace-migration.md").read_text(encoding="utf-8")
        rows = {}
        for plugin, names in re.findall(r"^\| `([^`]+)` \| (.+) \|$", guide, re.M):
            rows[plugin] = re.findall(r"`([^`]+)`", names)
        expected = {name: entry["skills"] for name, entry in self.layout.items()}
        self.assertEqual(rows, expected)
        self.assertIn("## Roll back to v37.0.0", guide)

    def test_isolated_plugins_preserve_link_targets_and_fragments(self):
        canonical = REPO / wrappers.DEFAULT_SOURCE_DIR
        for plugin in self.layout:
            root = self.output / "plugins" / plugin
            for role in ("skills", "support"):
                area = root / role
                for file in area.rglob("*.md"):
                    relative = file.relative_to(area)
                    source = canonical / relative
                    if not source.exists():  # Shared data added by the wrapper generator.
                        continue
                    expected = [(p.relative_to(canonical), a) for p, a in local_destinations(source)]
                    actual = []
                    for target, anchor in local_destinations(file):
                        self.assertTrue(target.is_relative_to(root) and target.exists(), (file, target))
                        location = target.relative_to(root)
                        self.assertIn(location.parts[0], ("skills", "support"))
                        actual.append((Path(*location.parts[1:]), anchor))
                    self.assertEqual(expected, actual, file)
        architecture = self.output / "plugins/architecture"
        spec = architecture / "skills/review-arch/SKILL.md"
        contract = architecture / "support/review-retrospective/references/run-contract.md"
        self.assertIn((contract, "capture-records"), list(local_destinations(spec)))
        self.assertIn("## Capture records", contract.read_text(encoding="utf-8"))
        self.assertTrue((architecture / "support/review-retrospective/scripts/review_learning.py").is_file())
        self.assertTrue((architecture / "support/review-retrospective/LICENSE.100x-engineer-skill").is_file())

    def test_shared_runtime_overlays_survive_packaging(self):
        skills = self.output / "plugins/project-tools/skills"
        memory = skills / "audit-memory/scripts/validate_memory.py"
        self.assertEqual(memory.read_bytes(), (REPO / "codex/skills/audit-memory/scripts/validate_memory.py").read_bytes())
        education = Path("education-orchestrator/references/education/evidence.json")
        self.assertEqual((self.output / "plugins/education/skills" / education).read_bytes(),
                         (REPO / "codex/skills" / education).read_bytes())

    def test_both_release_archives_are_standalone(self):
        version = wrappers.combined_release_version(*(
            json.loads((REPO / f".{client}-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
            for client in ("claude", "codex")))
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package_marketplace.package(REPO, root, version)
            for client in ("claude", "codex"):
                with tarfile.open(root / f"agent-plugins-{client}-{version}.tar.gz") as archive:
                    archive.extractall(root / client)
                extracted = root / client
                index = extracted / (".claude-plugin/marketplace.json" if client == "claude"
                                     else ".agents/plugins/marketplace.json")
                entries = json.loads(index.read_text(encoding="utf-8"))["plugins"]
                self.assertEqual(len(entries), 7)
                for entry in entries:
                    plugin = extracted / "plugins" / entry["name"]
                    manifest = json.loads((plugin / f".{client}-plugin/plugin.json").read_text(encoding="utf-8"))
                    public = {p.parent.name for p in (plugin / manifest["skills"]).rglob("SKILL.md")}
                    self.assertEqual(public, set(self.layout[entry["name"]]["skills"]))
                    for skill in public:
                        source = REPO / "agent-plugins/skills" / skill / "scripts"
                        for helper in source.rglob("*") if source.is_dir() else ():
                            if helper.is_file() and "__pycache__" not in helper.parts and helper.suffix != ".pyc":
                                packaged = plugin / "skills" / skill / "scripts" / helper.relative_to(source)
                                self.assertTrue(packaged.is_file(), packaged)
                    preview_support = self.output / "plugins" / entry["name"] / "support"
                    for helper in preview_support.rglob("*"):
                        if helper.is_file() and "scripts" in helper.relative_to(preview_support).parts:
                            packaged = plugin / "support" / helper.relative_to(preview_support)
                            self.assertEqual(packaged.read_bytes(), helper.read_bytes())
                    for area in ("skills", "support"):
                        for file in (plugin / area).rglob("*.md"):
                            for target, _ in local_destinations(file):
                                self.assertTrue(target.is_relative_to(plugin) and target.is_file(), (file, target))
                required = extracted / "plugins/architecture/support/review-retrospective/references/run-contract.md"
                for skill in ("plan-review", "review-spec", "review-arch", "verify-impl"):
                    owner = "architecture" if skill == "review-arch" else "agent-plugins"
                    entry = extracted / "plugins" / owner / "skills" / skill / "SKILL.md"
                    contract = (required if owner == "architecture" else
                                entry.parents[1] / "review-retrospective/references/run-contract.md")
                    self.assertIn((contract.resolve(), "optional-shared-facts"), list(local_destinations(entry)))
                    self.assertIn("## Optional shared facts", contract.read_text(encoding="utf-8"))
                    examples = contract.parents[2] / "plan-review/references/review-cost-examples.md"
                    self.assertIn((examples.resolve(), "reuse-shared-evidence"), list(local_destinations(entry)))
                    self.assertIn("## Reuse shared evidence", examples.read_text(encoding="utf-8"))
                    self.assertIn((contract.resolve(), "optional-shared-facts"), list(local_destinations(examples)))
                self.assertTrue(required.is_file())
                required.unlink()
                spec = extracted / "plugins/architecture/skills/review-arch/SKILL.md"
                self.assertIn(required, [path for path, _ in local_destinations(spec)])
                with self.assertRaises(AssertionError):
                    for target, _ in local_destinations(spec):
                        self.assertTrue(target.is_file(), target)
                helper = extracted / "plugins/agent-plugins/skills/code-review/scripts/collect_review_scope.py"
                self.assertTrue(helper.is_file())
                helper.unlink()
                with self.assertRaises(AssertionError):
                    self.assertTrue(helper.is_file(), helper)
                support_helper = extracted / "plugins/architecture/support/review-retrospective/scripts/review_learning.py"
                self.assertTrue(support_helper.is_file())
                support_helper.unlink()
                with self.assertRaises(FileNotFoundError):
                    support_helper.read_bytes()

    def test_duplicate_unassigned_and_moved_review_skill_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "agent-plugins").mkdir()
            path = root / "agent-plugins/marketplace-layout.json"
            for review, other in [(["code-review"], ["code-review", "beta"]),
                                  (["code-review"], ["gamma"]), (["beta"], ["code-review"])]:
                with self.subTest(review=review, other=other):
                    path.write_text(json.dumps({"agent-plugins": {"description": "Review", "skills": review},
                                                "architecture": {"description": "Design", "skills": other}}))
                    with self.assertRaises(ValueError):
                        preview.read_layout(root, {"code-review": None, "beta": None})
            path.write_text(json.dumps({"agent-plugins": {"description": "Review", "skills": ["code-review"]}}))
            with self.assertRaisesRegex(ValueError, "Unassigned"):
                preview.read_layout(root, {"code-review": None, "beta": None})

    def test_existing_destination_is_preserved(self):
        with self.assertRaisesRegex(ValueError, "already exists"):
            preview.build(REPO, self.output)
        self.assertTrue((self.output / ".claude-plugin/marketplace.json").is_file())

    def test_each_plugin_bundles_its_own_model_resolver(self):
        # Generated text is LF; a Windows checkout may hold the source with CRLF.
        shared = (REPO / "agent-plugins/shared/model-routing/select_review_model.py").read_bytes()
        shared = shared.replace(b"\r\n", b"\n")
        for plugin, skill in (("agent-plugins", "code-review"), ("project-tools", "compare-skill-models")):
            with self.subTest(plugin=plugin):
                packaged = self.output / "plugins" / plugin / "skills" / skill / "scripts/select_review_model.py"
                self.assertEqual(packaged.read_bytes(), shared)

    def test_hook_overlay_adds_files_for_one_plugin_only(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp) / "repo"
            hooks = repo / "agent-plugins/hooks"
            (hooks / "owner").mkdir(parents=True)
            for name in ("hooks.json", "codex.json", "release_notice.py"):
                (hooks / name).write_text(f"common {name}\n", encoding="utf-8")
            (hooks / "owner/hooks.json").write_text("owner hooks\n", encoding="utf-8")
            (hooks / "owner/extra.py").write_text("extra\n", encoding="utf-8")
            owner, other = Path(temp) / "owner-out", Path(temp) / "other-out"
            owner.mkdir()
            other.mkdir()
            preview.copy_plugin_hooks(repo, "owner", owner)
            preview.copy_plugin_hooks(repo, "other", other)
            self.assertEqual((owner / "hooks/hooks.json").read_text(encoding="utf-8"), "owner hooks\n")
            self.assertEqual((owner / "hooks/codex.json").read_text(encoding="utf-8"), "common codex.json\n")
            self.assertTrue((owner / "hooks/extra.py").is_file())
            self.assertEqual((other / "hooks/hooks.json").read_text(encoding="utf-8"), "common hooks.json\n")
            self.assertFalse((other / "hooks/extra.py").exists())

    def test_hook_overlay_rejects_nested_directories(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp) / "repo"
            hooks = repo / "agent-plugins/hooks"
            (hooks / "owner/nested").mkdir(parents=True)
            for name in ("hooks.json", "codex.json", "release_notice.py"):
                (hooks / name).write_text("x\n", encoding="utf-8")
            out = Path(temp) / "out"
            out.mkdir()
            with self.assertRaisesRegex(ValueError, "regular files"):
                preview.copy_plugin_hooks(repo, "owner", out)
