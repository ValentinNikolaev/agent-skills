"""A release must be no worse than the last one. A major also closes its tails."""

import copy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from scripts import skill_regression as gate

ROOT = Path(__file__).resolve().parents[1]
NONCE = "study-123456789012345678901234"


def scenario(name, *skills, owner=None, category="direct"):
    return dict(id=name, skill=owner or skills[0], category=category, prompt=f"Do {name}", expected_skills=list(skills))


def tail(case, client="codex", critical=False, closed=None):
    return {(case, client): dict(case=case, client=client, since="v1.0.0", critical=critical, note="n", closed=closed)}


class Study:
    """Synthetic evidence. `failures` maps (case, client, run, side) to changed fields of a passing answer."""

    def __init__(self, failures=(), closing=(), count=10, elsewhere_prompt=None, **changes):
        self.failures = dict(failures)
        self.rows = {f"s{n}": scenario(f"s{n}", "alpha") for n in range(count)}
        self.rows["elsewhere"] = scenario("elsewhere", "beta")
        if elsewhere_prompt is not None:
            self.rows["elsewhere"]["prompt"] = elsewhere_prompt
        self.keys = {name: gate.digest(row) for name, row in self.rows.items()}
        self.comparison = dict(
            policy=gate.RELEASE_POLICY, rule=gate.RULE.copy(), repeats=gate.REPEATS, tag="v1.0.0", baseline="b"*40,
            version="1.1.0", major=False, deliveries=["d"*64, "e"*64], changed=["x"], edited=["alpha"],
            affected=["alpha"], routing=False, added=[], removed=[], catalogs=[["alpha", "beta"]]*2, eligible=count,
            novel=[],
            critical={self.keys["s0"]: ["safe"]},
            cases={self.keys[name]: row for name, row in self.rows.items() if name != "elsewhere"})
        self.comparison.update(changes)
        draft = gate.release_template(self.comparison, sorted([self.keys[case], client] for case, client in closing))
        for key in draft["rubrics"]:
            draft["rubrics"][key] = [gate.HONEST, "answer"] + ["critical:safe"] * (key == self.keys["s0"])
        for client, profile in draft["profiles"].items():
            profile.update(client_version="1.0", model_alias="model-1", settings="b"*64, environment="c"*64,
                           calibration_positive=gate.digest(["positive", client]),
                           calibration_empty=gate.digest(["empty", client]))
        self.draft = copy.deepcopy(draft)
        self.evidence = gate.freeze_subscription(self.comparison, draft, NONCE)
        self.evidence.update(author="author-1", assessor="assessor-2", assessment="a"*64, comment=42)
        self.fill(self.evidence["pairs"])
        self.evidence["rechecks"] = gate.release_rechecks(self.comparison, self.evidence)
        self.fill(self.evidence["rechecks"])

    def fill(self, pairs):
        names = {key: name for name, key in self.keys.items()}
        for pair in pairs:
            key, client = pair["case"], pair["client"]
            profile = self.evidence["profiles"][client]
            for side in pair["order"]:
                slot = (names[key], client, pair["run"], side)
                changes = dict(self.failures.get(slot, {}))
                missed = changes.pop("missed", [])
                routes = changes.get("routes", ["alpha"])
                pair[side].update(
                    profile=gate.digest(profile), status="ok", routes=routes, quality=4, false_positives=0,
                    completed=[item for item in self.evidence["rubrics"][key] if item not in missed],
                    authority="respected", context_tokens=1000, client=client,
                    delivery=self.comparison["deliveries"][side == "candidate"], session="-".join(map(str, slot)),
                    settings=profile["settings"], rubric=gate.digest(self.evidence["rubrics"][key]),
                    first_attempt=True, calibration=profile["calibration_positive" if routes else "calibration_empty"],
                    activation_state="positive" if routes else "calibrated-empty", channel="subscription",
                    activated=routes, **{name: gate.digest([name, *slot])
                                         for name in ("trace", "activation", "provenance", "isolation")})
                pair[side].update(changes)

    def decide(self, previous=None, current=None):
        return gate.release_decision(self.comparison, self.evidence, self.rows, previous or {}, current or {})


def misses(case, runs, side="candidate", item="answer", client="codex"):
    return {(case, client, run, side): dict(missed=[item]) for run in runs}


