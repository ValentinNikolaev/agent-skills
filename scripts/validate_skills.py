#!/usr/bin/env python3
"""Validate canonical skill packages without third-party dependencies."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Iterable, Sequence

import generate_skill_wrappers as wrappers
import thematic_marketplace
from build_release_notes import note_path, parse_note

ALLOWED_FRONTMATTER_KEYS = {"name", "description"}
SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
FRONTMATTER_ENTRY_RE = re.compile(r"^([A-Za-z0-9_-]+):[ ]+(.+)$")
MAPPING_ENTRY_RE = re.compile(r"^  ([A-Za-z0-9_-]+):[ ]*(.*?)\s*$")
TOC_RE = re.compile(r"^##\s+(?:Table of [Cc]ontents|Contents)\s*$")
REQUIRED_ACTIVATION_CATEGORIES = {
    "direct",
    "indirect",
    "incomplete",
    "negative",
    "overlap",
}
MEMORY_SKILLS = ("audit-memory", "create-memory", "ingest-memory", "update-memory")
# Ratchet for SKILL.md body size. The line cap below misses files made of very
# long lines, and every trigger loads the whole body. Set it just above the
# largest body, then lower it after a trim; raise it only with a recorded reason.
MAX_SKILL_BODY_WORDS = 4200
MAX_SKILL_BODY_LINES = 500
ROUTING_METADATA_BUDGET = 10000


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Repository root. Defaults to the parent of scripts/.",
    )
    return parser.parse_args(argv)


def decode_restricted_yaml_scalar(raw: str) -> str:
    """Decode the portable scalar subset accepted in canonical frontmatter."""
    if not raw or raw != raw.strip() or "\t" in raw:
        raise ValueError("must be a non-empty scalar without tabs or edge whitespace")
    if raw.startswith('"'):
        try:
            value = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid double-quoted scalar: {exc.msg}") from exc
        if not isinstance(value, str):
            raise ValueError("must decode to a string")
        return value
    if raw.startswith("'"):
        if len(raw) < 2 or not raw.endswith("'"):
            raise ValueError("unterminated single-quoted scalar")
        inner = raw[1:-1]
        if "'" in inner.replace("''", ""):
            raise ValueError("single quotes inside a quoted scalar must be doubled")
        return inner.replace("''", "'")
    if raw[0] in "-?:,[]{}#&*!|>'\"%@`":
        raise ValueError("unsupported YAML indicator at the start of a plain scalar")
    if re.search(r":(?:\s|$)|\s#", raw):
        raise ValueError("ambiguous YAML mapping or comment syntax in plain scalar")
    if raw.casefold() in {
        "null",
        "true",
        "false",
        "yes",
        "no",
        "on",
        "off",
        "~",
    } or re.fullmatch(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)", raw):
        raise ValueError("plain scalar would not be interpreted portably as a string")
    return raw


def parse_portable_frontmatter(
    frontmatter: str,
) -> tuple[dict[str, str], list[str], list[str]]:
    """Parse and completely validate the restricted name/description mapping."""
    fields: dict[str, str] = {}
    keys: list[str] = []
    errors: list[str] = []
    if not frontmatter:
        return fields, keys, errors

    normalized = frontmatter.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.splitlines()
    if len(lines) < 3 or lines[0] != "---" or lines[-1] != "---":
        return fields, keys, ["frontmatter delimiters must be exact `---` lines"]

    for line_number, line in enumerate(lines[1:-1], start=2):
        if not line or line.lstrip().startswith("#"):
            continue
        if line[0].isspace():
            errors.append(
                f"line {line_number}: nested or indented frontmatter is not supported"
            )
            continue
        match = FRONTMATTER_ENTRY_RE.fullmatch(line)
        if not match:
            errors.append(
                f"line {line_number}: expected an unindented `name:` or "
                "`description:` string entry"
            )
            continue
        key, raw_value = match.groups()
        keys.append(key)
        if key in fields:
            errors.append(f"line {line_number}: duplicate frontmatter key {key!r}")
            continue
        try:
            fields[key] = decode_restricted_yaml_scalar(raw_value)
        except ValueError as exc:
            errors.append(f"line {line_number}: {key}: {exc}")
    return fields, keys, errors


def direct_mapping_entries(
    text: str, section: str
) -> tuple[dict[str, str], bool, list[str]]:
    """Return direct scalar children of one exact top-level YAML mapping."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").splitlines()
    starts = [index for index, line in enumerate(lines) if line == f"{section}:"]
    if not starts:
        return {}, False, []
    errors: list[str] = []
    if len(starts) > 1:
        errors.append(f"duplicate top-level {section} mapping")

    start = starts[0]
    end = len(lines)
    for index in range(start + 1, len(lines)):
        line = lines[index]
        if line and not line[0].isspace() and not line.startswith("#"):
            end = index
            break

    entries: dict[str, str] = {}
    for index in range(start + 1, end):
        line = lines[index]
        if not line or line.lstrip().startswith("#"):
            continue
        match = MAPPING_ENTRY_RE.fullmatch(line)
        if not match:
            errors.append(
                f"line {index + 1}: {section} entries must be direct two-space "
                "scalar children"
            )
            continue
        key, raw_value = match.groups()
        if key in entries:
            errors.append(f"line {index + 1}: duplicate {section}.{key} entry")
            continue
        entries[key] = raw_value
    return entries, True, errors


