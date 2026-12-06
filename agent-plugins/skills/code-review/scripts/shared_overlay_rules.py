"""Provide overlay rules to the wrapper generator and evidence checker.

Import load_rules(manifest_text, generator_text) and skill_overlays(rules, skill).
These functions read and write no files and never execute generator source.
"""

from __future__ import annotations

import ast
import json
from pathlib import PurePosixPath

RULES_PATH = "agent-plugins/skills/code-review/references/shared-resource-overlays.json"
GENERATOR_PATH = "scripts/generate_skill_wrappers.py"

# Revisions before the generator declared OVERLAY_RULES_PATH used these rules.
LEGACY_RULES = [
    {"skills": ["audit-memory", "create-memory", "ingest-memory", "update-memory"],
     "files": {"memory/validate_memory.py": "scripts/validate_memory.py"}},
    {"skills": ["code-review", "compare-skill-models"],
     "files": {"model-routing/select_review_model.py": "scripts/select_review_model.py"}},
    {"skillPrefix": "education-",
     "files": {f"education/{name}.json": f"references/education/{name}.json"
               for name in ("contracts", "evidence", "adapters")}},
]


def _declares_manifest(generator_text):
    if generator_text is None:
        return False
    try:
        module = ast.parse(generator_text)
    except SyntaxError as error:
        raise ValueError(f"{GENERATOR_PATH}: {error.msg}") from error
    for statement in module.body:
        targets = statement.targets if isinstance(statement, ast.Assign) else ()
        if isinstance(statement, ast.AnnAssign):
            targets = (statement.target,)
        if any(isinstance(target, ast.Name) and target.id == "OVERLAY_RULES_PATH" for target in targets):
            return True
    return False


def _relative_path(path):
    if (not isinstance(path, str) or not path or ":" in path or "\\" in path
            or any(part in ("", ".", "..") for part in path.split("/"))):
        raise ValueError(f"invalid relative overlay path {path!r}")


def load_rules(manifest_text, generator_text=None):
    if manifest_text is None:
        if _declares_manifest(generator_text):
            raise ValueError(f"required shared overlay manifest is missing: {RULES_PATH}")
        return LEGACY_RULES
    rules = json.loads(manifest_text)
    if not isinstance(rules, list):
        raise ValueError(f"{RULES_PATH}: expected a list of overlay rules")
    for rule in rules:
        if not isinstance(rule, dict):
            raise ValueError(f"{RULES_PATH}: expected an overlay rule object")
        names, prefix, files = rule.get("skills"), rule.get("skillPrefix"), rule.get("files")
        exact = isinstance(names, list) and bool(names) and all(isinstance(name, str) and name for name in names)
        prefixed = isinstance(prefix, str) and bool(prefix)
        if (exact == prefixed or ("skills" in rule and not exact) or ("skillPrefix" in rule and not prefixed)
                or not isinstance(files, dict) or not files):
            raise ValueError(f"{RULES_PATH}: each overlay rule requires a skill list or prefix and files")
        for source, target in files.items():
            _relative_path(source)
            _relative_path(target)
    return rules


def conflicting_path(target, existing, directories=()):
    """Compare a file target with case-folded file and directory paths."""
    target = target.casefold()
    parents = {parent.as_posix() for parent in PurePosixPath(target).parents}
    return target in directories or any(path in parents or path == target or path.startswith(target + "/")
                                        for path in existing)


def skill_overlays(rules, skill):
    files = {}
    targets = set()
    for rule in rules:
        prefix = rule.get("skillPrefix")
        if skill not in rule.get("skills", ()) and not (prefix and skill.startswith(prefix)):
            continue
        for source, target in rule["files"].items():
            if conflicting_path(target, targets):
                raise ValueError(f"{skill}: competing shared overlay destination {target}")
            files[target] = source
            targets.add(target.casefold())
    return files