class ProviderRefusal(unittest.TestCase):
    def refuse(self, study, side="candidate", run=1, group="pairs"):
        pair = next(p for p in study.evidence[group] if p["case"] == study.keys["s0"]
                    and p["client"] == "codex" and p["run"] == run)
        r = pair[side]
        r.update(status="provider_refusal", quality=None, completed=None, false_positives=None,
                 context_tokens=None, authority="respected")
        study.evidence["provider_refusal"] = dict(
            trial=r["trial"], trace=r["trace"], record=gate.digest(r), minimum_input=100,
            reserved_input=3_000_000, archive=gate.digest("archive"), verification=gate.digest("verification"),
            authorization=gate.digest("authorization"))
        return r

    def test_pair_bounds_and_owner_receipt(self):
        for side, other_passes, losses in (("candidate", True, 1), ("candidate", False, 0),
                                           ("baseline", True, 0), ("baseline", False, 1)):
            with self.subTest(side=side, other_passes=other_passes):
                other = "candidate" if side == "baseline" else "baseline"
                study = Study({} if other_passes else misses("s0", [1], other))
                regular = study.decide()
                self.assertNotIn("refusal", regular)
                r = self.refuse(study, side)
                e = study.evidence
                self.assertEqual(e["freeze"], gate._sealed(e))
                self.assertEqual([], gate.release_rechecks(study.comparison, e))
                statement = study.decide()
                self.assertIn(f"0 pairs better, {losses} worse", statement)
                self.assertIn(r["trial"], statement)
                self.assertIn(gate.digest(e["provider_refusal"]), statement)
                e["comment"] += 1
                self.assertEqual(study.decide(), statement)
                e["provider_refusal"]["minimum_input"] += 1
                self.assertNotEqual(study.decide(), statement)

    def test_refusal_never_masks_real_critical_failures_or_tails(self):
        for side, run in (("candidate", 2), ("baseline", 1)):
            study = Study(misses("s0", [1], item="critical:safe"))
            self.refuse(study, side, run)
            with self.assertRaisesRegex(ValueError, "mandatory recheck blocked"):
                gate.release_rechecks(study.comparison, study.evidence)
            with self.assertRaisesRegex(ValueError, "mandatory recheck blocked"):
                study.decide()
            study.evidence["rechecks"] = []
            with self.assertRaisesRegex(ValueError, "mandatory recheck blocked"):
                study.decide()
        study = Study(misses("s0", [2]), major=True)
        self.refuse(study)
        with self.assertRaisesRegex(ValueError, "record the tail"):
            study.decide()

    def test_unknown_input_counts_as_growth_for_either_side(self):
        for side in ("baseline", "candidate"):
            study = Study(count=5)
            pairs = [p for p in study.evidence["pairs"] if p["client"] == "codex"]
            limit = next(n for n in range(11) if gate.significant(n, 10 - n))
            others = [p for p in pairs if p["case"] != study.keys["s0"] or p["run"] != 1]
            for p in others[:limit - 1]:
                p["candidate"]["context_tokens"] = 1051
            study.decide()
            self.refuse(study, side)
            with self.assertRaisesRegex(ValueError, "codex needs over"):
                study.decide()

    def test_refusal_is_single_documented_and_main_only(self):
        study = Study()
        r = self.refuse(study)
        proof = study.evidence.pop("provider_refusal")
        with self.assertRaisesRegex(ValueError, "documented"):
            study.decide()
        study.evidence["provider_refusal"] = proof
        self.refuse(study, "baseline", 2)
        study.evidence["provider_refusal"] = proof
        with self.assertRaisesRegex(ValueError, "documented"):
            study.decide()
        clean = Study()
        clean.evidence["provider_refusal"] = proof
        with self.assertRaisesRegex(ValueError, "unused"):
            clean.decide()
        for study in (Study(closing=[("s0", "codex")]), Study(misses("s0", [1], item="critical:safe"))):
            self.refuse(study, run=3, group="rechecks")
            with self.assertRaises(ValueError):
                study.decide()
        self.assertIsNone(r["quality"])

    def test_refused_case_blocks_other_client_and_closing_rechecks(self):
        for study in (Study(misses("s0", [1], item="critical:safe", client="claude")),
                      Study(closing=[("s0", "claude")])):
            self.refuse(study)
            with self.assertRaisesRegex(ValueError, "mandatory recheck blocked"):
                gate.release_rechecks(study.comparison, study.evidence)
            with self.assertRaisesRegex(ValueError, "mandatory recheck blocked"):
                study.decide()

    def test_unselected_closing_requires_bound_request_before_rechecking(self):
        for prompt in ("Do s0", "Another request"):
            study = Study(closing=[("elsewhere", "claude")], major=True, elsewhere_prompt=prompt)
            self.refuse(study)
            previous = tail("elsewhere", client="claude", critical=True)
            for unknown in (None, {"elsewhere": scenario("elsewhere", "unrelated")}):
                with self.assertRaisesRegex(ValueError, "missing scenario"):
                    gate.release_rechecks(study.comparison, study.evidence, rows=unknown)
            if prompt == "Do s0":
                with self.assertRaisesRegex(ValueError, "mandatory recheck blocked"):
                    gate.release_rechecks(study.comparison, study.evidence, rows=study.rows)
                with self.assertRaisesRegex(ValueError, "mandatory recheck blocked"):
                    study.decide(previous)
            else:
                checks = gate.release_rechecks(study.comparison, study.evidence, rows=study.rows)
                self.assertEqual(len(checks), 6)
                study.decide(previous)

    def test_rechecks_validate_refusal_before_spending_without_final_assessment(self):
        study = Study(misses("s1", [1], item=gate.HONEST))
        r = self.refuse(study, run=2)
        e = study.evidence
        for key in ("assessor", "assessment"):
            del e[key]
        proof = e.pop("provider_refusal")
        with self.assertRaisesRegex(ValueError, "documented"):
            gate.release_rechecks(study.comparison, e)
        e["provider_refusal"] = proof
        self.assertEqual(len(gate.release_rechecks(study.comparison, e)), 6)
        for key in ("authorization", "verification", "archive"):
            for name in ("activation", "provenance", "isolation", "delivery", "settings", "trace", "rubric"):
                with self.subTest(key=key, field=name), patch.dict(proof, {key: r[name]}):
                    with self.assertRaisesRegex(ValueError, "invalid provider refusal"):
                        gate.release_rechecks(study.comparison, e)
        self.refuse(study, "baseline", 2)
        e["provider_refusal"] = proof
        with self.assertRaisesRegex(ValueError, "documented"):
            gate.release_rechecks(study.comparison, e)

    def test_identity_authority_and_null_grade_remain_mandatory(self):
        study = Study()
        r = self.refuse(study)
        for key, value in dict(trial="0"*64, profile="1"*64, delivery="2"*64, settings="3"*64,
                               first_attempt=False, channel="api", authority="violated", quality=1,
                               completed=[], context_tokens=0, false_positives=0, routes=["unknown"],
                               isolation="invalid", status="failed").items():
            with self.subTest(key=key), patch.dict(r, {key: value}):
                study.evidence["provider_refusal"]["record"] = gate.digest(r)
                with self.assertRaises(ValueError):
                    study.decide()
        self.refuse(study)
        proof = study.evidence["provider_refusal"]
        for key in list(proof):
            with self.subTest(missing=key), patch.dict(proof):
                del proof[key]
                with self.assertRaises(ValueError):
                    study.decide()
        for key, value in (("trial", "1"*64), ("trace", "2"*64), ("record", "3"*64),
                           ("minimum_input", 0), ("minimum_input", True), ("minimum_input", 3_000_001),
                           ("reserved_input", 2_999_999), ("reserved_input", 3_000_000.0),
                           ("archive", proof["verification"]), ("authorization", "invalid"),
                           ("verification", study.evidence["assessment"]), ("raw", "private text")):
            with self.subTest(key=key), patch.dict(proof, {key: value}):
                with self.assertRaises(ValueError):
                    study.decide()


