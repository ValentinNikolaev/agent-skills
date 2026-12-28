from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import generate_skill_wrappers as generator  # noqa: E402
import skill_chains  # noqa: E402
import validate_skills as validator  # noqa: E402

GOOD = '"""Usage: tool.py [--flag]."""\nimport json\n'


class ScriptContractTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def skill(self, body: str, scripts: dict[str, str], references: dict[str, str] | None = None):
        directory = self.root / "alpha"
        (directory / "agents").mkdir(parents=True, exist_ok=True)
        (directory / "scripts").mkdir(exist_ok=True)
        (directory / "SKILL.md").write_text(
            "---\nname: alpha\ndescription: Fixture skill used to test the script contract.\n---\n\n" + body + "\n",
            encoding="utf-8")
        for name, text in scripts.items():
            (directory / "scripts" / name).write_text(text, encoding="utf-8")
        for name, text in (references or {}).items():
            (directory / "references").mkdir(exist_ok=True)
            (directory / "references" / name).write_text(text, encoding="utf-8")
        return generator.read_source_skill(directory)

    def errors(self, body, scripts, references=None):
        return validator.validate_python_scripts(self.skill(body, scripts, references))

    def test_a_documented_stdlib_script_passes(self):
        self.assertEqual(self.errors('Run python -I "<skill-dir>/scripts/tool.py".', {"tool.py": GOOD}), [])

    def test_a_script_needs_a_usage_docstring(self):
        errors = self.errors('Run python -I "<skill-dir>/scripts/tool.py".', {"tool.py": "import json\n"})
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("module docstring", errors[0])

    def test_third_party_imports_fail_but_siblings_and_stdlib_pass(self):
        scripts = {"tool.py": GOOD + "import requests\nfrom helper import x\nimport os.path\n",
                   "helper.py": '"""Helper."""\nx = 1\n'}
        errors = self.errors('Run python -I "<skill-dir>/scripts/tool.py".', scripts)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("'requests'", errors[0])

    def test_an_unreferenced_script_fails_unless_a_sibling_imports_it(self):
        errors = self.errors("No scripts mentioned.", {"tool.py": GOOD})
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("not referenced", errors[0])
        scripts = {"tool.py": GOOD + "import helper\n", "helper.py": '"""Helper."""\n'}
        self.assertEqual(self.errors('Run python -I "<skill-dir>/scripts/tool.py".', scripts), [])

    def test_a_reference_file_counts_as_a_mention(self):
        errors = self.errors("See references.", {"tool.py": GOOD}, {"usage.md": "Run scripts/tool.py first."})
        self.assertEqual(errors, [])

    def test_a_documented_call_without_isolated_mode_fails_with_its_line(self):
        for line in ('python "<skill-dir>/scripts/tool.py"', 'python3 -u "<skill-dir>/scripts/tool.py"',
                     "python <skill-dir>/scripts/tool.py"):
            with self.subTest(line=line):
                errors = self.errors("Intro.\n" + line, {"tool.py": GOOD})
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("SKILL.md:", errors[0])
                self.assertIn("python -I", errors[0])
        for line in ('python -I "<skill-dir>/scripts/tool.py"', 'python -Iu "<skill-dir>/scripts/tool.py"'):
            with self.subTest(line=line):
                self.assertEqual(self.errors(line, {"tool.py": GOOD}), [])

    def test_calls_with_other_options_or_versioned_interpreters_are_checked(self):
        for line in ('python -X utf8 "<skill-dir>/scripts/tool.py"', 'python3.12 "<skill-dir>/scripts/tool.py"',
                     'python -W error "<skill-dir>/scripts/tool.py"'):
            with self.subTest(line=line):
                self.assertEqual(len(self.errors(line, {"tool.py": GOOD})), 1, line)
        self.assertEqual(self.errors('python -X utf8 -I "<skill-dir>/scripts/tool.py"', {"tool.py": GOOD}), [])

    def test_an_entry_point_must_set_its_output_encoding(self):
        main = GOOD + 'if __name__ == "__main__":\n    print("x")\n'
        errors = self.errors('Run python -I "<skill-dir>/scripts/tool.py".', {"tool.py": main})
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("output encoding", errors[0])
        fixed = GOOD + 'import sys\nif __name__ == "__main__":\n    sys.stdout.reconfigure(encoding="utf-8")\n'
        self.assertEqual(self.errors('Run python -I "<skill-dir>/scripts/tool.py".', {"tool.py": fixed}), [])

    def test_a_longer_path_is_not_a_mention_and_a_stdlib_name_is_not_a_helper(self):
        errors = self.errors("See other-scripts/tool.py for nothing.", {"tool.py": GOOD})
        self.assertEqual(len(errors), 1, errors)
        scripts = {"tool.py": GOOD + "import types\n", "types.py": '"""Own module named like a stdlib one."""\n'}
        errors = self.errors('Run python -I "<skill-dir>/scripts/tool.py".', scripts)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("types.py", errors[0])

    def test_a_local_package_folder_counts_as_a_sibling(self):
        directory = self.root / "alpha"
        scripts = {"tool.py": GOOD + "import lib\n"}
        skill = self.skill('Run python -I "<skill-dir>/scripts/tool.py".', scripts)
        (directory / "scripts" / "lib").mkdir()
        (directory / "scripts" / "lib" / "__init__.py").write_text('"""Package."""\n', encoding="utf-8")
        self.assertEqual(validator.validate_python_scripts(skill), [])

    def test_a_chained_earlier_python_does_not_hide_a_call_without_isolated_mode(self):
        for line in ('python -I other.py && python "<skill-dir>/scripts/tool.py"',
                     'python -I -c "x"; python <skill-dir>/scripts/tool.py'):
            with self.subTest(line=line):
                errors = self.errors(line, {"tool.py": GOOD})
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("python -I", errors[0])

    def test_quoted_option_values_and_line_continuations_are_still_calls(self):
        continued = 'python \\\n  "<skill-dir>/scripts/tool.py"'
        for line in ('python -X "utf8" "<skill-dir>/scripts/tool.py"', "python -W 'ignore' '<skill-dir>/scripts/tool.py'",
                     continued):
            with self.subTest(line=line):
                self.assertEqual(len(self.errors("Intro.\n" + line, {"tool.py": GOOD})), 1, line)
        isolated = 'python -I \\\n  "<skill-dir>/scripts/tool.py"'
        self.assertEqual(self.errors("Intro.\n" + isolated, {"tool.py": GOOD}), [])

    def test_only_output_reconfiguration_satisfies_the_encoding_rule(self):
        for extra in ("from io import TextIOWrapper\ndef f(s: TextIOWrapper):\n    pass\n",
                      'import sys\nsys.stdin.reconfigure(encoding="utf-8")\n'):
            with self.subTest(extra=extra):
                code = GOOD + extra + 'if __name__ == "__main__":\n    print("x")\n'
                self.assertEqual(len(self.errors('Run python -I "<skill-dir>/scripts/tool.py".', {"tool.py": code})), 1)
        loop = GOOD + ('import sys\nif __name__ == "__main__":\n    for stream in (sys.stdout, sys.stderr):\n'
                       '        stream.reconfigure(encoding="utf-8")\n')
        self.assertEqual(self.errors('Run python -I "<skill-dir>/scripts/tool.py".', {"tool.py": loop}), [])

    def test_an_entry_point_that_reads_stdin_must_decode_it_as_utf8(self):
        head = GOOD + 'import sys\nif __name__ == "__main__":\n    sys.stdout.reconfigure(encoding="utf-8")\n'
        for call in ("json.load(sys.stdin)", "sys.stdin.read()", "[line for line in sys.stdin.readlines()]",
                     "[line for line in sys.stdin]", "list(x for x in sys.stdin)",
                     'sys.stdin.reconfigure(errors="strict")\n    json.load(sys.stdin)',
                     'sys.stdin.reconfigure(encoding="cp1251")\n    json.load(sys.stdin)',
                     'getattr(sys.stdin, "reconfigure")(encoding="ascii")\n    sys.stdin.read()'):
            with self.subTest(call=call):
                errors = self.errors('Run python -I "<skill-dir>/scripts/tool.py".', {"tool.py": head + f"    {call}\n"})
                self.assertEqual(len(errors), 1, errors)
                self.assertIn("stdin as UTF-8", errors[0])
        for lines in ("json.loads(sys.stdin.buffer.read())", "print(sys.stdin.isatty())",
                      'sys.stdin.reconfigure(encoding="utf-8-sig")\n    json.load(sys.stdin)',
                      'getattr(sys.stdin, "reconfigure", lambda **_: None)(encoding="utf-8-sig")\n    sys.stdin.read()'):
            with self.subTest(lines=lines):
                self.assertEqual(self.errors('Run python -I "<skill-dir>/scripts/tool.py".',
                                             {"tool.py": head + f"    {lines}\n"}), [])

    def test_bundled_scripts_keep_utf8_text_from_stdin(self):
        """The byte order mark is what Windows PowerShell puts in front of piped UTF-8 text."""
        text, sha = "Удаление И запись — «тест»", "a" * 40
        evidence = {"file": "a.py", "line": 1, "quote": text}
        candidate = {"id": "CR-001", "finder": "finder", "file": "a.py", "line": 1, "summary": text, "failure_scenario": text,
                     "priority": "P2", "category": "correctness",
                     "assessments": [{"reviewer": "verifier", "verdict": "CONFIRMED", "evidence": evidence}]}
        job = {"name": text, "conclusion": "success", "checkout": {"sha": sha, "parents": []}}
        run = {"repository": "o/r", "run_id": 1, "attempt": 1, "head_sha": sha}
        cases = (
            ("code-review", ["prepare_review_report.py", "--input", "-", "--compact"],
             {"verification_mode": "independent", "references_read": ["references/finder-and-verifier.md"],
              "convention_coverage": [], "candidates": [candidate]},
             lambda result: result["findings"][0]["summary"]),
            ("code-review", ["compare_review_numbers.py"],
             [{"location": text, "input": "x", "basis": "y", "expected": "1", "actual": "2"}],
             lambda result: result["mismatches"][0]["location"]),
            ("code-review", ["review_assets.py", "--expand", "-"],
             {"format": "review-assets/1", "action": "reuse", "memory": None, "common": {}, "file_from_path": False,
              "assets": [{"path": text}], "entry": None, "entry_uses_assets": False},
             lambda result: result["assets"][0]["path"]),
            ("review-retrospective", ["review_learning.py", "prepare", "--input", "-", "--task", text],
             {"schema_version": 1, "runs": [{"run_id": "r1", "task_id": text, "skill": "code-review"}]},
             lambda result: result["runs"][0]["task_id"]),
            ("monitor-ci", ["evaluate_outcome.py"],
             {"schema_version": 1, "expected": {**run, "required_jobs": [text]},
              "observed": {**run, "status": "completed", "jobs": [job]}},
             lambda result: text if result == {"outcome": "SUCCESS", "reasons": []} else result),
        )
        for skill, (name, *arguments), payload, read in cases:
            with self.subTest(script=name):
                result = subprocess.run(
                    [sys.executable, "-I", str(REPO_ROOT / "agent-plugins/skills" / skill / "scripts" / name), *arguments],
                    input=json.dumps(payload, ensure_ascii=False).encode("utf-8-sig"), capture_output=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(read(json.loads(result.stdout.decode("utf-8"))), text)

    def test_prose_that_mentions_python_and_a_path_is_not_a_call(self):
        body = "Requires python 3.10. Output of <skill-dir>/scripts/tool.py is JSON."
        self.assertEqual(self.errors(body, {"tool.py": GOOD}), [])

    def test_a_path_inside_another_skill_is_not_a_mention_but_a_relative_link_is(self):
        errors = self.errors("See ../beta/scripts/tool.py for nothing.", {"tool.py": GOOD})
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("not referenced", errors[0])
        self.assertEqual(self.errors("Intro.", {"tool.py": GOOD}, {"use.md": "Pipe to [t](../scripts/tool.py)."}), [])

    def test_the_encoding_rule_reads_code_not_comments_or_docstrings(self):
        commented = GOOD + 'if __name__ == "__main__":\n    print("x")  # reconfigure is not called\n'
        self.assertEqual(len(self.errors('Run python -I "<skill-dir>/scripts/tool.py".', {"tool.py": commented})), 1)
        library = '"""Usage: a library whose docs say if __name__ == "__main__" is not used."""\nimport json\n'
        self.assertEqual(self.errors('Run python -I "<skill-dir>/scripts/tool.py".', {"tool.py": library}), [])
        wrapped = GOOD + ('import sys\nif __name__ == "__main__":\n'
                          '    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")\n')
        self.assertEqual(self.errors('Run python -I "<skill-dir>/scripts/tool.py".', {"tool.py": wrapped}), [])

    def test_format_strings_are_not_drive_letters_but_real_paths_are(self):
        folder = self.root / "tree"
        folder.mkdir()
        (folder / "ok.py").write_text('print("%s:\\n" % 1)\nprint("%d:\\t%s" % (1, 2))\n', encoding="utf-8")
        self.assertEqual(validator.scan_local_paths(folder), [])
        (folder / "bad.py").write_text('PATH = "C:\\temp\\x"\nOTHER = "D:/work/x"\nTHIRD = "D:\\n\\proj"\n',
                                       encoding="utf-8")
        errors = validator.scan_local_paths(folder)
        self.assertEqual(sorted(error.split(":")[1] for error in errors), ["1", "2", "3"], errors)
        self.assertTrue(all("drive-letter path" in error for error in errors), errors)

    def test_a_shared_script_may_not_import_a_sibling_but_a_skill_script_may(self):
        shared = self.root / "shared"
        shared.mkdir()
        (shared / "tool.py").write_text(GOOD + "import helper\n", encoding="utf-8")
        (shared / "helper.py").write_text('"""Helper."""\n', encoding="utf-8")
        self.assertEqual(validator.script_contract_errors(shared / "tool.py", "shared/tool.py"), [])
        errors = validator.script_contract_errors(shared / "tool.py", "shared/tool.py", frozenset())
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("'helper'", errors[0])

    def test_a_module_inside_a_package_may_import_its_package(self):
        skill = self.skill('Run python -I "<skill-dir>/scripts/tool.py".', {"tool.py": GOOD + "import pkg\n"})
        package = self.root / "alpha" / "scripts" / "pkg"
        package.mkdir()
        (package / "__init__.py").write_text('"""Package."""\n', encoding="utf-8")
        (package / "mod.py").write_text('"""Module."""\nfrom pkg import other\n', encoding="utf-8")
        (package / "other.py").write_text('"""Other."""\n', encoding="utf-8")
        self.assertEqual(validator.validate_python_scripts(skill), [])

    def test_the_hooks_folder_gets_the_path_and_denylist_scan(self):
        roots = []
        original = validator.scan_local_paths
        validator.scan_local_paths = lambda root, denylist=(): roots.append(root.name) or original(root, denylist)
        try:
            validator.validate_repository(REPO_ROOT)
        finally:
            validator.scan_local_paths = original
        self.assertIn("hooks", roots)

    def test_repository_bundled_scripts_run_help_under_isolated_mode(self):
        scripts = sorted(path for path in (REPO_ROOT / "agent-plugins" / "skills").glob("*/scripts/**/*.py")
                         if "__pycache__" not in path.parts) + sorted(
            (REPO_ROOT / "agent-plugins" / "shared").rglob("*.py"))
        imported = {name for script in scripts
                    for name in validator.imported_modules(__import__("ast").parse(script.read_text(encoding="utf-8")))
                    if name != script.stem}
        for script in scripts:
            with self.subTest(script=script.relative_to(REPO_ROOT).as_posix()):
                result = subprocess.run([sys.executable, "-I", str(script), "--help"], capture_output=True,
                                        text=True, encoding="utf-8", timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                if script.stem not in imported:  # a library module used by a sibling has no command line
                    self.assertTrue(result.stdout.strip(), "--help printed nothing")


class SkillChainTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name)
        self.skills = self.repo / "agent-plugins" / "skills"

    def build(self, texts: dict[str, str], layout: dict[str, list[str]], references: dict[str, dict[str, str]] | None = None):
        for name, text in texts.items():
            directory = self.skills / name
            directory.mkdir(parents=True)
            (directory / "SKILL.md").write_text(f"---\nname: {name}\ndescription: x\n---\n{text}\n", encoding="utf-8")
            for ref, ref_text in (references or {}).get(name, {}).items():
                (directory / "references").mkdir(exist_ok=True)
                (directory / "references" / ref).write_text(ref_text, encoding="utf-8")
        (self.repo / "agent-plugins" / "marketplace-layout.json").write_text(
            json.dumps({p: {"description": p, "skills": s} for p, s in layout.items()}), encoding="utf-8")
        return skill_chains.audit(self.repo)

    def pairs(self, result):
        return {(r["from"], r["to"]): r["cross_plugin"] for r in result["edges"]}

    def test_names_in_code_spans_dollar_forms_and_links_are_edges(self):
        result = self.build(
            {"a": "Use `b`, then $c, then [d](../d/SKILL.md). Mention e in prose only.",
             "b": "", "c": "", "d": "", "e": ""},
            {"p": ["a", "b", "c", "d", "e"]})
        self.assertEqual(sorted(self.pairs(result)), [("a", "b"), ("a", "c"), ("a", "d")])

    def test_plugin_qualified_names_and_reference_files_count(self):
        result = self.build({"a": "Use `p:b`.", "b": "", "c": ""}, {"p": ["a", "b", "c"]},
                            references={"c": {"x.md": "See `a`."}})
        self.assertEqual(sorted(self.pairs(result)), [("a", "b"), ("c", "a")])

    def test_paths_unquoted_qualified_names_and_odd_backticks_are_handled(self):
        result = self.build(
            {"a": "See `../b/SKILL.md` and [c](../c) and [d](../d#x) and project:e. A stray ` mark of f.\n"
                  "Also `agent-plugins/skills/g` and `$h`. Not `scripts/b run` with spaces.",
             "b": "", "c": "", "d": "", "e": "", "f": "", "g": "", "h": ""},
            {"p": ["a", "b", "c", "d", "e", "f", "g", "h"]})
        self.assertEqual(sorted(t for _, t in self.pairs(result)), ["b", "c", "d", "e", "g", "h"])

    def test_self_mentions_and_unknown_names_are_ignored(self):
        result = self.build({"a": "`a` and `ghost`"}, {"p": ["a"]})
        self.assertEqual(result["edges"], [])

    def test_cross_plugin_edges_and_groups_are_reported(self):
        result = self.build({"a": "`b`", "b": "`a` `c`", "c": ""}, {"p": ["a", "b"], "q": ["c"]})
        self.assertEqual(self.pairs(result), {("a", "b"): False, ("b", "a"): False, ("b", "c"): True})
        self.assertEqual(result["groups"], [["a", "b"]])
        self.assertEqual([(r["from"], r["to"]) for r in result["cross_plugin"]], [("b", "c")])

    def test_a_skill_missing_from_the_layout_is_unlisted_and_its_edges_are_cross_plugin(self):
        result = self.build({"a": "`b`", "b": ""}, {"p": []})
        self.assertEqual(result["unlisted"], ["a", "b"])
        self.assertTrue(result["edges"][0]["cross_plugin"])

    def test_a_malformed_layout_gives_a_message_not_a_traceback(self):
        self.build({"a": ""}, {"p": ["a"]})
        layout = self.repo / "agent-plugins" / "marketplace-layout.json"
        script = REPO_ROOT / "scripts" / "skill_chains.py"
        for content in ('[]', '{"p": 5}', '{"p": {"skills": "a"}}'):
            with self.subTest(content=content):
                layout.write_text(content, encoding="utf-8")
                result = subprocess.run([sys.executable, str(script), "--repo", str(self.repo)],
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertNotIn("Traceback", result.stderr)

    def test_cli_prints_text_and_json_and_unreadable_repositories_exit_2(self):
        self.build({"a": "`b`", "b": ""}, {"p": ["a"], "q": ["b"]})
        script = REPO_ROOT / "scripts" / "skill_chains.py"
        base = [sys.executable, str(script), "--repo", str(self.repo)]
        text = subprocess.run(base, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(text.returncode, 0, text.stderr)
        self.assertIn("CROSS a (p) -> b (q)", text.stdout)
        data = subprocess.run([*base, "--json"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(json.loads(data.stdout)["edges"][0]["to"], "b")
        missing = subprocess.run([*base[:2], "--repo", str(self.repo / "nowhere")], capture_output=True, text=True)
        self.assertEqual(missing.returncode, 2)
        self.assertNotIn("Traceback", missing.stderr)

    def test_repository_report_only_names_real_skills_and_lists_every_skill_in_the_layout(self):
        result = skill_chains.audit(REPO_ROOT)
        existing = {path.name for path in (REPO_ROOT / "agent-plugins" / "skills").iterdir() if path.is_dir()}
        self.assertTrue(result["edges"])
        for row in result["edges"]:
            self.assertIn(row["from"], existing)
            self.assertIn(row["to"], existing)
        self.assertEqual(result["unlisted"], [])


if __name__ == "__main__":
    unittest.main()
