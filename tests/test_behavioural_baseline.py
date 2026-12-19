"""Frozen v53 offline evidence must remain replayable without model access."""

import json
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "docs/experiments/behavioural-baseline"


class BehaviouralBaselineTests(unittest.TestCase):
    def test_replay_matches_frozen_record(self):
        replay = runpy.run_path(str(BASELINE / "replay.py"))
        current = replay["build"]()
        frozen = json.loads((BASELINE / "baseline-v1.json").read_text(encoding="utf-8"))
        self.assertEqual(current, frozen)
        self.assertEqual(4, len(current["action_controls"]))
        self.assertEqual({"not-run"}, {row["native_observation"] for row in current["discovery_plans"]})
        self.assertIsNone(current["route_result"]["observed"]["input_tokens"])

    def test_text_identity_is_portable_and_historical(self):
        replay = runpy.run_path(str(BASELINE / "replay.py"))
        self.assertEqual(replay["canonical_bytes"](b"a\r\nb\r\n"), b"a\nb\n")
        self.assertTrue(str(replay["discovery"].FIXTURES).startswith(str(BASELINE / "inputs")))
        self.assertTrue(str(replay["route_cost"].__file__).startswith(str(BASELINE / "inputs")))