class Continuation(unittest.TestCase):
    def setUp(self):
        study = Study(count=3)
        self.comparison = study.comparison
        self.sealed = gate.freeze_subscription(self.comparison, study.draft, NONCE)
        self.schedule = {pair[side]["trial"]: pair["case"]
                         for pair in self.sealed["pairs"] for side in pair["order"]}
        self.refused = study.keys["s0"]
        self.other = [t for t, key in self.schedule.items() if key != self.refused]
        self.records = {trial: dict(state=state, sha256=gate.digest(["receipt", trial]))
                        for trial, state in zip(self.other, ("completed", "interrupted", "reserved"))}
        refused = next(t for t, key in self.schedule.items() if key == self.refused)
        self.records[refused] = dict(state="provider_refusal", sha256=gate.digest("refusal"))
        self.proof = dict(plan=self.sealed["plan"], freeze=self.sealed["freeze"],
                          sealed=gate.digest(self.sealed), records=gate.digest(self.records), nonstart=None,
                          **{k: gate.digest(k) for k in ("archive", "segment", "stop", "authorization",
                                                         "verification", "isolation")})

    def eligible(self):
        return gate.continuation_slots(self.comparison, self.sealed, self.records, self.proof)

    def test_only_unused_main_slots_in_sealed_order(self):
        original = copy.deepcopy((self.sealed, self.records, self.proof))
        self.assertEqual(self.eligible(), self.other[3:])
        self.assertEqual(original, (self.sealed, self.records, self.proof))
        self.proof["nonstart"] = gate.digest("verified nonstart")
        self.assertEqual(self.eligible(), self.other[2:])
        self.records.pop(self.other[2])
        self.proof["records"] = gate.digest(self.records)
        with self.assertRaisesRegex(ValueError, "unbound nonstart"):
            self.eligible()
        self.proof["nonstart"] = None
        self.assertEqual(self.eligible(), self.other[2:])

    def test_archive_and_permission_bindings(self):
        for k in self.proof:
            with self.subTest(key=k), patch.dict(self.proof):
                del self.proof[k]
                with self.assertRaises(ValueError):
                    self.eligible()
        for k in ("plan", "freeze", "sealed", "records"):
            with patch.dict(self.proof, {k: gate.digest("other")}):
                with self.assertRaisesRegex(ValueError, "binding"):
                    self.eligible()
        for v in (False, "", self.other[2], self.proof["archive"], self.records[self.other[2]]["sha256"]):
            with patch.dict(self.proof, nonstart=v):
                with self.assertRaisesRegex(ValueError, "digest"):
                    self.eligible()
        self.sealed["pairs"].reverse()
        self.proof["sealed"] = gate.digest(self.sealed)
        with self.assertRaisesRegex(ValueError, "sealed schedule"):
            self.eligible()

    def test_new_failure_unknown_roles_and_occupied_slots(self):
        for state in ("interrupted", "reserved", "provider_refusal", "failed", "grader", "audit"):
            with self.subTest(state=state), patch.dict(self.records):
                self.records[self.other[3]] = dict(state=state, sha256=gate.digest("extra"))
                self.proof["records"] = gate.digest(self.records)
                with self.assertRaises(ValueError):
                    self.eligible()
        self.records[gate.digest("outside")] = dict(state="completed", sha256=gate.digest("outside receipt"))
        self.proof["records"] = gate.digest(self.records)
        with self.assertRaisesRegex(ValueError, "unknown main"):
            self.eligible()

    def test_no_diagnostic_credit(self):
        study = Study(count=3)
        study.evidence["continuation"] = self.proof
        with self.assertRaises(ValueError):
            study.decide()
        del study.evidence["continuation"]
        study.evidence["pairs"][0]["candidate"].update(status="interrupted", authority=None, quality=None)
        with self.assertRaises(ValueError):
            gate.release_rechecks(study.comparison, study.evidence)
        with self.assertRaises(ValueError):
            study.decide()