def validate_openai_yaml(skill: wrappers.SourceSkill) -> list[str]:
    errors: list[str] = []
    metadata_path = skill.directory / "agents" / "openai.yaml"
    prefix = f"{skill.name}/agents/openai.yaml"
    if not metadata_path.is_file():
        return [f"{prefix}: missing recommended Codex UI metadata"]

    try:
        text = metadata_path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        return [f"{prefix}: not valid UTF-8: {exc}"]

    interface, has_interface, interface_errors = direct_mapping_entries(
        text, "interface"
    )
    errors.extend(f"{prefix}: {error}" for error in interface_errors)
    if not has_interface:
        errors.append(f"{prefix}: missing interface mapping")

    values: dict[str, str | None] = {}
    for key in ("display_name", "short_description", "default_prompt"):
        raw_value = interface.get(key)
        if raw_value is None:
            values[key] = None
            errors.append(f"{prefix}: interface.{key} must be present and quoted")
            continue
        if not raw_value.startswith(("\"", "'")):
            values[key] = None
            errors.append(f"{prefix}: interface.{key} must be quoted")
            continue
        try:
            values[key] = decode_restricted_yaml_scalar(raw_value)
        except ValueError as exc:
            values[key] = None
            errors.append(f"{prefix}: interface.{key}: {exc}")

    short_description = values["short_description"]
    if short_description is not None and not 25 <= len(short_description) <= 64:
        errors.append(
            f"{prefix}: short_description must be 25-64 characters "
            f"(found {len(short_description)})"
        )

    default_prompt = values["default_prompt"]
    if default_prompt is not None and f"${skill.name}" not in default_prompt:
        errors.append(f"{prefix}: default_prompt must mention ${skill.name}")

    policy, _has_policy, policy_errors = direct_mapping_entries(text, "policy")
    errors.extend(f"{prefix}: {error}" for error in policy_errors)
    implicit = policy.get("allow_implicit_invocation")
    if implicit is not None and implicit not in {"true", "false"}:
        errors.append(
            f"{prefix}: policy.allow_implicit_invocation must be an unquoted boolean"
        )
    return errors


def validate_reference_navigation(skill: wrappers.SourceSkill) -> list[str]:
    errors: list[str] = []
    references = skill.directory / "references"
    if not references.is_dir():
        return errors
    for path in sorted(references.rglob("*.md")):
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        if len(lines) <= 100:
            continue
        if not any(TOC_RE.match(line.strip()) for line in lines[:50]):
            relative = path.relative_to(skill.directory).as_posix()
            errors.append(
                f"{skill.name}/{relative}: references over 100 lines need an early TOC"
            )
    return errors


_GAP = r"(?:[ \t]|\\\r?\n)+"  # blanks, or a backslash line continuation
SCRIPT_INVOCATION_RE = re.compile(
    r"\bpython[\d.]*((?:" + _GAP + r"""-[^\s`"']+(?:""" + _GAP
    + r"""(?!-|["']?<skill-dir>)(?:["'][^"'\n]*["']|[^\s`"']+))?)*)""" + _GAP + r"""["']?<skill-dir>/scripts/"""
)
ISOLATED_FLAG_RE = re.compile(r"(?<!\S)-[A-Za-z]*I[A-Za-z]*(?!\S)")


