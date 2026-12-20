"""Regression checks for the locked writing trial. No model or network access."""

import hashlib
import runpy
import tempfile
import unittest
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "docs/experiments/writing-v55"
trial = runpy.run_path(str(FOLDER / "replay.py"))


class WritingReplayTests(unittest.TestCase):
    def setUp(self):
        self.rules, self.rows = trial["load"]()

    def replay(self):
        return trial["replay"](self.rules, self.rows)

    def test_reference_and_opposite_repeat_outcomes(self):
        result = self.replay()
        self.assertEqual(result["agreements"], 44)
        self.assertEqual(result["controls"], {
            "quantity": "011!", "responsibility": "100!", "qualification": "100!",
        })
        arms = result["arms"]
        self.assertEqual(set(arms), {"source", "full", "short", "plain"})
        for name, target, holdout, passed, edited, repeats in [
            ("source", 11, 5, 4, 0, []),
            ("full", 23, 12, 11, 4, [12, 11]),
            ("short", 23, 12, 11, 4, [11, 12]),
            ("plain", 22, 12, 10, 5, [11, 11]),
        ]:
            with self.subTest(arm=name):
                arm = arms[name]
                self.assertEqual((arm["target"], arm["holdout"]), (target, holdout))
                self.assertEqual((arm["passed"], arm["edited"]), (passed, edited))
                self.assertEqual((arm["losses"], arm["regressions"]), (0, []))
                self.assertEqual(arm["repeats"], {
                    i: {"target": score, "holdout": 6} for i, score in enumerate(repeats, 1)
                })

    def test_usage_excludes_references_and_seeds(self):
        arms = self.replay()["arms"]
        self.assertEqual(arms["source"]["usage"], {})
        keys = ("input_tokens", "cached_input_tokens", "output_tokens", "elapsed_ms")
        for arm, expected in {
            "full": (201948, 127488, 1920, 72790),
            "short": (198666, 123648, 2115, 74316),
            "plain": (163114, 131328, 1541, 65995),
        }.items():
            self.assertEqual(tuple(arms[arm]["usage"][k] for k in keys), expected)

    def test_missed_controls_block_the_report(self):
        for row in self.rows:
            if row["arm"] != "seed":
                continue
            original = row["grades"]
            for score in ("111!", original[-1][:3]):
                with self.subTest(kind=row["kind"], score=score):
                    row["grades"] = [score, score]
                    with self.assertRaisesRegex(ValueError, "Missed meaning loss"):
                        self.replay()
            row["grades"] = original

    def test_dispute_requires_adjudication(self):
        row = next(r for r in self.rows if r.get("kind") == "responsibility")
        self.assertEqual(row["grades"], ["101!", "100!", "100!"])
        row["grades"].pop()
        with self.assertRaisesRegex(ValueError, "third grade"):
            self.replay()

    def test_duplicate_cannot_fill_missing_cell(self):
        self.rows[-1] = self.rows[-2]
        with self.assertRaisesRegex(ValueError, "duplicated"):
            self.replay()

    def test_regression_and_meaning_loss_count_separately(self):
        row = next(r for r in self.rows if r["case"] == "archive" and r["arm"] == "short")
        row["grades"] = ["101!", "101!"]
        arm = self.replay()["arms"]["short"]
        self.assertEqual(arm["regressions"], [("archive", 1, 2)])
        self.assertEqual(arm["losses"], 1)

    def test_swapping_answers_preserves_totals_but_breaks_the_lock(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("rules.json", "answers.jsonl"):
                (root / name).write_bytes((FOLDER / name).read_bytes())
            path = root / "answers.jsonl"
            lines = path.read_text(encoding="utf-8").splitlines()
            lines[-2], lines[-1] = lines[-1], lines[-2]
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "answers.jsonl differs"):
                trial["load"](root)

    def test_deciding_grade_overrides_both_initial_votes(self):
        row = next(r for r in self.rows if r.get("kind") == "responsibility")
        row["grades"] = ["111", "110", "100!"]
        self.assertEqual(self.replay()["controls"]["responsibility"], "100!")

    def test_packet_check_catches_a_changed_prompt(self):
        with tempfile.TemporaryDirectory() as folder:
            skills = Path(folder)
            skill = skills / "humanizer/SKILL.md"
            contract = skills / "review-retrospective/references/run-contract.md"
            skill.parent.mkdir()
            contract.parent.mkdir(parents=True)
            skill.write_text("beforeLISTafter", encoding="utf-8")
            contract.write_text("## Capture records\nkeep\n## Optional shared facts\nskip",
                                encoding="utf-8")
            rules = dict(self.rules, removed="LIST")
            rows = [r for r in self.rows if r["arm"] == "plain"]
            source = rules["brief"] + "\n\n" + rules["cases"][0]["input"] + "\n"
            for arm, body in (("short", "beforeafter"), ("full", "beforeLISTafter")):
                packet = rules["prefix"] + body + "\n\n## Capture records\nkeep\n\n\n" + source
                rows.append(dict(arm=arm, case="receipts",
                                 packet_sha256=hashlib.sha256(packet.encode()).hexdigest()))
            trial["check_packets"](rules, rows, skills)
            rules["brief"] += " changed"
            with self.assertRaisesRegex(ValueError, "Packet mismatch"):
                trial["check_packets"](rules, rows, skills)