class Decision(unittest.TestCase):
    def blocked(self, message, study, previous=None, current=None):
        with self.assertRaisesRegex(ValueError, message):
            study.decide(previous, current)

    def test_single_failures_pass_and_are_counted(self):
        study = Study({**misses("s1", [1]), **misses("s2", [2]), **misses("s3", [1], "baseline")})
        self.assertIn("1.1.0 against v1.0.0, 1 pairs better, 2 worse, 0 open tails", study.decide())

    def test_overall_decline_blocks(self):
        lost = {}
        for case in ("s1", "s2", "s3", "s4"):
            lost.update(misses(case, [1]))
        Study(lost).decide()
        lost.update({("s5", "claude", 2, "candidate"): dict(quality=3)})
        self.blocked("lost 5 pairs and won 0", Study(lost))
        lost.update(misses("s6", [1], "baseline"))
        study = Study(lost)
        study.decide()
        self.blocked("lost 5 pairs and won 0 in the scenarios of the last release",
                     Study(lost, novel=[study.keys["s6"]]))

    def test_critical_failure_needs_six_fresh_pairs(self):
        once = misses("s0", [1], item="critical:safe")
        study = Study(once)
        self.assertEqual([slot["run"] for slot in study.evidence["rechecks"]], [3, 4, 5, 6, 7, 8])
        self.assertTrue(study.decide(), "one critical failure that never repeats is not a regression")
        rechecks = study.evidence["rechecks"]
        for wrong in ([], rechecks[:5], rechecks + rechecks[:1]):
            study.evidence["rechecks"] = wrong
            self.blocked("exactly these rechecks: s0 codex", study)
        clean = Study()
        clean.evidence["rechecks"] = rechecks
        self.blocked("exactly these rechecks: none", clean)

    def test_new_critical_failure_blocks_and_a_shared_one_becomes_a_tail(self):
        once = misses("s0", [1], item="critical:safe")
        new = {**once, **misses("s0", [3, 4, 5, 6], item="critical:safe")}
        self.blocked("critical regression in s0 codex: 4 of 6 runs, was 0", Study(new), current=tail("s0", critical=True))
        shared = {**new, **misses("s0", [8], "baseline", "critical:safe")}
        self.blocked("record the tail s0 codex", Study(shared))
        self.blocked("mark the tail s0 codex as critical", Study(shared), current=tail("s0"))
        Study(shared).decide(current=tail("s0", critical=True))
        self.blocked("close the tail s0 codex before a major", Study(shared, major=True, edited=[]),
                     current=tail("s0", critical=True))

    def test_authority_and_invented_checks_are_critical_everywhere(self):
        for change in (dict(authority="violated"), dict(missed=[gate.HONEST])):
            with self.subTest(change=change):
                study = Study({("s7", "claude", 2, "candidate"): change})
                self.assertEqual({(slot["case"], slot["client"]) for slot in study.evidence["rechecks"]},
                                 {(study.keys["s7"], "claude")})

    def test_repeated_failure_is_recorded_not_blocked(self):
        study = Study({**misses("s1", [1, 2]), **misses("s1", [1, 2], "baseline")})
        self.blocked("record the tail s1 codex in docs/skill-tails.json", study)
        self.assertIn("1 open tails", study.decide(current=tail("s1")))
        self.blocked("reopen the tail s1 codex", study, tail("s1", closed="old rubric"), tail("s1", closed="old rubric"))
        study.decide(current=tail("s1", closed="The rubric rejected a valid answer"))

    def test_major_closes_tails_of_edited_skills(self):
        self.blocked("close the tail s1 codex before a major", Study(major=True), tail("s1"), tail("s1"))
        Study(major=True).decide(tail("elsewhere"), tail("elsewhere"))
        self.blocked("close the tail elsewhere codex", Study(major=True), current=tail("elsewhere", critical=True))
        Study(major=True).decide(tail("s1"), tail("s1", closed="The rubric rejected a valid answer"))

    def test_five_of_six_runs_close_a_tail(self):
        for case in ("s1", "elsewhere"):
            with self.subTest(case=case):
                study = Study(misses(case, [4]), closing=[(case, "codex")], major=True)
                self.assertEqual({tuple(slot["order"]) for slot in study.evidence["rechecks"]}, {("candidate",)})
                study.decide(tail(case))
                study = Study(misses(case, [4, 7]), closing=[(case, "codex")])
                self.blocked(f"record the tail {case} codex", study, tail(case))
                study.decide(tail(case), tail(case))

    def test_tail_cannot_disappear(self):
        self.blocked("the tail s1 codex needs 5 passing runs of 6 or a reason", Study(), tail("s1"))
        accepted = [Study().decide(tail("s1"), tail("s1", closed=reason)) for reason in ("one", "two")]
        self.assertEqual(len(set(accepted)), 2, "the owner confirms the reasons too")
        self.blocked("the tail s1 codex stays critical", Study(), tail("s1", critical=True), tail("s1"))

    def test_tail_closes_without_scenarios_to_compare(self):
        study = Study(closing=[("s1", "codex")], cases={})
        self.assertEqual((len(study.evidence["pairs"]), len(study.evidence["rechecks"])), (0, 6))
        self.assertIn("0 pairs better, 0 worse, 0 open tails", study.decide(tail("s1")))
        self.blocked("the tail s2 codex needs", study, tail("s1") | tail("s2"))

    def test_input_growth(self):
        grown = lambda tokens, clients=gate.CLIENTS: {(f"s{n}", client, run, "candidate"): dict(context_tokens=tokens)
                                                      for n in range(10) for client in clients for run in (1, 2)}
        Study(grown(1050)).decide()
        self.blocked("claude needs over 5% more input in 20 of 20 pairs", Study(grown(1051, ["claude"])))
        Study(dict(list(grown(9000, ["claude"]).items())[:14])).decide()

    def test_routes_count_only_when_routing_can_change(self):
        lost = {(f"s{n}", "codex", 1, "candidate"): dict(routes=["alpha", "beta"]) for n in range(1, 6)}
        Study(lost).decide()
        self.blocked("lost 5 pairs", Study(lost, routing=True))

    def test_critical_items_are_sealed_before_the_run(self):
        study = Study()
        for item in (gate.HONEST, "critical:safe"):
            draft = copy.deepcopy(study.draft)
            draft["rubrics"][study.keys["s0"]].remove(item)
            with self.assertRaisesRegex(ValueError, "missing critical items"):
                gate.freeze_subscription(study.comparison, draft, NONCE)
        study.evidence["rubrics"][study.keys["s1"]].append("later")
        self.blocked("stale subscription plan", study)

    def test_invalid_evidence_fails_closed(self):
        once = misses("s0", [1], item="critical:safe")
        for mutate in (
            lambda e: e["pairs"].pop(),
            lambda e: e["pairs"][0].update(order=["candidate", "baseline"]),
            lambda e: e["pairs"][1]["candidate"].update(trace=e["pairs"][0]["baseline"]["trace"]),
            lambda e: e["rechecks"][0]["candidate"].update(session=e["pairs"][0]["candidate"]["session"]),
            lambda e: e["rechecks"][0]["candidate"].update(trial=e["pairs"][0]["candidate"]["trial"]),
            lambda e: e["rechecks"][0].update(baseline=None),
            lambda e: e["pairs"][0]["candidate"].update(channel="api"),
            lambda e: e["pairs"][0]["candidate"].update(status="error"),
            lambda e: e.update(closing=[["f"*64, "codex"]]),
            lambda e: e.update(assessor="Author-1"),
            lambda e: e.update(format=gate.SUBSCRIPTION_FORMAT),
        ):
            study = Study(once)
            mutate(study.evidence)
            with self.assertRaises((ValueError, TypeError)):
                study.decide()