def imported_modules(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def sets_output_encoding(tree: ast.AST) -> bool:
    """True when the code reconfigures a stream or wraps one in TextIOWrapper (comments do not count)."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        function = node.func
        name = function.id if isinstance(function, ast.Name) else getattr(function, "attr", None)
        if name == "TextIOWrapper":
            return True
        if name == "getattr" and len(node.args) > 1 and isinstance(node.args[1], ast.Constant) \
                and node.args[1].value == "reconfigure":
            return True
        if isinstance(function, ast.Attribute) and function.attr == "reconfigure":
            owner = function.value
            if not (isinstance(owner, ast.Attribute) and owner.attr == "stdin"):
                return True  # reconfiguring only stdin leaves the output encoding alone
    return False


def reads_stdin_in_locale_encoding(tree: ast.AST) -> bool:
    """True when the code reads sys.stdin as text without setting its encoding or using its bytes."""
    def is_stdin(node):
        return isinstance(node, ast.Attribute) and node.attr == "stdin"

    def reconfigures_stdin(func):
        if isinstance(func, ast.Attribute):
            return is_stdin(func.value) and func.attr == "reconfigure"
        return (isinstance(func, ast.Call) and isinstance(func.func, ast.Name) and func.func.id == "getattr"
                and len(func.args) >= 2 and is_stdin(func.args[0])
                and isinstance(func.args[1], ast.Constant) and func.args[1].value == "reconfigure")

    text = configured = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and reconfigures_stdin(node.func):
            for keyword in node.keywords:
                if keyword.arg == "encoding":
                    value = keyword.value
                    if not (isinstance(value, ast.Constant) and isinstance(value.value, str)
                            and value.value.lower().replace("_", "-") in ("utf-8", "utf8", "utf-8-sig")):
                        return True
                    configured = True
        elif isinstance(node, ast.Attribute) and is_stdin(node.value):
            text |= node.attr not in ("buffer", "isatty", "fileno", "reconfigure")
        elif isinstance(node, ast.Call) and any(map(is_stdin, node.args)):
            text |= not reconfigures_stdin(node)
        elif isinstance(node, (ast.For, ast.comprehension)) and is_stdin(node.iter):
            text = True
    return text and not configured


def is_entry_point(tree: ast.AST) -> bool:
    return any(isinstance(node, ast.Constant) and node.value == "__main__" for node in ast.walk(tree))


def script_contract_errors(path: Path, label: str, siblings: Iterable[str] | None = None) -> list[str]:
    """The script contract: a usage docstring, and nothing but the standard library and sibling modules.

    siblings names the modules the script may import next to it. By default these are the
    Python files and folders beside the script; a caller can pass the skill's scripts root
    or an empty set (a shared script is copied alone into a skill)."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    except (SyntaxError, UnicodeDecodeError) as exc:
        return [f"{label}: invalid Python: {exc}"]
    errors: list[str] = []
    if not ast.get_docstring(tree):
        errors.append(f"{label}: script needs a module docstring that states its usage")
    standard = getattr(sys, "stdlib_module_names", None)
    if siblings is None:
        siblings = {sibling.stem for sibling in path.parent.glob("*.py")}
        siblings.update(child.name for child in path.parent.iterdir() if child.is_dir())
    siblings = set(siblings)
    if is_entry_point(tree) and not sets_output_encoding(tree):
        errors.append(
            f"{label}: an entry-point script must set its output encoding "
            "(sys.stdout.reconfigure(encoding=\"utf-8\")): python -I ignores PYTHONUTF8"
        )
    if is_entry_point(tree) and reads_stdin_in_locale_encoding(tree):
        errors.append(
            f"{label}: an entry-point script must read stdin as UTF-8 "
            "(sys.stdin.reconfigure(encoding=\"utf-8-sig\") or sys.stdin.buffer): python -I ignores PYTHONUTF8"
        )
    if standard is not None:
        for name in sorted(imported_modules(tree)):
            if name not in standard and name not in siblings:
                errors.append(
                    f"{label}: imports {name!r}, which is not in the standard library; "
                    "bundled scripts must run with nothing installed"
                )
    return errors


def skill_markdown(skill: wrappers.SourceSkill) -> dict[str, str]:
    files = [skill.directory / "SKILL.md"]
    references = skill.directory / "references"
    if references.is_dir():
        files.extend(sorted(references.rglob("*.md")))
    return {
        path.relative_to(skill.directory).as_posix(): path.read_text(encoding="utf-8-sig", errors="replace")
        for path in files
        if path.is_file()
    }


def validate_python_scripts(skill: wrappers.SourceSkill) -> list[str]:
    errors: list[str] = []
    scripts = skill.directory / "scripts"
    if not scripts.is_dir():
        return errors
    paths = sorted(scripts.rglob("*.py"))
    root_siblings = {path.stem for path in scripts.glob("*.py")}
    root_siblings.update(child.name for child in scripts.iterdir() if child.is_dir())
    markdown = skill_markdown(skill)
    joined = "\n".join(markdown.values())
    trees = {}
    for path in paths:
        relative = path.relative_to(skill.directory).as_posix()
        beside = {sibling.stem for sibling in path.parent.glob("*.py")}
        errors.extend(script_contract_errors(path, f"{skill.name}/{relative}", root_siblings | beside))
        try:
            trees[path] = ast.parse(path.read_text(encoding="utf-8-sig"))
        except (SyntaxError, UnicodeDecodeError):
            continue
    standard = getattr(sys, "stdlib_module_names", frozenset())
    helpers = {
        name
        for path, tree in trees.items()
        for name in imported_modules(tree)
        if name != path.stem and name not in standard
    }
    for path in paths:
        relative = path.relative_to(skill.directory).as_posix()
        named = re.search(rf"(?:(?<![\w./-])|(?<=<skill-dir>/)|(?<=\]\(\.\./)){re.escape(relative)}(?!\w)", joined)
        package = path.relative_to(scripts).parts[0] if path.parent != scripts else None
        if path.stem not in helpers and package not in helpers and not named:
            errors.append(
                f"{skill.name}/{relative}: script is not referenced from SKILL.md or a reference "
                f"(name it as `{relative}` or delete it)"
            )
    for name, text in markdown.items():
        for match in SCRIPT_INVOCATION_RE.finditer(text):
            if not ISOLATED_FLAG_RE.search(match.group(1)):
                line = text.count("\n", 0, match.start()) + 1
                errors.append(
                    f"{skill.name}/{name}:{line}: run a bundled script as python -I, "
                    "so a planted module or environment variable cannot change it"
                )
    return errors


def validate_skill(skill: wrappers.SourceSkill) -> list[str]:
    errors: list[str] = []
    prefix = skill.name
    fields, keys, frontmatter_errors = parse_portable_frontmatter(skill.frontmatter)

    if not skill.frontmatter:
        errors.append(f"{prefix}/SKILL.md: missing YAML frontmatter")
    errors.extend(
        f"{prefix}/SKILL.md: {error}" for error in frontmatter_errors
    )
    if set(keys) != ALLOWED_FRONTMATTER_KEYS or len(keys) != 2:
        errors.append(
            f"{prefix}/SKILL.md: frontmatter must contain exactly name and description; "
            f"found {keys}"
        )
    declared_name = fields.get("name")
    if declared_name != skill.name:
        errors.append(
            f"{prefix}/SKILL.md: frontmatter name {declared_name!r} does not "
            f"match directory"
        )
    if not SKILL_NAME_RE.fullmatch(skill.name) or len(skill.name) > 63:
        errors.append(f"{prefix}: invalid skill directory name")
    description = fields.get("description")
    if not description:
        errors.append(f"{prefix}/SKILL.md: missing description")
    elif not 40 <= len(description) <= 1024:
        errors.append(
            f"{prefix}/SKILL.md: description should be 40-1024 characters "
            f"(found {len(description)})"
        )
    if len(skill.body.splitlines()) > MAX_SKILL_BODY_LINES:
        errors.append(
            f"{prefix}/SKILL.md: body exceeds the {MAX_SKILL_BODY_LINES}-line guidance"
        )
    body_words = len(skill.body.split())
    if body_words > MAX_SKILL_BODY_WORDS:
        errors.append(
            f"{prefix}/SKILL.md: body has {body_words} words, over the "
            f"{MAX_SKILL_BODY_WORDS}-word ceiling; move detail into references/ "
            "or remove repeated rules"
        )
    if (skill.directory / "README.md").exists():
        errors.append(f"{prefix}/README.md: extraneous skill-local README")

    try:
        wrappers.validate_no_symlinks(skill)
    except wrappers.GenerationError as exc:
        errors.append(str(exc))
        return errors
    errors.extend(f"{prefix}: {warning}" for warning in wrappers.validate_local_links(skill))
    errors.extend(validate_openai_yaml(skill))
    errors.extend(validate_reference_navigation(skill))
    errors.extend(validate_python_scripts(skill))
    return errors


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_memory_family(source_root: Path) -> list[str]:
    errors: list[str] = []
    contract = Path("references/memory-contract.md")
    contract_paths = [source_root / skill / contract for skill in MEMORY_SKILLS]
    missing_contracts = [path for path in contract_paths if not path.is_file()]
    if missing_contracts:
        rendered = ", ".join(path.as_posix() for path in missing_contracts)
        errors.append(f"memory family: missing shared contract(s): {rendered}")
    elif len({file_digest(path) for path in contract_paths}) != 1:
        errors.append(
            "memory family: references/memory-contract.md copies must remain "
            "byte-identical"
        )

    shared_validator = source_root.parent / "shared" / "memory" / "validate_memory.py"
    shared_root = source_root.parent / "shared"
    shared_memory_root = shared_root / "memory"
    if (
        shared_root.is_symlink()
        or shared_memory_root.is_symlink()
        or shared_validator.is_symlink()
        or not shared_validator.is_file()
    ):
        errors.append(
            "memory family: missing regular canonical shared/memory/validate_memory.py"
        )
    else:
        try:
            ast.parse(
                shared_validator.read_text(encoding="utf-8-sig"),
                filename=str(shared_validator),
            )
        except (SyntaxError, UnicodeDecodeError) as exc:
            errors.append(f"memory family: invalid shared validator Python: {exc}")

    redundant = [
        source_root / skill / "scripts" / "validate_memory.py"
        for skill in MEMORY_SKILLS
        if (source_root / skill / "scripts" / "validate_memory.py").exists()
        or (source_root / skill / "scripts" / "validate_memory.py").is_symlink()
    ]
    if redundant:
        rendered = ", ".join(path.as_posix() for path in redundant)
        errors.append(
            "memory family: remove redundant canonical validator copies; "
            f"found {rendered}"
        )
    return errors


def validate_activation_cases(repo_root: Path, skill_names: Iterable[str]) -> list[str]:
    errors: list[str] = []
    path = repo_root / "tests" / "fixtures" / "activation_cases.json"
    if not path.is_file():
        return ["tests/fixtures/activation_cases.json: missing activation fixture"]
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        return [f"{path.as_posix()}: invalid JSON: {exc}"]
    if not isinstance(data, list):
        return [f"{path.as_posix()}: expected a JSON array"]

    known = set(skill_names)
    categories_by_skill = {name: set() for name in known}
    ids: set[str] = set()
    for index, case in enumerate(data):
        location = f"activation case #{index + 1}"
        if not isinstance(case, dict):
            errors.append(f"{location}: expected an object")
            continue
        case_id = case.get("id")
        skill = case.get("skill")
        category = case.get("category")
        prompt = case.get("prompt")
        expected = case.get("expected_skills")
        if not isinstance(case_id, str) or not case_id:
            errors.append(f"{location}: missing string id")
        elif case_id in ids:
            errors.append(f"{location}: duplicate id {case_id!r}")
        else:
            ids.add(case_id)
        if skill not in known:
            errors.append(f"{location}: unknown primary skill {skill!r}")
            continue
        if category not in REQUIRED_ACTIVATION_CATEGORIES:
            errors.append(f"{location}: invalid category {category!r}")
        else:
            categories_by_skill[skill].add(category)
        if not isinstance(prompt, str) or not prompt.strip():
            errors.append(f"{location}: prompt must be a non-empty string")
        if not isinstance(expected, list) or any(item not in known for item in expected):
            errors.append(f"{location}: expected_skills must contain only known skills")
        elif category in {"direct", "indirect", "incomplete"} and skill not in expected:
            errors.append(f"{location}: positive case must expect its primary skill")
        elif category == "negative" and skill in expected:
            errors.append(f"{location}: negative case must not expect its primary skill")

    for skill, categories in sorted(categories_by_skill.items()):
        missing = REQUIRED_ACTIVATION_CATEGORIES - categories
        if missing:
            errors.append(
                f"activation cases: {skill} is missing {', '.join(sorted(missing))}"
            )
    return errors


def routing_chars_by_plugin(
    repo_root: Path, skills: Sequence[wrappers.SourceSkill]
) -> dict[str, int]:
    sizes = {skill.name: len(skill.name) + len(skill.description or "") for skill in skills}
    try:
        # A v37 checkout advertises one plugin at the marketplace root.
        if not (repo_root / thematic_marketplace.LAYOUT_PATH).exists():
            index = repo_root / thematic_marketplace.INDEXES["claude"]
            if index.is_file() and not (repo_root / "plugins").exists():
                match json.loads(index.read_text(encoding="utf-8")):
                    case {"plugins": [{"name": "agent-plugins", "source": "./"}]}:
                        return {"agent-plugins": sum(sizes.values())}
            raise wrappers.GenerationError("Missing canonical marketplace-layout.json")
        layout = thematic_marketplace.read_layout(repo_root, sizes)
    except (OSError, ValueError) as exc:
        raise wrappers.GenerationError(f"marketplace-layout.json: {exc}") from exc
    return {
        plugin: sum(sizes[name] for name in spec["skills"])
        for plugin, spec in layout.items()
    }


def routing_budget_errors(totals: dict[str, int], budget: int) -> dict[str, str]:
    return {
        plugin: f"{chars:,} routing characters exceed the plugin limit of {budget:,}"
        for plugin, chars in totals.items() if chars > budget
    }


LOCAL_PATH_PATTERNS = (
    ("drive-letter path", re.compile(r"(?<![A-Za-z0-9\\%])[A-Za-z]:(?:\\(?![ntr0](?![A-Za-z0-9_\\/]))(?![\\/])|/(?![\\/]))")),
    ("Windows user directory", re.compile(r"[\\/]Users[\\/][^\\/\s`\"')]+[\\/]")),
    ("Unix home directory", re.compile(r"/(?:Users|home)/[A-Za-z0-9._-]+/")),
    ("host configuration directory under home", re.compile(r"~[\\/]\.(?:claude|codex)\b")),
)
LOCAL_PATH_OK_MARKER = "local-path-ok"
PRIVATE_DENYLIST_ENV = "SKILL_PRIVATE_DENYLIST"
SCANNED_SUFFIXES = frozenset(
    {".md", ".py", ".json", ".yaml", ".yml", ".txt", ".toml", ".sh", ".ps1", ".cfg"}
)


def read_private_denylist(path_text: str | None) -> tuple[list[str], list[str]]:
    """Return lowercase literals from a private denylist kept outside the repository."""
    if not path_text:
        return [], []
    path = Path(path_text)
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError as exc:
        return [], [f"{PRIVATE_DENYLIST_ENV}: cannot read {path}: {exc}"]
    terms = [line.strip().lower() for line in lines if line.strip() and not line.lstrip().startswith("#")]
    return terms, []


def scan_local_paths(root: Path, denylist: Sequence[str] = ()) -> list[str]:
    """Flag absolute local paths and private names inside canonical text files."""
    errors: list[str] = []
    if not root.is_dir():
        return errors
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink() or path.suffix.lower() not in SCANNED_SUFFIXES:
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):
            continue
        relative = path.relative_to(root.parent).as_posix()
        for number, line in enumerate(text.splitlines(), 1):
            if LOCAL_PATH_OK_MARKER in line:
                continue
            for label, pattern in LOCAL_PATH_PATTERNS:
                match = pattern.search(line)
                if match:
                    errors.append(
                        f"{relative}:{number}: {label} {match.group(0)!r}; use a placeholder such as "
                        f"<skill-dir> or mark an intentional example with {LOCAL_PATH_OK_MARKER}"
                    )
            lowered = line.lower()
            for term in denylist:
                if term in lowered:
                    errors.append(f"{relative}:{number}: private denylist term matched")
                    break
    return errors


