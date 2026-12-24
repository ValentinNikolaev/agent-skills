"""Exercise the reported-line failure and clean controls without real review data."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


SKILL = Path(__file__).resolve().parents[1] / "agent-plugins" / "skills" / "code-review"
HELPER = SKILL / "scripts" / "check_review_anchors.py"


class ReviewAnchorTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.source = Path(self.directory.name) / "PRIVATE-snapshot.txt"
        self.data = b"+ first\n-  marker\n+ other\n-  marker\nsnow: \xe9\x9b\xaa\n"
        self.source.write_bytes(self.data)
        self.pin = hashlib.sha256(self.data).hexdigest()

    def run_check(self, claims, *, raw=False, pin=None, extra_args=()):
        args = [sys.executable, "-I", str(HELPER), "--source", str(self.source)]
        if pin is not False:
            args += ["--sha256", self.pin if pin is None else pin]
        result = subprocess.run(
            [*args, *extra_args],
            input=claims if raw else json.dumps(claims).encode("utf-8"),
            capture_output=True,
            check=False,
        )
        for secret in (b"PRIVATE-snapshot", b"marker", b"PRIVATE-claim", b"snow"):
            self.assertNotIn(secret, result.stdout + result.stderr)
        return result

    def test_correct_physical_line_with_exact_substring(self):
        clean = [
            {"line": 1, "quote": "+ first"},
            {"line": 2, "quote": "-  marker"},
            {"line": 4, "quote": "  marker"},
            {"line": 5, "quote": "雪"},
        ]
        for ending in (b"\n", b"\r\n"):
            for trailing in (False, True):
                with self.subTest(ending=ending, trailing=trailing):
                    data = self.data.rstrip(b"\n").replace(b"\n", ending)
                    data += ending if trailing else b""
                    self.source.write_bytes(data)
                    result = self.run_check(clean, pin=hashlib.sha256(data).hexdigest())
                    self.assertEqual(result.returncode, 0)
                    self.assertEqual(json.loads(result.stdout), {"checked": 4, "mismatches": []})

    def test_unicode_separator_does_not_change_physical_line_numbers(self):
        clean = [{"line": 1, "quote": "target"}, {"line": 2, "quote": "next"}]
        wrong = [{"line": 2, "quote": "target"}, {"line": 3, "quote": "next"}]
        for ending in (b"\n", b"\r\n"):
            with self.subTest(ending=ending):
                data = "left\u2028target".encode("utf-8") + ending + b"next" + ending
                self.source.write_bytes(data)
                pin = hashlib.sha256(data).hexdigest()
                result = self.run_check(clean, pin=pin)
                self.assertEqual(result.returncode, 0)
                self.assertEqual(json.loads(result.stdout), {"checked": 2, "mismatches": []})
                result = self.run_check(wrong, pin=pin)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(json.loads(result.stdout), {"checked": 2, "mismatches": [1, 2]})

    def test_wrong_line_even_if_exact_quote_exists_elsewhere(self):
        claims = [
            {"line": 3, "quote": "-  marker"},
            {"line": 2, "quote": "-  marker"},
            {"line": 2, "quote": "- marker"},
            {"line": 1, "quote": "- first"},
            {"line": 6, "quote": "PRIVATE-claim"},
        ]
        result = self.run_check(claims)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout), {"checked": 5, "mismatches": [1, 3, 4, 5]})

    def test_missing_stale_and_malformed_pins(self):
        clean = [{"line": 1, "quote": "+ first"}]
        for pin in (False, "", "g" * 64, "PRIVATE-claim", "0" * 64):
            with self.subTest(pin=pin):
                self.assertEqual(self.run_check(clean, pin=pin).returncode, 2)
        self.source.write_bytes(self.data + b"\n")
        self.assertEqual(self.run_check(clean).returncode, 2)

    def test_invalid_claims_and_unknown_arguments(self):
        for claims in (
            [], {}, [{"line": 0, "quote": "marker"}], [{"line": True, "quote": "marker"}],
            [{"line": 1.0, "quote": "marker"}], [{"line": 1}], [{"quote": "marker"}],
            [{"line": 1, "quote": "\t "}], [{"line": 1, "quote": "+ first\n"}],
            [{"line": 2, "quote": "marker\r\n-"}], [{"line": 1, "quote": 1}],
            [{"line": 1, "quote": "+ first", "source": "PRIVATE-claim"}],
        ):
            with self.subTest(claims=claims):
                self.assertEqual(self.run_check(claims).returncode, 2)
        for raw in (b'[{"line":1,"line":2,"quote":"marker"}]', b'PRIVATE-claim', b'\xff'):
            self.assertEqual(self.run_check(raw, raw=True).returncode, 2)
        self.assertEqual(self.run_check([], extra_args=("--PRIVATE-claim",)).returncode, 2)

    def test_invalid_source(self):
        clean = [{"line": 1, "quote": "+ first"}]
        self.source.unlink()
        self.assertEqual(self.run_check(clean).returncode, 2)
        for data in (b"\xff", b"+ first\r- second"):
            self.source.write_bytes(data)
            self.assertEqual(self.run_check(clean, pin=hashlib.sha256(data).hexdigest()).returncode, 2)

    def test_verifier_and_controller_instructions_cover_final_anchors_and_fix_rechecks(self):
        verifier = (SKILL / "references" / "verify-review-claims.md").read_text(encoding="utf-8")
        controller = (SKILL / "references" / "report-contract.md").read_text(encoding="utf-8")
        for text, role in ((verifier, "Before verifier output"), (controller, "controllers recheck")):
            with self.subTest(role=role):
                for term in (role, "cited line", "exact substring", "numbered source", "fix rechecks",
                             "scripts/check_review_anchors.py"):
                    self.assertIn(term, text)
        self.assertIn("pinned supplied source", controller)

    def test_documented_stdin_contract_runs_and_rejects_stale_revision(self):
        verifier = (SKILL / "references" / "verify-review-claims.md").read_text(encoding="utf-8")
        controller = (SKILL / "references" / "report-contract.md").read_text(encoding="utf-8")
        sample = re.search(r"```json\n(\[\{[^\n]+\}\])\n```", verifier)
        self.assertIsNotNone(sample)
        claims = sample.group(1).encode("utf-8")
        self.assertEqual(json.loads(claims), [{"line": 1, "quote": "return value"}])
        self.assertIn("--source <trusted-snapshot> --sha256 <independent-SHA256>", verifier)
        for requirement in ("nonempty JSON array on stdin", "Check base/head separately",
                            "run independent revision/pin and anchor checks in the same round",
                            "inspect actual source", "verify findings, coverage", "and fixes"):
            self.assertIn(requirement, verifier)
        self.assertIn("CLI/stdin contract", controller)
        self.assertIn("Still inspect source, meaning, coverage and fixes", controller)
        self.source.write_bytes(b"return value\n")
        pin = hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.assertEqual(self.run_check(claims, raw=True, pin=pin).returncode, 0)
        self.source.write_bytes(b"return changed\n")
        self.assertEqual(self.run_check(claims, raw=True, pin=pin).returncode, 2)


if __name__ == "__main__":
    unittest.main()
