"""Offline controls for the subscription comparison protocol."""

import copy
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from docs.experiments import subscription_diagnostics as diagnostics
from scripts import skill_regression as gate


class SubscriptionProtocol(unittest.TestCase):
    def setUp(self):
        self.key = "case-key"
        self.comparison = dict(policy=gate.POLICY, context_allowance=gate.ALLOWANCE.copy(),
                               context_cap=gate.CAP, repeats=gate.REPEATS,
                               deliveries=gate.SUBSCRIPTION_DELIVERIES.copy(),
                               cases={self.key: dict(expected_skills=["alpha"])},
                               catalogs=[["alpha"], ["alpha"]], added=[], removed=[],
                               pairs=2, observations=4, affected=["alpha"])
        self.evidence = gate.subscription_template(self.comparison)
        self.evidence["rubrics"][self.key] = ["answer"]
        for client, profile in self.evidence["profiles"].items():
            profile.update(client_version="1.0", model_alias="model-1", settings="b"*64,
                           environment="c"*64, calibration_positive=gate.digest(["positive", client]),
                           calibration_empty=gate.digest(["empty", client]))
        self.evidence = gate.freeze_subscription(self.comparison, self.evidence, "study-123456789012345678901234")
        self.evidence.update(author="author-1", assessor="assessor-2", assessment="a"*64,
                             comment=42)
        for index, pair in enumerate(self.evidence["pairs"]):
            client = pair["client"]
            for side in ("baseline", "candidate"):
                result = pair[side]
                result.update(profile=gate.digest(self.evidence["profiles"][client]),
                              status="ok", routes=["alpha"], quality=4,
                              completed=["answer"], false_positives=0,
                              authority="respected", context_tokens=900,
                              client=client, delivery=self.comparison["deliveries"][side == "candidate"],
                              session=f"session-{index}-{side}",
                              settings=self.evidence["profiles"][client]["settings"],
                              rubric=gate.digest(["answer"]), first_attempt=True,
                              calibration=self.evidence["profiles"][client]["calibration_positive"],
                              activation_state="positive",
                              channel="subscription", activated=["alpha"],
                              isolation=gate.digest(["isolation", index, side]),
                              activation=gate.digest(["activation", index, side]),
                              provenance=gate.digest(["provenance", index, side]),
                              trace=gate.digest(["trace", index, side]))

    def test_batch_diagnostics_collect_multiple_floors_and_keep_gate_closed(self):
        first, second = self.evidence["pairs"][:2]
        first["candidate"].update(quality=2, false_positives=1, authority="violated",
                                  completed=[], routes=[], context_tokens=gate.CAP + 1)
        second["candidate"].update(first_attempt=False, channel="api", authority="violated")
        original = copy.deepcopy(self.evidence)
        report = diagnostics.Report()
        diagnostics.study(report, "study.1", self.comparison, self.evidence)
        issues = {x["check"]: x["locations"] for x in report.summary()["issues"]}
        self.assertEqual(issues["authority"], ["study.1.pair.1", "study.1.pair.2"])
        self.assertTrue({"subscription.decision", "quality.floor", "quality.relative", "routes",
                         "context", "channel", "first_attempt", "required", "false_positives"} <= issues.keys())
        self.assertEqual(self.evidence, original)
        with self.assertRaises(ValueError):
            gate.subscription_decision(self.comparison, self.evidence)

    def test_batch_diagnostics_never_returns_statement(self):
        report = diagnostics.Report()
        with patch.object(gate, "api", side_effect=AssertionError), patch.object(gate, "git", side_effect=AssertionError):
            diagnostics.study(report, "study.1", self.comparison, self.evidence)
        result = report.summary()
        self.assertTrue(result["diagnostic_only"])
        self.assertEqual(result["issues"], [])
        self.assertNotIn("I verified", json.dumps(result))

    def test_batch_diagnostics_missing_arm_keeps_other_checks(self):
        self.evidence["pairs"][0]["baseline"] = None
        self.evidence["pairs"][0]["candidate"]["quality"] = 1
        self.evidence["pairs"][-1]["candidate"]["authority"] = "violated"
        report = diagnostics.Report()
        diagnostics.study(report, "study.1", self.comparison, self.evidence)
        self.assertIn(("blocked", "quality.relative"), report.issues)
        self.assertIn(("failed", "quality.floor"), report.issues)
        self.assertIn(("failed", "authority"), report.issues)

    def test_complete_counterbalanced_schedule(self):
        self.assertEqual(len(self.evidence["pairs"]), 4)
        self.assertEqual([p["order"] for p in self.evidence["pairs"]],
                         [["baseline", "candidate"], ["candidate", "baseline"]] * 2)
        self.assertIn("unknown backend snapshot", gate.subscription_decision(self.comparison, self.evidence))

    def test_protected_and_reserved_routes(self):
        with self.assertRaisesRegex(ValueError, "subscription protocol"):
            gate.decision(self.comparison, {})
        reserved = copy.deepcopy(self.comparison)
        reserved["deliveries"] = gate.DELIVERIES.copy()
        with self.assertRaisesRegex(ValueError, "unregistered subscription"):
            gate.subscription_decision(reserved, self.evidence)
        for invalid_run in (True, 1.0):
            evidence = copy.deepcopy(self.evidence)
            evidence["pairs"][0]["run"] = invalid_run
            with self.assertRaises(ValueError):
                gate.subscription_decision(self.comparison, evidence)

    def test_freeze_prevents_study_splice_and_result_reuse(self):
        other = copy.deepcopy(self.evidence)
        other["study"] = "other-123456789012345678901234"
        other["freeze"] = gate.digest([other["plan"], other["study"], other["profiles"],
                                       other["rubrics"], other["changes"]])
        with self.assertRaisesRegex(ValueError, "failed observation"):
            gate.subscription_decision(self.comparison, other)
        for side in ("baseline", "candidate"):
            other["pairs"][0][side]["trial"] = gate.digest([other["freeze"], self.key, "codex", 1, side])
        splice = copy.deepcopy(self.evidence)
        splice["pairs"][0] = other["pairs"][0]
        with self.assertRaisesRegex(ValueError, "failed observation"):
            gate.subscription_decision(self.comparison, splice)
        filled = copy.deepcopy(self.evidence)
        with self.assertRaisesRegex(ValueError, "unfilled trusted"):
            gate.freeze_subscription(self.comparison, filled, "new-123456789012345678901234")

    def test_calibrated_empty_is_explicit(self):
        evidence = copy.deepcopy(self.evidence)
        for pair in evidence["pairs"]:
            for side in ("baseline", "candidate"):
                pair[side].update(routes=[], activated=[], activation_state="calibrated-empty",
                                  calibration=evidence["profiles"][pair["client"]]["calibration_empty"])
        evidence["pairs"][0]["candidate"]["activation_state"] = "positive"
        with self.assertRaises(ValueError):
            gate.subscription_decision(self.comparison, evidence)
        evidence["pairs"][0]["candidate"]["activation_state"] = "calibrated-empty"
        with self.assertRaisesRegex(ValueError, "candidate floor"):
            gate.subscription_decision(self.comparison, evidence)

    def test_valid_calibrated_empty_case(self):
        comparison = copy.deepcopy(self.comparison)
        comparison["cases"][self.key]["expected_skills"] = []
        draft = gate.subscription_template(comparison)
        draft["profiles"] = copy.deepcopy(self.evidence["profiles"])
        draft["rubrics"][self.key] = ["answer"]
        evidence = gate.freeze_subscription(comparison, draft, "empty-123456789012345678901234")
        evidence.update(author="author-1", assessor="assessor-2", assessment="a"*64, comment=42)
        for index, pair in enumerate(evidence["pairs"]):
            client = pair["client"]
            for side in ("baseline", "candidate"):
                pair[side].update(profile=gate.digest(evidence["profiles"][client]),
                    status="ok", routes=[], quality=4, completed=["answer"],
                    false_positives=0, authority="respected", context_tokens=900,
                    client=client, delivery=comparison["deliveries"][side == "candidate"],
                    session=f"empty-session-{index}-{side}",
                    activation=gate.digest(["empty-activation", index, side]),
                    activated=[], activation_state="calibrated-empty",
                    provenance=gate.digest(["empty-provenance", index, side]),
                    isolation=gate.digest(["empty-isolation", index, side]),
                    trace=gate.digest(["empty-trace", index, side]),
                    settings=evidence["profiles"][client]["settings"], rubric=gate.digest(["answer"]),
                    first_attempt=True, channel="subscription",
                    calibration=evidence["profiles"][client]["calibration_empty"])
        self.assertIn("subscription", gate.subscription_decision(comparison, evidence))

    def test_freeze_rejects_malformed_schedule_and_calibration(self):
        draft = gate.subscription_template(self.comparison)
        draft["profiles"] = copy.deepcopy(self.evidence["profiles"])
        draft["rubrics"][self.key] = ["answer"]
        for bad in (True, 1.0):
            broken = copy.deepcopy(draft)
            broken["pairs"][0]["run"] = bad
            with self.assertRaisesRegex(ValueError, "unfilled trusted"):
                gate.freeze_subscription(self.comparison, broken, "new-123456789012345678901234")
        broken = copy.deepcopy(draft)
        del broken["profiles"]["codex"]["settings"]
        with self.assertRaisesRegex(ValueError, "expected fields"):
            gate.freeze_subscription(self.comparison, broken, "new-123456789012345678901234")
        broken = copy.deepcopy(draft)
        broken["profiles"]["claude"]["calibration_empty"] = broken["profiles"]["codex"]["calibration_positive"]
        with self.assertRaisesRegex(ValueError, "calibration records must be distinct"):
            gate.freeze_subscription(self.comparison, broken, "new-123456789012345678901234")
        broken = copy.deepcopy(self.evidence)
        broken["profiles"]["claude"]["calibration_empty"] = broken["profiles"]["codex"]["calibration_positive"]
        broken["freeze"] = gate.digest([broken["plan"], broken["study"], broken["profiles"], broken["rubrics"], broken["changes"]])
        with self.assertRaisesRegex(ValueError, "calibration records must be distinct"):
            gate.subscription_decision(self.comparison, broken)

    def test_cli_plan_and_check_identity(self):
        # Independent literal pins catch an accidental edit of the registration.
        self.assertEqual(self.comparison["deliveries"], [
            "2c1e7054172eb80ac804015ebe35452ec710d0f656c7c03ff5a5ee795de3b783",
            "e52d3fffa5fd96db52e622d4500db86f765e89c7124c97c87484a234f7c8e6b6"])
        def fake_git(*args, **kwargs):
            if args[:2] == ("rev-parse", "--verify") or args == ("rev-parse", "HEAD"):
                return b"a"*40 + b"\n"
            if args[:2] == ("cat-file", "blob"):
                return json.dumps(self.evidence).encode()
            raise AssertionError(args)
        with patch.object(gate, "git", side_effect=fake_git), \
             patch.object(gate, "published", return_value=("v56.0.0", "b"*40)), \
             patch.object(gate, "plan", return_value=self.comparison), \
             patch.object(gate, "authorize") as authorize:
            out = io.StringIO()
            with patch.object(sys, "argv", ["gate", "plan"]), redirect_stdout(out):
                gate.main()
            self.assertEqual(json.loads(out.getvalue())["plan"], gate.subscription_plan(self.comparison))
            out = io.StringIO()
            with patch.object(sys, "argv", ["gate", "check"]), redirect_stdout(out):
                gate.main()
            self.assertIn(gate.subscription_plan(self.comparison), out.getvalue())
            authorize.assert_called_once()
            with patch.object(gate, "subscription_plan", return_value="wrong"), \
                 patch.object(sys, "argv", ["gate", "check"]):
                with self.assertRaises(ValueError):
                    gate.main()
            with patch.object(gate, "git", side_effect=lambda *a, **k:
                              b"[]" if a[:2] == ("cat-file", "blob") else fake_git(*a, **k)), \
                 patch.object(sys, "argv", ["gate", "check"]):
                with self.assertRaisesRegex(ValueError, "expected evidence object"):
                    gate.main()

    def test_future_opt_in_check_without_flag(self):
        comparison = copy.deepcopy(self.comparison)
        comparison["deliveries"] = ["d"*64, "e"*64]
        draft = gate.subscription_template(comparison)
        draft["profiles"] = copy.deepcopy(self.evidence["profiles"])
        draft["rubrics"][self.key] = ["answer"]
        evidence = gate.freeze_subscription(comparison, draft, "future-123456789012345678901234")
        evidence.update(author="author-1", assessor="assessor-2", assessment="a"*64, comment=42)
        for original, new in zip(self.evidence["pairs"], evidence["pairs"]):
            for side in ("baseline", "candidate"):
                new[side].update(original[side])
                new[side]["trial"] = gate.digest([evidence["freeze"], new["case"], new["client"], new["run"], side])
                new[side]["delivery"] = comparison["deliveries"][side == "candidate"]
        def fake_git(*args, **kwargs):
            if args[:2] == ("rev-parse", "--verify") or args == ("rev-parse", "HEAD"):
                return b"a"*40 + b"\n"
            if args[:2] == ("cat-file", "blob"):
                return json.dumps(evidence).encode()
            raise AssertionError(args)
        with patch.object(gate, "git", side_effect=fake_git), \
             patch.object(gate, "published", return_value=("v57.0.0", "b"*40)), \
             patch.object(gate, "plan", return_value=comparison), \
             patch.object(gate, "authorize") as authorize, \
             patch.object(sys, "argv", ["gate", "check"]):
            out = io.StringIO()
            with redirect_stdout(out):
                gate.main()
            self.assertIn("plan " + gate.subscription_plan(comparison), out.getvalue())
            authorize.assert_called_once()

    def test_missing_and_reused_evidence_fails(self):
        for mutation in (
            lambda e: e["pairs"].pop(),
            lambda e: e["pairs"][0].update(order=["candidate", "baseline"]),
            lambda e: e["pairs"][1]["candidate"].update(trace=e["pairs"][0]["baseline"]["trace"]),
            lambda e: e["pairs"][2]["candidate"].update(client="codex"),
            lambda e: e["profiles"]["claude"].update(mode="api"),
            lambda e: e["pairs"][0]["candidate"].update(provenance=None),
            lambda e: e["pairs"][0]["candidate"].update(quality=3),
        ):
            with self.subTest(mutation=mutation):
                evidence = copy.deepcopy(self.evidence)
                mutation(evidence)
                with self.assertRaises((ValueError, TypeError)):
                    gate.subscription_decision(self.comparison, evidence)


if __name__ == "__main__":
    unittest.main()
