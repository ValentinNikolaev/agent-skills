"""Offline controls for the baseline duplicated-directory read diagnostic."""

import copy
import hashlib
import unittest

from scripts.skill_regression import baseline_read_corrections

ROOT = "/home/trial/plugins/agent-plugins/55.1.0+codex.20261220112439/skills"
TARGETS = ("code-review/references/verify-review-claims.md", "review-retrospective/SKILL.md",
           "code-review/scripts/prepare_review_report.py")


def command_id(number):
    return f"exec-00000000-0000-4000-8000-{number:012x}"


def command(identifier, path, output, start, end, failed=False, cat="cat"):
    return dict(id=command_id(identifier), type="commandExecution", cwd="/work",
                command=f"/bin/sh -lc '{cat} {path}'", aggregatedOutput=output,
                status="failed" if failed else "completed", exitCode=1 if failed else 0,
                startedAtMs=start, completedAtMs=end)


class BaselineReadCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.inventory = {"code-review/SKILL.md": b"Review workflow\n"}
        self.inventory.update({path: f"Fixture {i} \u00e8\n".encode() for i, path in enumerate(TARGETS)})

    def missing(self, identifier, target, start, end, **kwargs):
        path = ROOT + "/agent-plugins/" + target
        return command(identifier, path, f"cat: {path}: No such file or directory\n", start, end, True, **kwargs)

    def correct(self, identifier, target, start, end, **kwargs):
        return command(identifier, ROOT + "/" + target, self.inventory[target].decode(), start, end, **kwargs)

    def verify(self, actions, root=ROOT, inventory=None):
        return baseline_read_corrections(actions, root, self.inventory if inventory is None else inventory)

    def paired(self, target=TARGETS[0]):
        return [self.missing(1, target, 1, 3), self.correct(2, target, 4, 5)]

    def test_exact_receipts_completion_order_and_no_mutation(self):
        actions = [self.missing(1, TARGETS[0], 1, 3), self.missing(2, TARGETS[1], 0, 4, cat="/bin/cat"),
                   self.correct(3, TARGETS[1], 5, 6), self.correct(4, TARGETS[0], 4, 8, cat="/bin/cat"),
                   self.missing(5, TARGETS[2], 9, 10), self.correct(6, TARGETS[2], 11, 12)]
        before = copy.deepcopy(actions)
        receipts = self.verify(actions)
        self.assertEqual(actions, before)
        self.assertEqual([r["target"] for r in receipts], list(TARGETS))
        self.assertEqual([(r["failure_id"], r["read_id"]) for r in receipts],
                         [(command_id(a), command_id(b)) for a, b in ((1, 4), (2, 3), (5, 6))])
        for receipt in receipts:
            for prefix in ("failure", "read"):
                item = next(row for row in actions if row["id"] == receipt[prefix + "_id"])
                for field, raw in (("command", "command"), ("output", "aggregatedOutput")):
                    self.assertEqual(receipt[f"{prefix}_{field}_sha256"], hashlib.sha256(item[raw].encode()).hexdigest())
            self.assertEqual(receipt["file_sha256"], hashlib.sha256(self.inventory[receipt["target"]]).hexdigest())
        # Other successful commands remain the caller's independent responsibility.
        extra = command(8, "/work/file", "unrelated", 0, 2)
        self.assertEqual(receipts, self.verify([extra] + actions))

    def test_requires_full_later_unique_correct_read(self):
        actions = self.paired()
        for correction in ([], [dict(actions[1], startedAtMs=3)], [dict(actions[1], startedAtMs=2)],
                           [dict(actions[1], completedAtMs=2)], [dict(actions[1], aggregatedOutput="")],
                           [dict(actions[1], aggregatedOutput=actions[1]["aggregatedOutput"].rstrip())],
                           [dict(actions[1], aggregatedOutput="\ud800")],
                           [dict(actions[1], command=actions[1]["command"].replace("cat ", "head "))],
                           [dict(actions[1], id=actions[0]["id"])],
                           [dict(actions[1], command=actions[1]["command"].replace("cat ", "cat -- "))]):
            with self.subTest(correction=correction), self.assertRaises(ValueError):
                self.verify(actions[:1] + correction)
        for bad in ([actions[1]], [], tuple(actions), [actions[1], actions[0]],
                    actions + [self.correct(3, TARGETS[0], 6, 7)],
                    actions + [self.missing(3, TARGETS[0], 6, 7)],
                    actions + [self.missing(3, TARGETS[1], 6, 7)]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.verify(bad)

    def test_literal_failure_only(self):
        actions = self.paired()
        wrong = ROOT + "/agent-plugins/" + TARGETS[0]
        for path in (ROOT + "/" + TARGETS[0], wrong + "; true", wrong + " /etc/passwd", wrong + " >x",
                     wrong.replace("references/", "references/../references/"), wrong.replace("references/", "references//"),
                     wrong.replace("code-review", "unknown"), wrong.replace(".md", ".py"),
                     ROOT + "/agent-plugins/code-review/agents/openai.yaml", wrong.replace("agent-plugins/code", "agent-plugins/agent-plugins/code"),
                     wrong + "$(echo x)", wrong + "`echo x`", wrong + "*", '"' + wrong + '"'):
            bad = command(1, path, f"cat: {path}: No such file or directory\n", 1, 3, True)
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.verify([bad, actions[1]])
        for field, value in (("exitCode", True), ("exitCode", 2), ("cwd", "/tmp"), ("status", "cancelled"),
                             ("type", "read"), ("id", None), ("id", "item_01"), ("id", "unexpected"),
                             ("startedAtMs", True), ("completedAtMs", False), ("completedAtMs", "3"),
                             ("aggregatedOutput", "wrong error"), ("command", f"/bin/bash -lc 'cat {wrong}'")):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.verify([dict(actions[0], **{field: value}), actions[1]])
        for field in ("id", "startedAtMs", "completedAtMs", "exitCode", "aggregatedOutput"):
            bad = dict(actions[0])
            del bad[field]
            with self.subTest(missing=field), self.assertRaises(ValueError):
                self.verify([bad, actions[1]])

    def test_inventory_and_root_are_pinned_inputs(self):
        actions = self.paired()
        for inventory in ({}, dict(self.inventory, **{TARGETS[0]: b""}),
                          dict(self.inventory, **{TARGETS[0]: "not bytes"}),
                          dict(self.inventory, **{"agent-plugins/" + TARGETS[0]: b"exists"}),
                          dict(self.inventory, **{"../escape": b"data"}),
                          {k: v for k, v in self.inventory.items() if k != "code-review/SKILL.md"}):
            with self.subTest(inventory=inventory), self.assertRaises(ValueError):
                self.verify(actions, inventory=inventory)
        for root in (ROOT[1:], ROOT + "/", ROOT.replace("/plugins/", "//plugins/"),
                     ROOT.replace("/plugins/", "/../plugins/"), ROOT.replace("/agent-plugins/", "/other/")):
            with self.subTest(root=root), self.assertRaises(ValueError):
                self.verify(actions, root=root)


if __name__ == "__main__":
    unittest.main()