def read_plugin_ownership(repo_root: Path) -> dict[str, str]:
    """Map each skill to the plugin that ships it, or {} without a layout file."""
    layout_path = repo_root / thematic_marketplace.LAYOUT_PATH
    if not layout_path.is_file():
        return {}
    try:
        layout = json.loads(layout_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    owners: dict[str, str] = {}
    for plugin, spec in layout.items():
        for name in spec.get("skills", []) if isinstance(spec, dict) else []:
            owners[name] = plugin
    return owners


def validate_plugin_ownership(
    repo_root: Path, skills: Sequence[wrappers.SourceSkill]
) -> list[str]:
    """A skill must not call or load scripts that another plugin owns."""
    owners = read_plugin_ownership(repo_root)
    errors: list[str] = []
    for skill in skills:
        own = owners.get(skill.name)
        if own is None:
            continue
        others = [name for name, plugin in owners.items() if plugin != own and name != skill.name]
        if not others:
            continue
        patterns = {
            name: re.compile(
                rf"<{re.escape(name)}-dir>|skills[\\/]{re.escape(name)}[\\/]scripts|"
                rf"(?<![\w-]){re.escape(name)}[\\/]scripts[\\/]"
            )
            for name in others
        }
        for path in sorted(skill.directory.rglob("*")):
            if not path.is_file() or path.is_symlink() or path.suffix.lower() not in SCANNED_SUFFIXES:
                continue
            try:
                text = path.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeDecodeError):
                continue
            for name, pattern in patterns.items():
                if pattern.search(text):
                    relative = path.relative_to(skill.directory).as_posix()
                    errors.append(
                        f"{skill.name}/{relative}: references a script of {name} "
                        f"(plugin {owners[name]}); plugin {own} must not depend on another "
                        "plugin's scripts. Bundle the script through agent-plugins/shared/ instead"
                    )
    return errors