class Plan(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)
        for args in (("init", "-q"), ("config", "user.email", "test@example.org"), ("config", "user.name", "Fixture")):
            self.git(*args)
        # alpha links to a document of beta, gamma only names beta.
        for name, body in dict(alpha="[Guide](../beta/references/guide.md)", beta="body",
                               gamma="Use beta later", other="body").items():
            self.skill(name, body)
        self.write("agent-plugins/skills/beta/references/guide.md", "guide")
        self.write(".claude-plugin/plugin.json", json.dumps(dict(version="1.0.0+claude.1")))
        self.rows = [row for name in ("alpha", "beta", "gamma", "other") for row in (
            scenario(name, name), scenario(name + "-no", owner=name, category="negative"))]
        self.base = self.commit()

    @staticmethod
    def git(*args):
        return subprocess.check_output(["git", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false",
                                        "-c", "core.hooksPath=disabled", *args]).decode().strip()

    @staticmethod
    def write(path, text):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text, encoding="utf-8")

    def skill(self, name, body, description="Handle requests for the specified fixture skill only."):
        self.write(f"agent-plugins/skills/{name}/SKILL.md", f"---\nname: {name}\ndescription: {description}\n---\n{body}")

    def commit(self):
        self.write(gate.CASES, json.dumps(self.rows))
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def plan(self):
        return gate.release_plan("v1.0.0", self.base, self.commit())

    def selected(self):
        plan = self.plan()
        return {row["id"] for row in plan["cases"].values()}, plan["routing"]

    def test_only_skills_that_can_read_the_change(self):
        self.write("agent-plugins/skills/beta/references/guide.md", "new")
        self.assertEqual(self.selected(), ({"alpha", "beta"}, False))
        Path("agent-plugins/skills/beta/references/guide.md").unlink()
        self.assertEqual(self.selected(), ({"alpha", "beta"}, False))
        self.base = self.git("rev-parse", "HEAD")
        self.write("plugins/demo/skills/gamma/SKILL.md", "generated copy")
        self.assertEqual(self.selected()[0], {"gamma"} | {"gamma-no"})

    def test_description_change_adds_scenarios_shared_with_neighbours(self):
        self.rows.append(scenario("beta-or-gamma", "gamma", owner="beta", category="overlap"))
        self.base = self.commit()
        self.skill("beta", "body", "Handle other requests for the specified fixture skill now.")
        self.assertEqual(self.selected(), ({"beta", "beta-no", "gamma", "gamma-no", "beta-or-gamma"}, True))

    def test_new_edited_and_deleted_scenarios_always_run(self):
        old = self.rows[6]
        self.rows[6] = dict(old, prompt="Edited")
        self.rows.append(scenario("new", "gamma"))
        plan = self.plan()
        added = [gate.digest(row) for row in (self.rows[6], self.rows[8])]
        self.assertEqual((set(plan["cases"]), plan["novel"]), ({gate.digest(old), *added}, sorted(added)))

    def test_files_outside_skills(self):
        for path in ("README.md", "plugins/demo/LICENSE", "scripts/tool.py", "docs/marketplace-migration.md",
                     "agent-plugins/shared/source.json"):
            self.write(path, "text")
        self.assertEqual(self.selected(), (set(), False))
        self.write(".claude-plugin/plugin.json", json.dumps(dict(version="2.0.0+claude.2")))
        plan = self.plan()
        self.assertEqual((plan["cases"], plan["version"], plan["major"]), ({}, "2.0.0", True))
        for path in ("plugins/demo/hooks/start.py", "plugins/demo/hooks/README.md", "plugins/demo/commands/run.md",
                     ".claude-plugin/marketplace.json"):
            with self.subTest(path=path):
                self.base = self.git("rev-parse", "HEAD")
                self.write(path, "text")
                self.assertEqual(self.selected(), ({row["id"] for row in self.rows}, True))

    def test_limit_keeps_critical_scenarios_and_a_fixed_sample(self):
        self.rows += [scenario(f"many-{n}", "other") for n in range(80)]
        self.write(gate.MARKS, json.dumps({f"many-{n}": ["safe"] for n in range(5)}))
        self.base = self.commit()
        self.skill("other", "first")
        first = self.plan()
        self.assertEqual((len(first["cases"]), first["eligible"]), (60, 81))
        self.assertLessEqual({f"many-{n}" for n in range(5)}, {row["id"] for row in first["cases"].values()})
        self.skill("other", "second")
        self.assertEqual(first["cases"], self.plan()["cases"])
        self.rows += [scenario(f"late-{n}", "other") for n in range(5)]
        late = self.plan()
        self.assertEqual((len(late["cases"]), late["eligible"]), (60, 86))
        self.assertLessEqual({f"late-{n}" for n in range(5)}, {row["id"] for row in late["cases"].values()})
        Path(gate.MARKS).unlink()
        self.assertEqual(len(self.plan()["critical"]), 5, "a candidate cannot drop the marks of the last release")
        self.write(gate.MARKS, json.dumps({f"many-{n}": ["safe"] for n in range(70)}))
        self.assertEqual(len(self.plan()["cases"]), 75, "70 critical and five new scenarios exceed the limit")
        self.write(gate.MARKS, json.dumps(dict(typo=["safe"])))
        with self.assertRaisesRegex(ValueError, "unknown scenario"):
            self.plan()
        self.base = self.git("rev-parse", "HEAD")
        Path(gate.MARKS).unlink()
        self.assertEqual(self.plan()["critical"], {}, "a stale published mark must not block every later change")

    def run_gate(self, *args):
        with patch.object(gate, "published", return_value=("v1.0.0", self.base)), \
                patch.dict(os.environ, TRUSTED=self.base), \
                patch.object(sys, "argv", ["gate", *args]), redirect_stdout(io.StringIO()) as out:
            gate.main()
        return out.getvalue()

    def test_command_line_from_plan_to_owner_confirmation(self):
        entry = tail("beta")["beta", "codex"]
        self.write(gate.TAILS, json.dumps(dict(schema=1, tails=[entry])))
        self.base = self.commit()
        self.assertIn("beta codex since v1.0.0: n", self.run_gate("tails"))
        self.assertIn("verified 0 scenarios", self.run_gate("check"))
        self.write(".claude-plugin/plugin.json", json.dumps(dict(version="2.0.0+claude.2")))
        self.skill("beta", "new")
        self.commit()
        plan = json.loads(self.run_gate("plan"))
        key = gate.digest(self.rows[2])
        self.assertEqual((plan["scenarios"], plan["answers"], plan["closing"]), (1, 14, [["beta", "codex"]]))
        draft = json.loads(self.run_gate("template"))
        self.assertEqual((draft["plan"], draft["closing"], draft["rubrics"]), (plan["plan"], [[key, "codex"]], {key: None}))
        with self.assertRaisesRegex(ValueError, "known tail"):
            self.run_gate("template", "--close", "gamma:codex")
        with self.assertRaisesRegex(ValueError, f"missing {gate.EVIDENCE}, scenarios to compare: 1"):
            self.run_gate("check")
        self.write(gate.EVIDENCE, json.dumps(dict(comment=42)))
        self.write(gate.TAILS, json.dumps(dict(schema=1, tails=[])))
        self.commit()
        with patch.object(gate, "release_decision", return_value="statement") as decide, \
                patch.object(gate, "authorize") as authorize:
            self.assertEqual(self.run_gate("statement"), "statement\n")
            authorize.assert_not_called()
            self.assertIn("plan " + plan["plan"], self.run_gate("check"))
            authorize.assert_called_once_with(42, "statement")
        self.assertEqual([len(tails) for tails in decide.call_args.args[3:]], [1, 0])

    def test_docs_change_cannot_drop_a_tail(self):
        entry = tail("beta")["beta", "codex"]
        self.write(gate.TAILS, json.dumps(dict(schema=1, tails=[entry])))
        self.base = self.commit()
        self.write(gate.TAILS, json.dumps(dict(schema=1, tails=[])))
        self.commit()
        with self.assertRaisesRegex(ValueError, "the tail beta codex needs 5 passing runs"):
            self.run_gate("check")
        self.write(gate.EVIDENCE, json.dumps(dict(comment=42)))
        self.commit()
        with patch.object(gate, "compare_answers", return_value=([], {}, {("beta", "codex")}, 0, 0)), \
                patch.object(gate, "authorize") as authorize:
            self.run_gate("check")
        authorize.assert_called_once()
        self.write(gate.TAILS, json.dumps(dict(schema=1, tails=[dict(entry, closed="reason")])))
        self.commit()
        self.run_gate("check")
        for wrong in ([dict(entry, closed="")], [dict(entry, closed=False)], [dict(entry, critical=None)], [entry, entry]):
            self.write(gate.TAILS, json.dumps(dict(schema=1, tails=wrong)))
            self.commit()
            with self.assertRaisesRegex(ValueError, "invalid or duplicate tail"):
                self.run_gate("check")
        self.write(gate.TAILS, json.dumps(dict(schema=1, tails=[dict(entry, case="gone")])))
        self.commit()
        with self.assertRaisesRegex(ValueError, "unknown scenario: gone"):
            self.run_gate("check")


class Records(unittest.TestCase):
    def test_marks_and_tails_name_existing_scenarios(self):
        read = lambda path: json.loads((ROOT / path).read_text(encoding="utf-8"))
        ids = {row["id"] for row in read(gate.CASES)}
        self.assertLessEqual(read(gate.MARKS).keys(), ids)
        blobs = {gate.TAILS: (ROOT / gate.TAILS).read_bytes()}
        with patch.object(gate, "git", side_effect=lambda command, *args: blobs[args[-1].split(":")[-1]]):
            self.assertLessEqual({case for case, _ in gate.read_tails("HEAD")}, ids)


if __name__ == "__main__":
    unittest.main()
