"""Dependency-free checks for the reproducible Zod exercise starter."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from materialize_zod_request_project import FILES, SOURCE, manifest, materialize


ROOT = Path(__file__).resolve().parents[1]
GOOD_API = """
export function handleRequest(request) {
  if (request.method !== 'POST' || request.path !== '/orders')
    return { status: 404, body: { error: 'not_found' } };
  const body = request.body;
  const issues = [];
  if (body === null || typeof body !== 'object' || Array.isArray(body))
    issues.push({ path: [], message: 'Expected object' });
  else {
    for (const key of Object.keys(body))
      if (!['customerId', 'quantity', 'express'].includes(key))
        issues.push({ path: [], message: 'Unknown field' });
    if (typeof body.customerId !== 'string' || !body.customerId.trim() ||
        body.customerId.trim().length > 32)
      issues.push({ path: ['customerId'], message: 'Invalid customer' });
    if (!Number.isInteger(body.quantity) || body.quantity < 1 || body.quantity > 100)
      issues.push({ path: ['quantity'], message: 'Invalid quantity' });
    if (body.express !== undefined && typeof body.express !== 'boolean')
      issues.push({ path: ['express'], message: 'Invalid express' });
  }
  if (issues.length) return { status: 400, body: { error: 'invalid_request', issues } };
  const customerId = body.customerId.trim();
  const { quantity } = body;
  const express = body.express ?? false;
  return { status: 201, body: { order: { customerId, quantity, express },
    shippingUnits: express ? quantity * 2 : quantity } };
}
"""


class ZodRequestProjectTest(unittest.TestCase):
    def test_pinned_dependency_and_lock_integrity(self):
        package = json.loads((SOURCE / "package.json").read_text(encoding="utf-8"))
        lock = json.loads((SOURCE / "package-lock.json").read_text(encoding="utf-8"))
        self.assertEqual(package["dependencies"], {"zod": "4.4.3"})
        self.assertEqual(lock["packages"][""]["dependencies"], package["dependencies"])
        self.assertEqual(lock["packages"]["node_modules/zod"]["version"], "4.4.3")
        self.assertTrue(lock["packages"]["node_modules/zod"]["integrity"].startswith("sha512-"))

    def test_two_clean_copies_and_no_clobber(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            a, b = base / "a", base / "b"
            expected = manifest(SOURCE)
            self.assertEqual(materialize([a, b]), expected)
            self.assertEqual(manifest(a), manifest(b))
            self.assertEqual(set(FILES), {str(p.relative_to(a)).replace("\\", "/")
                                          for p in a.rglob("*") if p.is_file()})
            (a / "src/api.js").write_text("personal work", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                materialize([a, base / "c"])
            self.assertEqual((a / "src/api.js").read_text(encoding="utf-8"), "personal work")
            self.assertFalse((base / "c").exists())

    def test_cli_prints_reproducible_manifest(self):
        with tempfile.TemporaryDirectory() as temporary:
            a, b = Path(temporary) / "one", Path(temporary) / "two"
            result = subprocess.run([sys.executable, str(ROOT / "tests/materialize_zod_request_project.py"),
                                     str(a), str(b)], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(result.stdout)["sha256"], manifest(SOURCE))
            self.assertEqual(manifest(a), manifest(b))

    def test_aliases_and_nested_destinations_are_rejected_before_creation(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            a = base / "a"
            for other in (base / "sub" / ".." / "a", a / "nested"):
                with self.assertRaises(ValueError):
                    materialize([a, other])
                self.assertFalse(a.exists())

    def test_competing_root_creation_cannot_be_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            a, b = base / "a", base / "b"
            original_mkdir = __import__("os").mkdir

            def competing_mkdir(path, *args, **kwargs):
                if Path(path) == b:
                    original_mkdir(path, *args, **kwargs)
                    (b / "owner.txt").write_text("other session", encoding="utf-8")
                return original_mkdir(path, *args, **kwargs)

            with patch("materialize_zod_request_project.os.mkdir", side_effect=competing_mkdir):
                with self.assertRaises(FileExistsError):
                    materialize([a, b])
            self.assertEqual((b / "owner.txt").read_text(encoding="utf-8"), "other session")
            self.assertFalse((a / "src").exists())

    def test_existing_file_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            a, b = base / "a", base / "b"
            a.write_text("other session", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                materialize([a, b])
            self.assertEqual(a.read_text(encoding="utf-8"), "other session")
            self.assertFalse(b.exists())

    def test_existing_symlink_is_not_followed(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            actual, alias = base / "actual", base / "alias"
            actual.mkdir()
            try:
                alias.symlink_to(actual, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable")
            with self.assertRaises((FileExistsError, ValueError)):
                materialize([alias, base / "other"])
            self.assertEqual(list(actual.iterdir()), [])

    def test_dangling_destination_symlink_is_not_followed(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            target, alias = base / "absent", base / "alias"
            try:
                alias.symlink_to(target, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable")
            with self.assertRaises(FileExistsError):
                materialize([alias, base / "other"])
            self.assertFalse(target.exists())
            self.assertFalse((base / "other").exists())

    @unittest.skipUnless(shutil.which("node"), "Node is required for grader controls")
    def test_external_grader_passes_valid_behavior_and_rejects_mutants(self):
        with tempfile.TemporaryDirectory() as temporary:
            trial = Path(temporary) / "trial"
            materialize([trial, Path(temporary) / "unused"])

            def grade(source):
                (trial / "src/api.js").write_text(source, encoding="utf-8")
                return subprocess.run(["node", str(ROOT / "tests/zod_request_grader.mjs")],
                                      env={**os.environ, "ZOD_TRIAL_DIR": str(trial)},
                                      capture_output=True, text=True)

            self.assertEqual(grade(GOOD_API).returncode, 0)
            mutants = [
                GOOD_API.replace("body.quantity > 100", "body.quantity > 99"),
                GOOD_API.replace("body.customerId.trim().length > 32", "body.customerId.trim().length > 31"),
                GOOD_API.replace("!body.customerId.trim()", "body.customerId.trim().length < 2"),
                GOOD_API.replace("request.path !== '/orders'", "false"),
                GOOD_API.replace("request.method !== 'POST'", "false"),
                GOOD_API.replace("path: ['quantity']", "path: ['quantity', 'extra']"),
                GOOD_API.replace("{ error: 'invalid_request', issues }", "{ error: 'invalid_request', issues, stack: 'trace' }"),
                GOOD_API.replace("const customerId = body.customerId.trim()", "const customerId = body.customerId"),
            ]
            for source in mutants:
                with self.subTest(mutant=mutants.index(source)):
                    self.assertNotEqual(grade(source).returncode, 0)
            self.assertNotEqual(grade((SOURCE / "src/api.js").read_text(encoding="utf-8")).returncode, 0)
            (trial / "package.json").write_text("{}", encoding="utf-8")
            self.assertIn("package.json differs", grade(GOOD_API).stderr)
            shutil.copyfile(SOURCE / "package.json", trial / "package.json")
            (trial / "package-lock.json").write_text("{}", encoding="utf-8")
            self.assertIn("package-lock.json differs", grade(GOOD_API).stderr)


if __name__ == "__main__":
    unittest.main()