def validate_release_note(repo_root: Path) -> list[str]:
    """Require a valid note for a version that will be published, so for all but a patch."""
    manifests = [repo_root / f".{platform}-plugin/plugin.json" for platform in ("claude", "codex")]
    if not any(manifest.is_file() for manifest in manifests):
        return []
    try:
        version = wrappers.combined_release_version(
            *(json.loads(manifest.read_text(encoding="utf-8"))["version"] for manifest in manifests)
        )
        note = repo_root / note_path(version)
        if note.is_file():
            parse_note(note.read_bytes(), version)
            return []
    except (OSError, ValueError, wrappers.GenerationError) as exc:
        return [str(exc)]
    major_minor, patch = version.rsplit(".", 1)
    if any((repo_root / note_path(f"{major_minor}.{earlier}")).is_file() for earlier in range(int(patch))):
        return []
    return [f"{note_path(version)}: this version will be published and has no release note; "
            "see 'Release notes' in scripts/README.md"]


def validate_repository(repo_root: Path) -> list[str]:
    source_root = repo_root / "agent-plugins" / "skills"
    errors: list[str] = []
    try:
        skills = wrappers.discover_skills(source_root, [])
        for skill in skills:
            errors.extend(validate_skill(skill))
        totals = routing_chars_by_plugin(repo_root, skills)
        for plugin, message in routing_budget_errors(totals, ROUTING_METADATA_BUDGET).items():
            errors.append(f"{plugin}: {message}")
    except wrappers.GenerationError as exc:
        errors.append(str(exc))
        return errors

    errors.extend(validate_plugin_ownership(repo_root, skills))
    denylist, denylist_errors = read_private_denylist(os.environ.get(PRIVATE_DENYLIST_ENV))
    errors.extend(denylist_errors)
    errors.extend(scan_local_paths(source_root, denylist))
    errors.extend(scan_local_paths(source_root.parent / "shared", denylist))
    errors.extend(scan_local_paths(source_root.parent / "hooks", denylist))
    shared_root = source_root.parent / "shared"
    if shared_root.is_dir():
        for path in sorted(shared_root.rglob("*.py")):
            if "__pycache__" not in path.parts:
                errors.extend(script_contract_errors(
                    path, f"shared/{path.relative_to(shared_root).as_posix()}", frozenset()))
    errors.extend(validate_memory_family(source_root))
    errors.extend(validate_activation_cases(repo_root, (skill.name for skill in skills)))
    errors.extend(validate_release_note(repo_root))
    for required_notice in (
        repo_root / "THIRD_PARTY_NOTICES.md",
        source_root / "code-review" / "LICENSE.addyosmani-agent-skills",
    ):
        if not required_notice.is_file():
            errors.append(
                f"{required_notice.relative_to(repo_root).as_posix()}: "
                "missing retained third-party notice"
            )
    return errors


def run(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    errors = validate_repository(args.repo_root.resolve())
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(f"Skill validation failed with {len(errors)} error(s).", file=sys.stderr)
        return 1
    print("Skill validation passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
