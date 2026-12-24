"""Offline regression tests for the documentation audit helper."""

from collections import Counter
from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "agent-plugins" / "skills" / "audit-docs" / "scripts" / "check_docs.py"
)
spec = importlib.util.spec_from_file_location("audit_docs_check", SCRIPT)
audit = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = audit
spec.loader.exec_module(audit)


class DocumentationAuditTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def scan(self, *args):
        output = io.StringIO()
        with redirect_stdout(output):
            status = audit.main([
                "--repo-root", str(self.root), "--format", "json",
                "--fail-on", "warning", *args,
            ])
        return status, json.loads(output.getvalue())

    def test_heading_separators_duplicate_suffixes_and_explicit_ids(self):
        self.write("target.md", (
            "## AI / LLM Security\n"
            "## API / Integration Testing\n"
            "## AI / LLM Security\n"
            "## A--B\n"
            "## A  B\n"
            "## A-B\n"
            "<a id='custom-ID'></a>\n"
            "```markdown\n## Hidden Heading\n```\n"
            "    ## Indented Heading\n"
        ))
        valid = [
            "ai--llm-security", "api--integration-testing", "ai--llm-security-1",
            "a--b", "a--b-1", "a-b", "custom-ID", "L8-L11",
        ]
        invalid = [
            "ai-llm-security", "api-integration-testing", "ai--llm-security-2",
            "hidden-heading", "indented-heading", "common-anti-patterns", "L12",
        ]
        self.write("source.md", "".join(
            f"[Link](target.md#{fragment})\n" for fragment in valid + invalid
        ))
        status, result = self.scan("source.md")
        self.assertEqual(status, 1)
        self.assertEqual([
            (finding["code"], finding["line"], finding["target"])
            for finding in result["findings"]
        ], [
            ("BROKEN_ANCHOR", line, fragment)
            for line, fragment in enumerate(invalid, len(valid) + 1)
        ])

    def test_anchor_cache_is_lazy_shared_and_fresh_per_scan(self):
        first = self.write("first.md", (
            "# Local Heading\n"
            "[Self](#local-heading)\n"
            "[Target](shared.md#shared-heading)\n"
            "[Again](shared.md#L1)\n"
            "[No fragment](plain.md)\n"
        ))
        second = self.write("second.md", (
            "[Target](./shared.md#shared-heading)\n"
            "[Other source](first.md#local-heading)\n"
        ))
        shared = self.write("shared.md", "# Shared Heading\n")
        self.write("plain.md", "# Unlinked Heading\n")
        scan_args = ("first.md", "second.md")
        with (
            patch.object(audit, "read_lines", wraps=audit.read_lines) as reads,
            patch.object(audit, "github_anchors", wraps=audit.github_anchors) as anchors,
            patch.object(audit, "prose_lines", wraps=audit.prose_lines) as prose,
        ):
            status, result = self.scan(*scan_args)
            self.assertEqual(status, 0)
            self.assertEqual(result["findings"], [])
            self.assertEqual(result["scanned_files"], ["first.md", "second.md"])
            self.assertEqual(Counter(call.args[0] for call in reads.call_args_list),
                             Counter({first: 1, second: 1, shared: 1}))
            self.assertEqual(anchors.call_count, 2)
            self.assertEqual(prose.call_count, 3)

            self.write("shared.md", "# Replaced Heading\n")
            status, result = self.scan(*scan_args)
            self.assertEqual(status, 1)
            self.assertEqual([
                (finding["path"], finding["target"]) for finding in result["findings"]
            ], [("first.md", "shared-heading"), ("second.md", "shared-heading")])
            self.assertEqual(anchors.call_count, 4)

    def test_soft_wrapped_links_preserve_adjacent_plain_paths_and_index_coverage(self):
        self.write("docs/index.md", (
            "# Index\n"
            "missing/before.py [External at commit\n"
            "`abc123`](https://github.com/Mte90/example/SKILL.md) missing/after.py\n"
            "[Existing local\n"
            "target](target.md#exists)\n"
            "[Broken anchor\n"
            "target](target.md#missing)\n"
            "[Broken local\n"
            "target](absent/file.md)\n"
            "[External label\n"
            "`abc123`\n"
            "end](https://github.com/Mte90/example/SKILL.md)\n"
        ))
        self.write("docs/target.md", "# Exists\n")
        status, result = self.scan("docs", "--index", "docs/index.md")
        self.assertEqual(status, 1)
        self.assertEqual([
            (finding["code"], finding["line"], finding["target"])
            for finding in result["findings"]
        ], [
            ("BROKEN_LINK", 8, "absent/file.md"),
            ("MISSING_PLAIN_PATH", 2, "missing/before.py"),
            ("MISSING_PLAIN_PATH", 3, "missing/after.py"),
            ("BROKEN_ANCHOR", 6, "missing"),
        ])

    def test_wrapped_links_do_not_cross_paragraphs_or_excluded_code(self):
        self.write("source.md", (
            "[Unclosed missing/one.py\n"
            "\n"
            "end](missing/two.py)\n"
            "[Unclosed missing/three.py\n"
            "```text\n"
            "ignored](missing/code.py)\n"
            "```\n"
            "end](missing/four.py)\n"
            "[Unclosed missing/five.py\n"
            "    ignored](missing/indented.py)\n"
            "end](missing/six.py)\n"
            "[Malformed missing/seven.py\n"
            "end](missing/eight.py\n"
            "[Another local](missing/nine.md)\n"
            "[Unclosed missing/ten.py\n"
            "# Heading](missing/eleven.py)\n"
            "- [Unclosed missing/twelve.py\n"
            "- end](missing/thirteen.py)\n"
        ))
        status, result = self.scan("source.md")
        self.assertEqual(status, 1)
        self.assertEqual([
            (finding["code"], finding["line"], finding["target"])
            for finding in result["findings"]
        ], [
            ("BROKEN_LINK", 14, "missing/nine.md"),
            ("MISSING_PLAIN_PATH", 1, "missing/one.py"),
            ("MISSING_PLAIN_PATH", 3, "missing/two.py"),
            ("MISSING_PLAIN_PATH", 4, "missing/three.py"),
            ("MISSING_PLAIN_PATH", 8, "missing/four.py"),
            ("MISSING_PLAIN_PATH", 9, "missing/five.py"),
            ("MISSING_PLAIN_PATH", 11, "missing/six.py"),
            ("MISSING_PLAIN_PATH", 12, "missing/seven.py"),
            ("MISSING_PLAIN_PATH", 13, "missing/eight.py"),
            ("MISSING_PLAIN_PATH", 15, "missing/ten.py"),
            ("MISSING_PLAIN_PATH", 16, "missing/eleven.py"),
            ("MISSING_PLAIN_PATH", 17, "missing/twelve.py"),
            ("MISSING_PLAIN_PATH", 18, "missing/thirteen.py"),
        ])

    def test_wrapped_links_respect_quote_and_thematic_boundaries(self):
        cases = [
            ("Check [draft missing/keep.py\n> excerpt](absent.md)\n", "MISSING_PLAIN_PATH"),
            ("> [two\n> lines](absent.md)\n", "BROKEN_LINK"),
            ("> [two\nlines](absent.md)\n", "BROKEN_LINK"),
            ("> [two\nlines\n> more](absent.md)\n", "BROKEN_LINK"),
            ("> > [two\nlines\n> > more](absent.md)\n", "BROKEN_LINK"),
            ("> > [two\n> lines\n> > more](absent.md)\n", "BROKEN_LINK"),
            ("> [draft missing/keep.py\nlazy text\n>> excerpt](absent.md)\n", "MISSING_PLAIN_PATH"),
            ("> [draft missing/keep.py\n\nend](absent.md)\n", "MISSING_PLAIN_PATH"),
            ("> [draft missing/keep.py\n- end](absent.md)\n", "MISSING_PLAIN_PATH"),
            ("> Check [draft missing/keep.py\n>\n> excerpt](absent.md)\n", "MISSING_PLAIN_PATH"),
            ("> Check [draft missing/keep.py\n>> excerpt](absent.md)\n", "MISSING_PLAIN_PATH"),
            ("[draft missing/keep.py\n_ _ _\nend](absent.md)\n", "MISSING_PLAIN_PATH"),
            ("[draft missing/keep.py\n* * *\nend](absent.md)\n", "MISSING_PLAIN_PATH"),
        ]
        for content, code in cases:
            with self.subTest(content=content):
                self.write("source.md", content)
                status, result = self.scan("source.md")
                self.assertEqual(status, 1)
                self.assertEqual([(f["code"], f["line"], f["target"]) for f in result["findings"]], [
                    (code, 1, "absent.md" if code == "BROKEN_LINK" else "missing/keep.py")
                ])

    def test_wrapped_links_respect_backslash_parity(self):
        cases = [
            ("See \\[draft missing/keep.py\nend](absent.md)\n", [("MISSING_PLAIN_PATH", 1, "missing/keep.py")]),
            ("See \\\\[draft\nend](absent.md)\n", [("BROKEN_LINK", 1, "absent.md")]),
            ("[See missing/keep.py and \\[example](https://example.org)\n", []),
            ("[See missing/keep.py and \\[example\nend](https://example.org)\n", []),
            ("[See missing/keep.py and \\]example\nend](https://example.org)\n", []),
            ("[See missing/keep.py and \\\\[example\nend](https://example.org)\n", [("MISSING_PLAIN_PATH", 1, "missing/keep.py")]),
        ]
        for content, expected in cases:
            with self.subTest(content=content):
                self.write("source.md", content)
                status, result = self.scan("source.md")
                self.assertEqual(status, int(bool(expected)))
                self.assertEqual([(f["code"], f["line"], f["target"]) for f in result["findings"]], expected)

    def test_wrapped_links_distinguish_numeric_text_from_new_list_items(self):
        cases = [
            ("[version\n2. feature](absent.md)\n", "BROKEN_LINK"),
            ("[version\n2) feature](absent.md)\n", "BROKEN_LINK"),
            ("[version missing/keep.py\n1. feature](absent.md)\n", "MISSING_PLAIN_PATH"),
            ("1. [draft missing/keep.py\n2. end](absent.md)\n", "MISSING_PLAIN_PATH"),
            ("1) [draft missing/keep.py\n2) end](absent.md)\n", "MISSING_PLAIN_PATH"),
        ]
        for content, code in cases:
            with self.subTest(content=content):
                self.write("source.md", content)
                status, result = self.scan("source.md")
                self.assertEqual(status, 1)
                self.assertEqual([(f["code"], f["line"], f["target"]) for f in result["findings"]], [
                    (code, 1, "absent.md" if code == "BROKEN_LINK" else "missing/keep.py")
                ])

    def test_setext_underlines_interrupt_wrapped_labels(self):
        for marker in ("=", "===", "-", "--", "---"):
            with self.subTest(marker=marker):
                self.write("source.md", f"[draft missing/keep.py\n{marker}\nend](https://example.org)\n")
                status, result = self.scan("source.md")
                self.assertEqual(status, 1)
                self.assertEqual([(f["code"], f["line"], f["target"]) for f in result["findings"]], [
                    ("MISSING_PLAIN_PATH", 1, "missing/keep.py")
                ])
        self.write("source.md", "[draft missing/keep.py\n`===`\nend](https://example.org)\n")
        self.assertEqual(self.scan("source.md")[1]["findings"], [])

    def test_table_cells_and_rows_bound_wrapped_labels(self):
        cases = [
            ("| Title | Note |\n| --- | --- |\n| [draft missing/keep.py | status |\n| end](https://example.org) | detail |\n",
             [("MISSING_PLAIN_PATH", 3, "missing/keep.py")]),
            ("|| Note |\n| --- | --- |\n| [draft missing/keep.py | status |\n| end](https://example.org) | detail |\n",
             [("MISSING_PLAIN_PATH", 3, "missing/keep.py")]),
            ("> | Title | Note |\n> | --- | --- |\n> | [draft missing/keep.py | status |\n> | end](https://example.org) | detail |\n",
             [("MISSING_PLAIN_PATH", 3, "missing/keep.py")]),
            ("| Title | Note |\n  | --- | --- |\n | [draft missing/keep.py | status |\n   | end](https://example.org) | detail |\n",
             [("MISSING_PLAIN_PATH", 3, "missing/keep.py")]),
            ("  | Title | Note |\n| --- | --- |\n| [draft missing/keep.py | status |\n| end](https://example.org) | detail |\n",
             [("MISSING_PLAIN_PATH", 3, "missing/keep.py")]),
            ("   | Title | Note |\n  | --- | --- |\n| [draft missing/keep.py | status |\n| end](https://example.org) | detail |\n",
             [("MISSING_PLAIN_PATH", 3, "missing/keep.py")]),
            ("- | Title | Note |\n  | --- | --- |\n  | [draft missing/keep.py | status |\n  | end](https://example.org) | detail |\n",
             [("MISSING_PLAIN_PATH", 3, "missing/keep.py")]),
            ("| Title | Note |\n| --- | --- |\n| [draft missing/keep.py | end](https://example.org) |\n",
             [("MISSING_PLAIN_PATH", 3, "missing/keep.py")]),
            ("| [draft missing/keep.py | end](https://example.org) |\n| --- | --- |\n",
             [("MISSING_PLAIN_PATH", 1, "missing/keep.py")]),
            ("| Title | Note |\n| --- | --- |\n| [draft missing/keep.py |(https://example.org) |\n",
             [("MISSING_PLAIN_PATH", 3, "missing/keep.py")]),
            ("| Title | Note |\n| --- | --- |\n| [draft missing/keep.py](https://example.org) | detail |\n",
             []),
            ("| Title | Note |\n| --- | --- |\n| [draft](absent.md) | detail |\n",
             [("BROKEN_LINK", 3, "absent.md")]),
            ("> | Title | Note |\n> | --- | --- |\n> | [draft](absent.md) | detail |\n",
             [("BROKEN_LINK", 3, "absent.md")]),
            ("- | Title | Note |\n  | --- | --- |\n  | [draft](absent.md) | detail |\n",
             [("BROKEN_LINK", 3, "absent.md")]),
            ("| Title |\n| --- |\n| [draft missing/keep.py |\n| end](https://example.org) |\n",
             [("MISSING_PLAIN_PATH", 3, "missing/keep.py")]),
            ("[draft missing/keep.py | status\nend](https://example.org)\n", []),
            ("[draft missing/keep.py\nend](https://example.org)\n", []),
            ("[draft missing/keep.py\n--- | ---\nend](https://example.org)\n", []),
            ("- [draft missing/keep.py\n  end](https://example.org)\n", []),
            ("> | Title | Note |\n| --- | --- |\n[draft missing/keep.py\nend](https://example.org)\n", []),
            ("| Title | Note |\n| --- | --- |\n| [draft missing/keep.py \\| status](https://example.org) | detail |\n", []),
            ("| Title | Note |\n| --- | --- |\n| row | detail |\n# Heading\n[draft missing/keep.py\nend](https://example.org)\n", []),
            ("[draft missing/keep.py\n| `---` | --- |\nend](https://example.org)\n", []),
        ]
        for content, expected in cases:
            with self.subTest(content=content):
                self.write("source.md", content)
                status, result = self.scan("source.md")
                self.assertEqual(status, int(bool(expected)))
                self.assertEqual([(f["code"], f["line"], f["target"]) for f in result["findings"]], expected)

    def test_prose_checks_keep_line_numbers_and_index_coverage(self):
        self.write("docs/index.md", (
            "# Index\n"
            "[Target](target.md#exists)\n"
            "```text\n"
            "[Ignored](missing.md)\n"
            "forbidden missing/example.py\n"
            "```\n"
            "`forbidden missing/example.py`\n"
            "    forbidden missing/example.py\n"
            "forbidden missing/example.py\n"
        ))
        self.write("docs/target.md", "# Exists\n")
        self.write("docs/orphan.md", "# Orphan\n")
        before = {path: path.read_bytes() for path in self.root.rglob("*") if path.is_file()}
        status, result = self.scan("docs", "--index", "docs/index.md", "--prohibited-regex", "forbidden")
        self.assertEqual(status, 1)
        self.assertEqual([
            (finding["code"], finding["path"], finding["line"])
            for finding in result["findings"]
        ], [
            ("MISSING_PLAIN_PATH", "docs/index.md", 9),
            ("PROHIBITED_PATTERN", "docs/index.md", 9),
            ("INDEX_ORPHAN", "docs/orphan.md", 1),
        ])
        after = {path: path.read_bytes() for path in self.root.rglob("*") if path.is_file()}
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
