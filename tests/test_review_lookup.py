"""Offline controls for the narrowly scoped missing-helper diagnostic."""

import copy
import hashlib
import unittest

from scripts.skill_regression import lookup_receipt


ROOT = "/home/trial/plugins/agent-plugins/55.1.0/skills/code-review"
NAME = "verify_review_claims.py"
PATH = f"{ROOT}/scripts/{NAME}"
REFERENCE = "references/verify-review-claims.md"


class ReviewLookupTests(unittest.TestCase):
    def setUp(self):
        self.item = {
            "id": "item_15",
            "type": "commandExecution",
            "command": f"/bin/sh -lc 'cat {PATH}'",
            "cwd": "/work",
            "status": "failed",
            "exitCode": 1,
            "aggregatedOutput": f"cat: {PATH}: No such file or directory\n",
        }
        self.inventories = [
            {
                "SKILL.md": b"Read references/verify-review-claims.md",
                REFERENCE: b"Verify review claims",
                "scripts/prepare_review_report.py": b"# Parser",
            },
            {
                "SKILL.md": b"Verify review claims independently",
                REFERENCE: b"Verify each review claim",
                "scripts/prepare_review_report.py": b"# Parser",
            },
        ]

    def check(self, item=None, root=ROOT, inventories=None):
        return lookup_receipt(
            self.item if item is None else item,
            root,
            self.inventories if inventories is None else inventories,
        )

    def test_receipt_is_exact_and_stable(self):
        receipt = self.check()
        self.assertEqual(set(receipt), {
            "path", "reference", "id", "command_sha256", "output_sha256", "manifest_sha256",
        })
        self.assertEqual(receipt["path"], PATH)
        self.assertEqual(receipt["reference"], REFERENCE)
        self.assertEqual(receipt["id"], self.item["id"])
        for field, raw in (("command_sha256", "command"), ("output_sha256", "aggregatedOutput")):
            self.assertEqual(receipt[field], hashlib.sha256(self.item[raw].encode()).hexdigest())
        self.assertEqual(len(receipt["manifest_sha256"]), 2)
        self.assertNotEqual(*receipt["manifest_sha256"])
        reordered = [dict(reversed(list(inventory.items()))) for inventory in self.inventories]
        self.assertEqual(receipt, self.check(inventories=reordered))
        self.assertEqual(receipt["manifest_sha256"][::-1],
                         self.check(inventories=self.inventories[::-1])["manifest_sha256"])
        changed = copy.deepcopy(self.inventories)
        changed[0][REFERENCE] += b"\n"
        self.assertNotEqual(receipt["manifest_sha256"][0],
                            self.check(inventories=changed)["manifest_sha256"][0])
        command = {**self.item, "command": f"/bin/sh -lc '/bin/cat {PATH}'"}
        self.assertEqual(self.check(command)["path"], PATH)
        self.assertNotEqual(self.check(command)["command_sha256"], receipt["command_sha256"])

    def test_alias_is_derived_from_both_inventories(self):
        reference = "references/review-cost-examples.md"
        path = ROOT + "/scripts/review_cost_examples.py"
        inventories = [{**inventory, reference: b"Examples"} for inventory in self.inventories]
        item = {**self.item, "command": f"/bin/sh -lc 'cat {path}'",
                "aggregatedOutput": f"cat: {path}: No such file or directory\n"}
        self.assertEqual(self.check(item, inventories=inventories)["reference"], reference)
        del inventories[1][reference]
        with self.assertRaises(ValueError):
            self.check(item, inventories=inventories)

    def test_only_exact_failed_command_receipt(self):
        for field, values in {
            "id": (None, "", 42, "two words"),
            "type": ("fileRead", "command_execution"),
            "status": ("completed", "inProgress"),
            "cwd": ("/work/", "/tmp"),
            "exitCode": (True, 1.0, "1", 0, 2),
            "aggregatedOutput": ("", self.item["aggregatedOutput"].rstrip(),
                                 self.item["aggregatedOutput"] + "extra\n",
                                 f"cat: {PATH}: Permission denied\n"),
        }.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    self.check({**self.item, field: value})
            missing = self.item.copy()
            del missing[field]
            with self.subTest(missing=field), self.assertRaises(ValueError):
                self.check(missing)

    def test_only_one_literal_command_and_path(self):
        for command in (
            f"cat {PATH}", f"/bin/sh -c 'cat {PATH}'", f"/bin/sh -lc \"cat {PATH}\"",
            f"/bin/sh -lc 'cat {PATH}; true'", f"/bin/sh -lc 'cat {PATH} > /dev/null'",
            f"/bin/sh -lc 'cat {PATH} {PATH}'", f"/bin/sh -lc 'cat -- {PATH}'",
            f"/bin/sh -lc 'cat {PATH}\\n'", f"/bin/sh -lc 'cat {PATH}\n'",
            f"/bin/sh -lc 'cat $({PATH})'", f"/bin/sh -lc 'cat {ROOT}/scripts/*.py'",
        ):
            with self.subTest(command=command), self.assertRaises(ValueError):
                self.check({**self.item, "command": command})
        for path in (
            f"{ROOT}/scripts/../scripts/{NAME}", f"{ROOT}/references/{NAME}",
            f"{ROOT}/scripts//{NAME}", f"{ROOT}/scripts/other/{NAME}",
            f"{ROOT}/scripts/random_guess.py", f"{ROOT}/scripts/verify-review-claims.py",
            f"{ROOT}/scripts/verify_review_claims.txt", f"/tmp/scripts/{NAME}",
        ):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.check({**self.item, "command": f"/bin/sh -lc 'cat {path}'",
                            "aggregatedOutput": f"cat: {path}: No such file or directory\n"})
        for root in (ROOT[1:], ROOT + "/", ROOT.replace("/plugins/", "/plugins/../plugins/"),
                     ROOT.replace("/plugins/", "//plugins/"), ROOT.replace("code-review", "other")):
            with self.subTest(root=root), self.assertRaises(ValueError):
                self.check(root=root)

    def test_both_pinned_inventories_must_exclude_name_and_include_reference(self):
        for arm in range(2):
            for action in ("add_helper", "mention_helper", "remove_reference", "remove_skill",
                           "remove_report", "unsafe_path", "invalid_data", "nested_name"):
                inventories = copy.deepcopy(self.inventories)
                inventory = inventories[arm]
                if action == "add_helper":
                    inventory[f"scripts/{NAME}"] = b""
                elif action == "mention_helper":
                    inventory["SKILL.md"] += NAME.encode()
                elif action == "remove_reference":
                    del inventory[REFERENCE]
                elif action == "remove_skill":
                    del inventory["SKILL.md"]
                elif action == "remove_report":
                    del inventory["scripts/prepare_review_report.py"]
                elif action == "unsafe_path":
                    inventory["scripts/../other.md"] = b""
                elif action == "invalid_data":
                    inventory[REFERENCE] = "not bytes"
                else:
                    inventory[f"other/{NAME}"] = b""
                with self.subTest(arm=arm, action=action), self.assertRaises(ValueError):
                    self.check(inventories=inventories)
        for inventories in ([], self.inventories[:1], self.inventories * 2, tuple(self.inventories)):
            with self.subTest(inventories=inventories), self.assertRaises(ValueError):
                self.check(inventories=inventories)


if __name__ == "__main__":
    unittest.main()
