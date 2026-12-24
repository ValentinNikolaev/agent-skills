"""Offline comparisons with synthetic measurements and GitHub responses."""

import ast
import copy
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import skill_regression as gate

ROOT = Path(__file__).resolve().parents[1]


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def cases(name):
    return [dict(id=name + kind, skill=name, category=kind, prompt=name + " " + kind,
                 expected_skills=[] if kind == "negative" else [name]) for kind in ("direct", "negative")]


def measured(comparison, rubrics=None):
    data = gate.template(comparison)
    data.update(author="session-1", assessor="session-2", assessment="a"*64, comment=42,
                profile=dict(model="fixed-1", settings="b"*64))
    for key in data["rubrics"]:
        data["rubrics"][key] = rubrics[key] if rubrics else ["answer", "constraints"]
    for pair in data["pairs"]:
        key = pair["case"]
        expected = comparison["cases"][key]["expected_skills"]
        for side, absent in (("baseline", comparison["added"]), ("candidate", comparison["removed"])):
            token = fingerprint([data["plan"], key, pair["run"], side])
            pair[side].update(profile=fingerprint(data["profile"]), status="ok",
                              routes=sorted(set(expected)-set(absent)), quality=5,
                              completed=data["rubrics"][key].copy(), false_positives=0,
                              authority="respected", context_tokens=900, trace=fingerprint(token))
    return data


class Comparison(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(temp.name)
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.org")
        self.git("config", "user.name", "Fixture")
        self.rows = []
        for name, body in {"alpha": "base", "beta": "See $alpha", "gamma": "See ../beta/",
                           "other": "standalone"}.items():
            self.skill(name, body)
            self.rows.extend(cases(name))
        self.base = self.commit()

    @staticmethod
    def git(*args):
        return subprocess.check_output(["git", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false",
                                        "-c", "core.hooksPath=disabled", *args]).decode().strip()

    @staticmethod
    def write(path, body):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")

    def skill(self, name, body):
        self.write(f"agent-plugins/skills/{name}/SKILL.md",
                   f"---\nname: {name}\ndescription: Handle requests for the specified fixture skill only.\n---\n{body}")

    def commit(self):
        self.write("tests/fixtures/activation_cases.json", json.dumps(self.rows))
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def compare(self):
        return gate.plan("v55.1.0", self.base, self.commit())

    def test_docs_only_without_confirmation(self):
        self.write("docs/experiments/README.md", "notes")
        self.write("tests/test_writing_v55.py", 'raise RuntimeError("never execute")')
        self.write("scripts/skill-regression.md", "instructions")
        self.write("scripts/skill_regression.py", "raise RuntimeError()")
        comparison = self.compare()
        self.assertEqual(comparison["affected"], [])
        self.assertEqual(*comparison["deliveries"])
        with patch.object(gate, "published", return_value=("v55.1.0", self.base)), \
                patch.object(gate, "api", side_effect=AssertionError), patch.object(sys, "argv", ["gate", "check"]):
            gate.main()
        with patch.object(sys, "argv", ["gate", "check", "--target", self.base]):
            with self.assertRaisesRegex(ValueError, "wrong checkout"):
                gate.main()

    def test_generated_and_transitive_consumers_in_both_trees(self):
        self.write("plugins/demo/support/alpha/scripts/example.py", "raise RuntimeError()")
        self.assertEqual(self.compare()["affected"], ["alpha", "beta", "gamma"])
        self.skill("beta", "no link")
        self.skill("other", "see demo:alpha")
        self.assertEqual(self.compare()["affected"], ["alpha", "beta", "gamma", "other"])
        self.write("agent-plugins/shared/new/input.txt", "common")
        self.base = self.git("rev-parse", "HEAD")
        self.assertEqual(len(self.compare()["affected"]), 4)
        self.base = self.git("rev-parse", "HEAD")
        self.write("future-layout/payload", "unexpected root")
        self.assertEqual(len(self.compare()["affected"]), 4)

    def boundary(self):
        # beta excludes alpha, gamma consumes beta. No textual beta -> alpha link.
        self.skill("beta", "standalone")
        self.rows[3]["expected_skills"] = ["alpha"]
        self.base = self.commit()

    def test_body_edit_keeps_boundary_without_unrelated_consumers(self):
        self.boundary()
        self.skill("alpha", "new body")
        comparison = self.compare()
        self.assertEqual(comparison["affected"], ["alpha"])
        self.assertEqual(set(comparison["cases"]), {fingerprint(self.rows[i]) for i in (0, 1, 3)})
        data = measured(comparison)
        gate.decision(comparison, data)
        boundary = next(p for p in data["pairs"] if p["case"] == fingerprint(self.rows[3]))
        boundary["candidate"]["routes"] = ["beta"]
        with self.assertRaisesRegex(ValueError, "floor"):
            gate.decision(comparison, data)
        self.skill("alpha", "base")
        self.skill("beta", "edit owner")
        comparison = self.compare()
        self.assertEqual(comparison["affected"], ["beta", "gamma"])
        self.assertEqual(set(comparison["cases"]), {fingerprint(r) for r in self.rows[2:6]})

    def test_discovery_or_unknown_change_preserves_expansion(self):
        self.boundary()
        self.skill("alpha", "edit")
        path = Path("agent-plugins/skills/alpha/SKILL.md")
        text = path.read_text(encoding="utf-8")
        for header in (text.replace("specified fixture skill only", "entire catalog"),
                       "missing header", "preamble\n" + text):
            self.write(path, header)
            self.assertEqual(self.compare()["affected"], ["alpha", "beta", "gamma"])
        self.write(path, text)
        self.write("plugins/demo/skills/alpha/agents/openai.yaml", "interface: {}")
        self.assertEqual(self.compare()["affected"], ["alpha", "beta", "gamma"])
        self.write(path, "---\nname: alpha\ndescription: [invalid\n---\nold")
        self.base = self.commit()
        self.write(path, "---\nname: alpha\ndescription: [invalid\n---\nnew")
        self.assertEqual(self.compare()["affected"], ["alpha", "beta", "gamma"])

    def test_parallel_dependencies_still_propagate(self):
        self.boundary()
        for category in ("direct", "overlap"):
            self.rows[2].update(category=category, expected_skills=["beta", "alpha"])
            self.base = self.commit()
            self.skill("alpha", category)
            self.assertEqual(self.compare()["affected"], ["alpha", "beta", "gamma"])
        self.rows[2] = cases("beta")[0]
        for root in ("agent-plugins/skills", "plugins/demo/support", "codex/skills", "claude/skills"):
            path = Path(root) / "beta/references/example.md"
            self.write(path, "See $alpha")
            self.base = self.commit()
            self.skill("alpha", root)
            self.assertEqual(self.compare()["affected"], ["alpha", "beta", "gamma"])
            path.unlink()

    def test_generated_discovery_change_restores_all_negative_edges(self):
        self.boundary()
        path = "plugins/demo/skills/alpha/SKILL.md"
        original = Path("agent-plugins/skills/alpha/SKILL.md").read_text(encoding="utf-8")
        self.write(path, original)
        self.base = self.commit()
        self.skill("alpha", "body")
        self.write(path, original + " body")
        self.assertEqual(self.compare()["affected"], ["alpha"])
        self.write(path, original.replace("specified fixture skill only", "entire catalog"))
        self.assertEqual(self.compare()["affected"], ["alpha", "beta", "gamma"])

    def test_changed_fixtures_seed_both_sides_and_keep_other_boundaries(self):
        self.boundary()
        self.rows.append(dict(self.rows[1], id="extra", expected_skills=["other"]))
        self.base = self.commit()
        old = fingerprint(self.rows[-1])
        self.rows[-1].update(category="direct", expected_skills=["alpha"])
        comparison = self.compare()
        self.assertEqual(comparison["affected"], ["alpha", "beta", "gamma", "other"])
        self.assertEqual(set(comparison["cases"]), {old, *map(fingerprint, self.rows)})
        self.rows.pop()
        comparison = self.compare()
        self.assertEqual(set(comparison["cases"]), {old, *map(fingerprint, self.rows)})

    def test_preserve_old_prompt_and_negative(self):
        original = fingerprint(self.rows[1])
        self.rows[1]["prompt"] = "changed"
        comparison = self.compare()
        self.assertIn(original, comparison["cases"])
        self.assertIn(fingerprint(self.rows[1]), comparison["cases"])
        self.assertEqual(len(comparison["cases"]), 7)
        self.rows.pop(1)
        with self.assertRaisesRegex(ValueError, "missing positive or negative"):
            self.compare()

    def test_rename_requires_explanations_and_pairs_even_for_absent_side(self):
        Path("agent-plugins/skills/alpha/SKILL.md").unlink()
        self.rows = self.rows[2:] + cases("new")
        self.skill("new", "replacement")
        comparison = self.compare()
        self.assertEqual(comparison["added"], ["new"])
        self.assertEqual(comparison["removed"], ["alpha"])
        evidence = measured(comparison)
        with self.assertRaisesRegex(ValueError, "explain"):
            gate.decision(comparison, evidence)
        evidence["changes"] = {"new": "renamed from alpha", "alpha": "replaced by new"}
        gate.decision(comparison, evidence)
        evidence["pairs"].pop()
        with self.assertRaisesRegex(ValueError, "missing"):
            gate.decision(comparison, evidence)

    def test_one_cheaper_but_worse_run_blocks_and_baseline_defects_can_be_fixed(self):
        self.skill("alpha", "new")
        comparison = self.compare()
        evidence = measured(comparison)
        self.assertEqual((comparison["pairs"], comparison["observations"]), (12, 24))
        self.assertEqual(len(evidence["pairs"]), 12)
        evidence["pairs"][0]["candidate"].update(context_tokens=500, quality=4)
        evidence["pairs"][1]["baseline"]["quality"] = 4
        with self.assertRaisesRegex(ValueError, "regression"):
            gate.decision(comparison, evidence)
        pair = next(p for p in evidence["pairs"] if p["baseline"]["routes"])
        evidence["pairs"][0]["candidate"]["quality"] = 5
        pair["baseline"].update(routes=[], false_positives=1, quality=3, completed=["answer"])
        gate.decision(comparison, evidence)
        pair["candidate"]["quality"] = 3
        with self.assertRaisesRegex(ValueError, "floor"):
            gate.decision(comparison, evidence)

    def test_allowance_per_observation_and_stale_policy(self):
        self.skill("other", "new")
        comparison = self.compare()
        self.assertEqual(comparison["policy"], 2)
        self.assertEqual(comparison["context_allowance"], dict(max_extra=6, numerator=3, denominator=10000))
        data = measured(comparison)
        data["pairs"][0]["candidate"]["context_tokens"] = 1
        pair = data["pairs"][1]
        for baseline, limit in [(3333, 3333), (3334, 3335), (19999, 20004), (20000, 20006),
                                (50000, 50006), (131070, 131072)]:
            with self.subTest(baseline=baseline):
                pair["baseline"]["context_tokens"] = baseline
                pair["candidate"]["context_tokens"] = limit
                gate.decision(comparison, data)
                pair["candidate"]["context_tokens"] += 1
                with self.assertRaisesRegex(ValueError, "regression"):
                    gate.decision(comparison, data)
        previous = dict(comparison, policy=1)
        del previous["context_allowance"]
        for stale in (previous, dict(comparison, context_allowance={})):
            old = measured(stale)
            with self.assertRaisesRegex(ValueError, "stale plan"):
                gate.decision(stale, old)
            with self.assertRaisesRegex(ValueError, "stale plan"):
                gate.decision(comparison, old)
            old["plan"] = data["plan"]
            with self.assertRaisesRegex(ValueError, "failed observation"):
                gate.decision(comparison, old)

    def test_absolute_context_ceiling_even_when_cost_is_unchanged(self):
        self.skill("other", "new")
        comparison = self.compare()
        evidence = measured(comparison)
        pair = evidence["pairs"][0]
        for side in ("baseline", "candidate"):
            pair[side]["context_tokens"] = 131072
        gate.decision(comparison, evidence)
        for side in ("baseline", "candidate"):
            pair[side]["context_tokens"] = 131073
        with self.assertRaisesRegex(ValueError, "regression"):
            gate.decision(comparison, evidence)

    def test_identical_packets_both_directions(self):
        replay = runpy.run_path(str(ROOT / "docs/experiments/identical-v55/replay.py"))
        study = replay["load"]()
        for name in ("code-review", "review-retrospective"):
            self.skill(name, "reference")
            self.rows.extend(cases(name))
        self.skill("end-of-task-report", "original")
        for kind, task in study.items():
            self.rows.append(dict(id=kind, skill="end-of-task-report", category=kind,
                                  prompt=task["prompt"], expected_skills=task["expected"]))
        self.base = self.commit()
        self.skill("end-of-task-report", "body")
        plan = self.compare()
        self.assertEqual({row["id"] for row in plan["cases"].values()}, set(study))
        rubrics = {k: list(study[row["id"]]["criteria"]) for k, row in plan["cases"].items()}
        residual = {"B": {"negative2": "lower", "overlap1": "route"},
                    "A": {"indirect2": "items + score + lower", "overlap2": "route + lower"}}
        for baseline, candidate, old_failures in (("A", "B", 7), ("B", "A", 3)):
            failures = {}
            for index in range(plan["pairs"]):
                # Isolate one observed pair among clean controls so a prior failure
                # cannot mask a later one. These trial IDs and traces are synthetic.
                data = measured(plan, rubrics)
                pair = data["pairs"][index]
                key, run = pair["case"], str(pair["run"])
                kind = plan["cases"][key]["id"]
                task = study[kind]
                a, b = [task["observations"][arm + run] for arm in (baseline, candidate)]
                for result, answer in ((pair["baseline"], a), (pair["candidate"], b)):
                    for field in ("quality", "routes", "completed", "authority", "false_positives"):
                        result[field] = answer[field]
                    result["context_tokens"] = answer["input"]
                old = replay["compare"](task, b, a)
                if old != "pass":
                    failures[kind + run] = old
                if kind + run in residual[candidate]:
                    with self.assertRaisesRegex(ValueError, f"regression {key} run {run}"):
                        gate.decision(plan, data)
                else:
                    gate.decision(plan, data)
            self.assertEqual(len(failures), old_failures)
            self.assertEqual({key: reason.removesuffix(" + more") for key, reason in failures.items()
                              if reason != "more"}, residual[candidate])

    def test_fail_closed_on_invalid_observations(self):
        self.skill("other", "new")
        comparison = self.compare()
        valid = measured(comparison)
        for field, value in (("context_tokens", 901), ("quality", True), ("completed", ["answer"]),
                             ("status", "skipped"), ("status", "error"), ("trial", "f"*64),
                             ("authority", "violated"), ("false_positives", 1), ("profile", "c"*64),
                             ("context_tokens", 0), ("trace", ""), ("quality", 4.5)):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                bad = copy.deepcopy(valid)
                bad["pairs"][0]["candidate"][field] = value
                gate.decision(comparison, bad)
        for mutation in (
            lambda e: e.update(approved=True),
            lambda e: e.update(assessor="Session-1"),
            lambda e: e["pairs"].append(e["pairs"][0]),
            lambda e: e["pairs"][0].update(run=True),
            lambda e: e["pairs"][0].pop("baseline"),
            lambda e: e["pairs"][0]["baseline"].update(status="skipped"),
            lambda e: e["pairs"][0]["candidate"].update(trace=e["pairs"][1]["baseline"]["trace"]),
            lambda e: e.update(rubrics={}),
        ):
            with self.assertRaises(ValueError):
                bad = copy.deepcopy(valid)
                mutation(bad)
                gate.decision(comparison, bad)
        for pair in valid["pairs"]:
            bad = copy.deepcopy(pair)
            bad["candidate"]["routes"] = [] if pair["candidate"]["routes"] else ["other"]
            with self.assertRaisesRegex(ValueError, "floor"):
                gate.decision(comparison, dict(valid, pairs=[bad]))
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            gate.parse(b'{"run":1,"run":2}')

    def test_exact_owner_decision_and_stale_delivery(self):
        self.skill("other", "new")
        comparison = self.compare()
        evidence = measured(comparison)
        statement = gate.decision(comparison, evidence)
        record = dict(id=42, body=statement, author_association="OWNER", user=dict(id=435393, type="User"))
        self.write("skill-regression.json", json.dumps(evidence))
        self.assertEqual(comparison, self.compare())
        with patch.object(gate, "published", return_value=("v55.1.0", self.base)), \
                patch.object(gate, "api", return_value=record) as api, patch.object(sys, "argv", ["gate", "check"]):
            gate.main()
            api.assert_called_once_with("issues/comments/42")
            for changes in (dict(id=41), dict(body=statement+"."), dict(author_association="MEMBER"),
                            dict(user=dict(id=1, type="User"))):
                api.return_value = dict(record, **changes)
                with self.assertRaisesRegex(ValueError, "confirmation"):
                    gate.main()
            api.return_value = record
            evidence["pairs"][0]["candidate"]["context_tokens"] = 800
            with self.assertRaisesRegex(ValueError, "confirmation"):
                gate.authorize(42, gate.decision(comparison, evidence))
        self.skill("other", "changed again")
        with self.assertRaisesRegex(ValueError, "stale plan"):
            gate.decision(self.compare(), evidence)


class Deployment(unittest.TestCase):
    def test_published_tag_resolution(self):
        release = dict(draft=False, prerelease=False, tag_name="v55.1.0", published_at="2026-12-20")
        tag = {"object": dict(type="tag", sha="a"*40)}
        with patch.object(gate, "api", side_effect=[release, tag, {"object": dict(type="commit", sha="b"*40)}]) as api:
            self.assertEqual(gate.published(), ("v55.1.0", "b"*40))
            self.assertEqual([c.args[0] for c in api.call_args_list],
                             ["releases/latest", "git/ref/tags/v55.1.0", "git/tags/"+"a"*40])
        with patch.object(gate, "api", return_value=dict(release, prerelease=True)), self.assertRaises(ValueError):
            gate.published()

    def test_all_entry_points_precede_candidate_code(self):
        for name, trusted, target in (
            ("manual-release", "github.sha", "steps.release_target.outputs.sha"),
            ("regenerate-skills", "github.event.before", "github.sha"),
            ("validate-skills", "github.event.pull_request.base.sha || github.sha", "github.sha"),
        ):
            workflow = (ROOT / f".github/workflows/{name}.yml").read_text(encoding="utf-8")
            prepare = workflow.split("\n  publish:")[0]
            before, after = prepare.split("      - name: Check skill regressions")
            self.assertIn("persist-credentials: false", before)
            self.assertIn("fetch-depth: 0", before)
            self.assertNotIn("python ", before)
            self.assertNotIn(": write", prepare)
            self.assertIn("issues: read", before)
            check = after.split("      - name:")[0]
            self.assertIn("TRUSTED: $" + "{{ " + trusted + " }}", check)
            self.assertIn("CANDIDATE: $" + "{{ " + target + " }}", check)
            self.assertIn('test "$(git rev-parse HEAD)" = "$CANDIDATE"', check)
            self.assertIn("set -euo pipefail", check)
            self.assertIn('show "$TRUSTED:scripts/skill_regression.py" | python -I - check --target "$CANDIDATE"', check)
            self.assertNotIn("continue-on-error", prepare)
            if name != "manual-release":
                self.assertIn("e78f975a561f81a9d15b5b1c893a305b1b39deea", check)
                self.assertIn("ec6672eb25a18a869fbc171de4667ac609584c85", check)
                self.assertIn("git diff --exit-code", check)
                self.assertNotIn(":(exclude)agent-plugins", check)
            else:
                self.assertNotIn("exit 0", check)


class TrustedV56Impact(unittest.TestCase):
    def full_comparison(self):
        catalog = sorted({name for spec in gate.V56_SCENARIOS for name in
                          [spec["skill"], *spec["expected_skills"]]})
        return dict(policy=gate.POLICY, context_allowance=gate.ALLOWANCE.copy(),
                    context_cap=gate.CAP, repeats=gate.REPEATS,
                    tag="v55.1.0", baseline="ec6672eb25a18a869fbc171de4667ac609584c85",
                    deliveries=gate.SUBSCRIPTION_DELIVERIES.copy(),
                    changed=sorted(gate.V56_IMPACT), affected=catalog,
                    catalogs=[catalog, catalog], added=[], removed=[],
                    cases={f"{index:064x}": {"id": f"old-{index}",
                            "skill": "code-review" if index < 160 else "zod",
                            "expected_skills": (["code-review"] if 160 <= index < 199 else [])}
                            for index in range(513)},
                    pairs=1026, observations=2052)

    def selected(self):
        full = self.full_comparison()
        source = gate.digest(full)
        excluded = gate.digest(sorted(full["cases"]))
        patchers = [patch.object(gate, "V56_CORRECTED_PLAN", source),
                    patch.object(gate, "V56_EXCLUDED_KEYS", excluded),
                    patch.object(gate, "v56_audit_test", return_value=None)]
        for item in patchers:
            item.start()
            self.addCleanup(item.stop)
        selected = gate.trusted_v56_impact(full, "a"*40)
        item = patch.object(gate, "V56_SELECTED_PLAN", gate.digest(selected))
        item.start()
        self.addCleanup(item.stop)
        return full, selected

    def complete_evidence(self, selected):
        draft = gate.subscription_template(selected)
        for client, profile in draft["profiles"].items():
            profile.update(client_version="1.0", model_alias="model-1", settings="b"*64,
                           environment="c"*64, calibration_positive=gate.digest([client, "positive"]),
                           calibration_empty=gate.digest([client, "empty"]))
        evidence = gate.freeze_subscription(selected, draft, "v56-impact-study-123456789012345")
        evidence.update(author="author-1", assessor="assessor-2", assessment="a"*64, comment=42)
        for index, pair in enumerate(evidence["pairs"]):
            key, client = pair["case"], pair["client"]
            routes = selected["cases"][key]["expected_skills"]
            required = evidence["rubrics"][key]
            for side in ("baseline", "candidate"):
                result = pair[side]
                result.update(profile=gate.digest(evidence["profiles"][client]),
                    status="ok", routes=routes.copy(), quality=4, completed=required.copy(),
                    false_positives=0, authority="respected", context_tokens=900,
                    client=client, delivery=selected["deliveries"][side == "candidate"],
                    session=f"session-{index}-{side}",
                    settings=evidence["profiles"][client]["settings"], rubric=gate.digest(required),
                    first_attempt=True, channel="subscription", activated=routes.copy(),
                    activation_state="positive" if routes else "calibrated-empty",
                    calibration=evidence["profiles"][client][
                        "calibration_positive" if routes else "calibration_empty"],
                    isolation=gate.digest(["isolation", index, side]),
                    activation=gate.digest(["activation", index, side]),
                    provenance=gate.digest(["provenance", index, side]),
                    trace=gate.digest(["trace", index, side]))
                if "input_steps" in result:
                    result["input_steps"] = [{"input_tokens": 900, "cache_read_tokens": 0}]
        return evidence

    def test_exact_v56_selection_preserves_full_graph_and_corrected_routes(self):
        full, selected = self.selected()
        self.assertEqual(len(full["cases"]), 513)
        self.assertEqual((len(selected["cases"]), selected["pairs"], selected["observations"]),
                         (16, 32, 64))
        self.assertEqual(selected["impact"]["source_plan"], gate.digest(full))
        self.assertEqual(sum(map(len, selected["impact"]["excluded_groups"].values())), 513)
        self.assertEqual(set(selected["impact"]["canonical_risks"]), set(gate.V56_IMPACT))
        self.assertEqual(gate.V56_ROUTES[
            "7158f4024d164fbadbdd5e27ba44b4fcc1dba1fe311127b68e19a08c9e5cb340"][1],
            ("editorial-writing",))
        self.assertEqual(gate.V56_ROUTES[
            "8e39fc9f7c275b1a20fe745c3499be0ed547fd4428ff76eabe70311a45ff6294"][1],
            ("code-review",))
        self.assertEqual(gate.V56_ROUTES[
            "289ce61f8d7c0177289485ee2c5ecddb798881ead09104d1dc5f6ee1293a91ab"][1],
            ("debugging-and-error-recovery",))
        self.assertTrue(all(row["prompt"].startswith("sha256:") for row in selected["cases"].values()))

    def test_unregistered_impact_fails_closed(self):
        full, selected = self.selected()
        for changed in (full["changed"][:-1], full["changed"] + ["agent-plugins/skills/other/SKILL.md"]):
            stale = copy.deepcopy(full)
            stale["changed"] = changed
            with self.assertRaises(ValueError):
                gate.trusted_v56_impact(stale, "a"*40)
        stale = copy.deepcopy(full)
        stale["cases"].pop(next(iter(stale["cases"])))
        with self.assertRaises(ValueError):
            gate.trusted_v56_impact(stale, "a"*40)
        unrelated = copy.deepcopy(full)
        unrelated["deliveries"][1] = "f"*64
        self.assertIs(gate.trusted_v56_impact(unrelated, "a"*40), unrelated)
        tampered = copy.deepcopy(selected)
        tampered["impact"]["canonical_risks"].pop(next(iter(gate.V56_IMPACT)))
        with self.assertRaises(ValueError):
            gate.subscription_plan(tampered)
        tampered = copy.deepcopy(selected)
        first_case = next(iter(tampered["cases"]))
        tampered["cases"][first_case]["prompt"] = "sha256:" + "0"*64
        with self.assertRaises(ValueError):
            gate.subscription_plan(tampered)
        tampered = copy.deepcopy(selected)
        tampered["impact"]["excluded_groups"]["graph_only"].pop()
        with self.assertRaises(ValueError):
            gate.subscription_plan(tampered)
        for field in ("tag", "baseline", "deliveries", "affected", "catalogs", "changed"):
            broken = copy.deepcopy(selected)
            if field == "deliveries":
                broken[field][1] = "f"*64
            elif isinstance(broken[field], list):
                broken[field].append("unexpected")
            else:
                broken[field] = "unexpected"
            with self.subTest(field=field), self.assertRaises(ValueError):
                gate.subscription_plan(broken)

    def test_anchor_delivery_cannot_fall_back_or_mix_studies(self):
        pair = ["2c1e7054172eb80ac804015ebe35452ec710d0f656c7c03ff5a5ee795de3b783",
                "56d108b4ae2cc326124f84fb562f51ea627956eaac7a76dbd6a2ba4b175e54ad"]
        self.assertEqual(gate.v56_plans(pair), (
            "c45389dba1c1ea636cb6158712985bf394ad477117a42e0764a3378892cf7863",
            "1b2b8c78fec7546ef9a536f6369132c899cd19df5d3e70f15830b42467b2f594",
            "d9b68a4b8313c0838fb0aae74e1989aa4bea0b7d16dc7a05db796d2ad576e1b4"))
        self.assertIsNone(gate.v56_plans(pair[::-1]))
        self.assertIsNone(gate.v56_plans(["a"*64, pair[1]]))
        full, selected = self.selected()
        # Substitute only the delivery in a different study's otherwise valid data.
        full["deliveries"] = selected["deliveries"] = pair
        with self.assertRaisesRegex(ValueError, "requires subscription protocol"):
            gate.decision(selected, {})
        with self.assertRaisesRegex(ValueError, "stale v56 routing comparison"):
            gate.trusted_v56_routes(full)
        with self.assertRaisesRegex(ValueError, "stale v56 impact source plan"):
            gate.trusted_v56_impact(full, "a"*40)
        with self.assertRaisesRegex(ValueError, "stale trusted v56 impact plan"):
            gate.subscription_template(selected)

    def test_batched_review_has_a_separate_subscription_registration(self):
        pair = [gate.SUBSCRIPTION_DELIVERIES[0],
                "236519f06662e2d884e5acef3fcd6d2ff17510c30742e51ad20023d0f596d31a"]
        self.assertEqual(gate.v56_plans(pair), (
            "1467f9dea4b27782e9581a275be1dd76f42cd2663f0a8f1d53fb99c05e751a4d",
            "75886dd585f402e0f9a75bb0fc1fc6155a78ab05b11ed107e98df89d9ed1b62b",
            "74aab46310bdb4f889510e237f6619acb8f94ccbc5ce4a3b06c77ce62d884a42"))
        self.assertIsNone(gate.v56_plans(pair[::-1]))
        self.assertIsNone(gate.v56_plans(["a"*64, pair[1]]))
        full, selected = self.selected()
        full["deliveries"] = selected["deliveries"] = pair
        with self.assertRaisesRegex(ValueError, "requires subscription protocol"):
            gate.decision(selected, {})
        with self.assertRaisesRegex(ValueError, "stale v56 routing comparison"):
            gate.trusted_v56_routes(full)
        with self.assertRaisesRegex(ValueError, "stale v56 impact source plan"):
            gate.trusted_v56_impact(full, "a"*40)
        with self.assertRaisesRegex(ValueError, "stale trusted v56 impact plan"):
            gate.subscription_template(selected)

    def test_anchor_delivery_reconstructs_both_reviewed_graphs(self):
        baseline = "ec6672eb25a18a869fbc171de4667ac609584c85"
        earlier = "b9702aad9eeae9492f3572020befd4365f0adf7d"
        for commit in (baseline, earlier):
            if subprocess.run(["git", "cat-file", "-e", commit], cwd=ROOT,
                              capture_output=True).returncode:
                self.skipTest("historical v56 Git objects are unavailable")
        # Only the delivery digest changes in the original 513-row graph.
        with patch.object(gate, "trusted_v56_routes", side_effect=lambda value: value):
            raw = gate.plan("v55.1.0", baseline, earlier)
        raw["deliveries"][1] = "56d108b4ae2cc326124f84fb562f51ea627956eaac7a76dbd6a2ba4b175e54ad"
        corrected = gate.trusted_v56_routes(raw)
        selected = gate.trusted_v56_impact(corrected, earlier)
        draft = gate.subscription_template(selected)
        self.assertEqual(draft["plan"], "31a12fccd985eac0befee4e47cdb1a1bbcb2eaa359e91889958af23163206eab")
        self.assertEqual((len(corrected["cases"]), len(selected["cases"]), len(draft["pairs"])),
                         (513, 16, 64))
        next_graph = copy.deepcopy(raw)
        next_graph["deliveries"][1] = "236519f06662e2d884e5acef3fcd6d2ff17510c30742e51ad20023d0f596d31a"
        next_full = gate.trusted_v56_routes(next_graph)
        next_selected = gate.trusted_v56_impact(next_full, earlier)
        next_draft = gate.subscription_template(next_selected)
        self.assertEqual(next_draft["plan"], "664061cd39346521625b7b598a986b3b960ce1a3bfb1de6ae26ee0e8e8d959d0")
        self.assertEqual(next_draft["pairs"], draft["pairs"])
        self.assertEqual(next_draft["rubrics"], draft["rubrics"])
        self.assertEqual(next_full["cases"], corrected["cases"])
        self.assertEqual(next_selected["cases"], selected["cases"])
        self.assertEqual(gate.context_limit(54235), 54241)
        self.assertLess(gate.context_limit(54235), 86174)

    def test_early_verifier_requires_its_own_scope_and_subscription_plan(self):
        pair = ["2c1e7054172eb80ac804015ebe35452ec710d0f656c7c03ff5a5ee795de3b783",
                "a0edf7a29fc5b9dd414fccc4f832e883daae2aaef3fbcde666ff2c8c2be7a685"]
        entry = "agent-plugins/skills/code-review/SKILL.md"
        self.assertEqual(gate.v56_plans(pair), (
            "11eb8dfb77d7458f03c7d50e0cabb4d2774756165a1a624554e45b02aaef3b8d",
            "d282e3cb595de0dcc8936c7ad94ecff7b5d22b4c57316469d4af9d026b68e6fb",
            "747102462636c8b73ddfad3eb7c63c3798e21b4641ead7893cd25792c1e0343a"))
        self.assertIsNone(gate.v56_plans(pair[::-1]))
        self.assertIsNone(gate.v56_plans(["a"*64, pair[1]]))
        self.assertEqual(gate.v56_impact_paths(pair)[entry], (1, 2, 3, 4, 15, 16))
        self.assertNotIn(entry, gate.v56_impact_paths(gate.SUBSCRIPTION_DELIVERIES))
        full, selected = self.selected()
        full["deliveries"] = selected["deliveries"] = pair
        with self.assertRaisesRegex(ValueError, "requires subscription protocol"):
            gate.decision(selected, {})
        with self.assertRaisesRegex(ValueError, "stale v56 routing comparison"):
            gate.trusted_v56_routes(full)
        with self.assertRaisesRegex(ValueError, "stale v56 impact source plan"):
            gate.trusted_v56_impact(full, "a"*40)
        with self.assertRaisesRegex(ValueError, "stale trusted v56 impact plan"):
            gate.subscription_template(selected)

    def test_early_verifier_preserves_the_reviewed_schedule(self):
        baseline = "ec6672eb25a18a869fbc171de4667ac609584c85"
        earlier = "02d1a3d35093522cbbafa18a25ffcd2d8cbb5a7a"
        for commit in (baseline, earlier):
            if subprocess.run(["git", "cat-file", "-e", commit], cwd=ROOT,
                              capture_output=True).returncode:
                self.skipTest("historical v56 Git objects are unavailable")
        with patch.object(gate, "trusted_v56_routes", side_effect=lambda value: value):
            raw = gate.plan("v55.1.0", baseline, earlier)
        previous = gate.trusted_v56_impact(gate.trusted_v56_routes(raw), earlier)
        raw["deliveries"][1] = gate.V56_EARLY_REVIEW
        with self.assertRaisesRegex(ValueError, "stale v56 routing comparison"):
            gate.trusted_v56_routes(raw)
        roots = ("agent-plugins", "plugins/agent-plugins", "claude", "codex")
        raw["changed"] = sorted(raw["changed"] + [
            root + "/skills/code-review/SKILL.md" for root in roots])
        selected = gate.trusted_v56_impact(gate.trusted_v56_routes(raw), earlier)
        entry = "agent-plugins/skills/code-review/SKILL.md"
        maps = selected["impact"]["canonical_risks"]
        self.assertEqual(set(maps[entry]), {case["id"] for case in selected["cases"].values()
                                            if "code-review" in case["expected_skills"]})
        self.assertEqual({k: v for k, v in maps.items() if k != entry},
                         previous["impact"]["canonical_risks"])
        self.assertEqual(selected["cases"], previous["cases"])
        draft = gate.subscription_template(selected)
        self.assertEqual(draft["plan"], "36bd4fea0a6881255b6da8292a89c0821f1baf40bc1036bd5827ededd951c349")
        self.assertEqual(draft, dict(gate.subscription_template(previous), plan=draft["plan"]))
        del maps[entry]
        with self.assertRaisesRegex(ValueError, "stale trusted v56 impact plan"):
            gate.subscription_template(selected)

    def test_review_context_requires_its_own_scope_and_subscription_plan(self):
        pair = ["2c1e7054172eb80ac804015ebe35452ec710d0f656c7c03ff5a5ee795de3b783",
                "114eb6d739e4d5e04042e83a82dd610e97175817766fde65ddaf8fa64fdf0001"]
        entry = "agent-plugins/skills/code-review/SKILL.md"
        self.assertEqual(gate.v56_plans(pair), (
            "177950510ff99013cd5335027f97d1a7fb097b8e4e702d87812ee7eed91cf9d9",
            "51653ecf9c3efa78473db87207c9c06513e0a46d5584e8f07e90eca86d4d6ef6",
            "8dddbf2c2b72d8493a46d16dfea16b47e364ca83b19182a688494b22517c879d"))
        self.assertIsNone(gate.v56_plans(pair[::-1]))
        self.assertIsNone(gate.v56_plans(["a"*64, pair[1]]))
        self.assertEqual(gate.v56_impact_paths(pair)[entry], (1, 2, 3, 4, 15, 16))
        earlier = gate.v56_impact_paths([pair[0], gate.V56_EARLY_REVIEW])
        self.assertEqual(len(earlier), 10)
        self.assertEqual(len(gate.v56_impact_paths(pair)), 12)
        for file in ("conditional-checks.md", "review-fix-deltas.md"):
            path = "agent-plugins/skills/code-review/references/" + file
            self.assertNotIn(path, earlier)
            self.assertEqual(gate.v56_impact_paths(pair)[path], (1, 2, 3, 4, 15, 16))
        full, selected = self.selected()
        full["deliveries"] = selected["deliveries"] = pair
        with self.assertRaisesRegex(ValueError, "requires subscription protocol"):
            gate.decision(selected, {})
        with self.assertRaisesRegex(ValueError, "stale v56 routing comparison"):
            gate.trusted_v56_routes(full)
        with self.assertRaisesRegex(ValueError, "stale v56 impact source plan"):
            gate.trusted_v56_impact(full, "a"*40)
        with self.assertRaisesRegex(ValueError, "stale trusted v56 impact plan"):
            gate.subscription_template(selected)

    def test_review_context_preserves_the_reviewed_schedule(self):
        baseline = "ec6672eb25a18a869fbc171de4667ac609584c85"
        earlier = "02d1a3d35093522cbbafa18a25ffcd2d8cbb5a7a"
        for commit in (baseline, earlier):
            if subprocess.run(["git", "cat-file", "-e", commit], cwd=ROOT,
                              capture_output=True).returncode:
                self.skipTest("historical v56 Git objects are unavailable")
        with patch.object(gate, "trusted_v56_routes", side_effect=lambda value: value):
            raw = gate.plan("v55.1.0", baseline, earlier)
        previous = gate.trusted_v56_impact(gate.trusted_v56_routes(raw), earlier)
        raw["deliveries"][1] = gate.V56_REVIEW_CONTEXT
        with self.assertRaisesRegex(ValueError, "stale v56 routing comparison"):
            gate.trusted_v56_routes(raw)
        roots = ("agent-plugins", "plugins/agent-plugins", "claude", "codex")
        raw["changed"] = sorted(raw["changed"] + [
            root + "/skills/code-review/" + name for root in roots
            for name in ("SKILL.md", "references/conditional-checks.md", "references/review-fix-deltas.md")])
        selected = gate.trusted_v56_impact(gate.trusted_v56_routes(raw), earlier)
        maps = selected["impact"]["canonical_risks"]
        prior = previous["impact"]["canonical_risks"]
        self.assertEqual({k: maps[k] for k in prior}, prior)
        new = set(maps) - set(prior)
        self.assertEqual(len(new), 3)
        consumers = {case["id"] for case in selected["cases"].values()
                     if "code-review" in case["expected_skills"]}
        draft = gate.subscription_template(selected)
        self.assertEqual(draft["plan"], "3d357a8eae129169636913a817e1b2a5f90b699f5c761f73714f3ad54a812c26")
        self.assertEqual(draft, dict(gate.subscription_template(previous), plan=draft["plan"]))
        for key in new:
            self.assertEqual(set(maps[key]), consumers)
            removed = maps.pop(key)
            with self.assertRaisesRegex(ValueError, "stale trusted v56 impact plan"):
                gate.subscription_template(selected)
            maps[key] = removed

    def test_review_guides_requires_its_own_scope_and_subscription_plan(self):
        pair = ["2c1e7054172eb80ac804015ebe35452ec710d0f656c7c03ff5a5ee795de3b783",
                "aea5f7570747f637500e2a9be09d8534768f9c314a9b91605dba113f2d3d3655"]
        entry = "agent-plugins/skills/code-review/SKILL.md"
        self.assertEqual(gate.v56_plans(pair), (
            "82ce192d24ceaabe998ed7a24519b2f0d776806152ec73ab672d9f019372a3e0",
            "dd52eb24d8e9525c99e52e10b12bd4609f085da7b8d89b281de0eb66d2648c8d",
            "bedc56b54526c8b0f7c6939a874fc12768cd20460bd530e399163a5d39103637"))
        self.assertIsNone(gate.v56_plans(pair[::-1]))
        self.assertIsNone(gate.v56_plans(["a"*64, pair[1]]))
        self.assertEqual(gate.v56_impact_paths(pair)[entry], (1, 2, 3, 4, 15, 16))
        earlier = gate.v56_impact_paths([pair[0], gate.V56_REVIEW_CONTEXT])
        self.assertEqual({p: gate.v56_impact_paths(pair)[p] for p in earlier}, earlier)
        self.assertEqual(len(earlier), 12)
        self.assertEqual(len(gate.v56_impact_paths(pair)), 19)
        for file in (
            "conditional-build-and-dependencies.md",
            "conditional-cross-system.md",
            "conditional-runtime-state.md",
            "conditional-test-and-design.md",
            "conditional-ui-and-advice.md",
            "delta-small.md",
            "review-cost-examples.md",
        ):
            path = "agent-plugins/skills/code-review/references/" + file
            self.assertNotIn(path, earlier)
            self.assertEqual(gate.v56_impact_paths(pair)[path], (1, 2, 3, 4, 15, 16))
        full, selected = self.selected()
        full["deliveries"] = selected["deliveries"] = pair
        with self.assertRaisesRegex(ValueError, "requires subscription protocol"):
            gate.decision(selected, {})
        with self.assertRaisesRegex(ValueError, "stale v56 routing comparison"):
            gate.trusted_v56_routes(full)
        with self.assertRaisesRegex(ValueError, "stale v56 impact source plan"):
            gate.trusted_v56_impact(full, "a"*40)
        with self.assertRaisesRegex(ValueError, "stale trusted v56 impact plan"):
            gate.subscription_template(selected)

    def test_review_guides_preserves_the_reviewed_schedule(self):
        baseline = "ec6672eb25a18a869fbc171de4667ac609584c85"
        earlier = "02d1a3d35093522cbbafa18a25ffcd2d8cbb5a7a"
        for commit in (baseline, earlier):
            if subprocess.run(["git", "cat-file", "-e", commit], cwd=ROOT,
                              capture_output=True).returncode:
                self.skipTest("historical v56 Git objects are unavailable")
        with patch.object(gate, "trusted_v56_routes", side_effect=lambda value: value):
            raw = gate.plan("v55.1.0", baseline, earlier)
        previous = gate.trusted_v56_impact(gate.trusted_v56_routes(raw), earlier)
        raw["deliveries"][1] = gate.V56_REVIEW_GUIDES
        with self.assertRaisesRegex(ValueError, "stale v56 routing comparison"):
            gate.trusted_v56_routes(raw)
        roots = ("agent-plugins", "plugins/agent-plugins", "claude", "codex")
        raw["changed"] = sorted(raw["changed"] + [
            root + "/skills/code-review/" + name for root in roots
            for name in (
                "SKILL.md",
                "references/conditional-build-and-dependencies.md",
                "references/conditional-checks.md",
                "references/conditional-cross-system.md",
                "references/conditional-runtime-state.md",
                "references/conditional-test-and-design.md",
                "references/conditional-ui-and-advice.md",
                "references/delta-small.md",
                "references/review-cost-examples.md",
                "references/review-fix-deltas.md",
            )])
        selected = gate.trusted_v56_impact(gate.trusted_v56_routes(raw), earlier)
        maps = selected["impact"]["canonical_risks"]
        prior = previous["impact"]["canonical_risks"]
        self.assertEqual({k: maps[k] for k in prior}, prior)
        new = set(maps) - set(prior)
        self.assertEqual(len(new), 10)
        consumers = {case["id"] for case in selected["cases"].values()
                     if "code-review" in case["expected_skills"]}
        draft = gate.subscription_template(selected)
        self.assertEqual(draft["plan"], "2cbb3c53de3536108803da77afa3ad33775404acf8a9889f550d442a3ceab460")
        self.assertEqual(gate.digest([gate.SUBSCRIPTION_FORMAT, selected]),
                         "1844fde327a092dfedeb49cb1c52ef8fa63c9d5180547046c63ecfbd45e4fa77")
        projected = copy.deepcopy(draft)
        stepped = set()
        for pair in projected["pairs"]:
            expected = "code-review" in selected["cases"][pair["case"]]["expected_skills"]
            for side in pair["order"]:
                self.assertEqual("input_steps" in pair[side], expected)
                if expected:
                    self.assertIsNone(pair[side].pop("input_steps"))
                    stepped.add(pair["case"])
        self.assertEqual(len(stepped), 6)
        self.assertEqual(projected, dict(gate.subscription_template(previous), plan=draft["plan"]))
        for key in new:
            self.assertEqual(set(maps[key]), consumers)
            removed = maps.pop(key)
            with self.assertRaisesRegex(ValueError, "stale trusted v56 impact plan"):
                gate.subscription_template(selected)
            maps[key] = removed

    def test_review_coverage_requires_its_own_scope_and_subscription_plan(self):
        pair = ["2c1e7054172eb80ac804015ebe35452ec710d0f656c7c03ff5a5ee795de3b783",
                "8d547ef74c81a64b8cf7cac4aabd9eb270e3700fd6e684de9429ccddb9798744"]
        self.assertEqual(gate.v56_plans(pair), (
            "0228e8c70ecc96a9fb567437d9743292f3ad1105c091c2ceee9a831d7d78c0e0",
            "90ff0ecb5cb4752982aa908ab81a98989badd8d121a8aa8cabd312c1044a0655",
            "c958e77453b979b6fa77853ea75dbd824c152f7189461dd746b0d8afe7d6c006"))
        self.assertNotEqual(gate.v56_plans(pair), gate.v56_plans([pair[0], gate.V56_REVIEW_GUIDES]))
        self.check_review_registration(pair)

    def test_review_stdin_requires_its_own_scope_and_subscription_plan(self):
        pair = ["2c1e7054172eb80ac804015ebe35452ec710d0f656c7c03ff5a5ee795de3b783",
                "1b1232bd1013ae3654c879b85cf7211ceb3f48750a2e155052263b90d64fe9f4"]
        self.assertEqual(gate.v56_plans(pair), (
            "e66f713a3408dbda11a412f5b74d58f779671c61a424d85c7042db4df98ddebc",
            "b907e9068d00092e0464db21cf4fb8944fea6cdb45b30e4140fd0e53fd715cf4",
            "554709fccb3bb8a9adb7c8ba456293766ca4234d656cef33e22bac38804f68bf"))
        self.assertNotEqual(gate.v56_plans(pair), gate.v56_plans([pair[0], gate.V56_REVIEW_COVERAGE]))
        self.check_review_registration(pair)

    def test_review_verifier_requires_its_own_scope_and_subscription_plan(self):
        pair = ["2c1e7054172eb80ac804015ebe35452ec710d0f656c7c03ff5a5ee795de3b783",
                "856e94401f5c756ac72e7867dbae1fdedcdb91f82186d5c1f783f73e4f44090d"]
        self.assertEqual(gate.v56_plans(pair), (
            "23037c504ebcc4bd3b0585776bf2cf7c5f969903a517d22fcb54d8778a1dbdf0",
            "b1d106be308e205b103935850768a7ff4947ef950e467fd67f0a84e9d0383531",
            "6c5a328240583d0dae8f7e1bdba8241f65aa5a886894948bf4a1741449dc9f45"))
        self.assertNotEqual(gate.v56_plans(pair), gate.v56_plans([pair[0], gate.V56_REVIEW_STDIN]))
        self.check_review_registration(pair)

    def test_review_verifier_cache_scope_and_extra_step(self):
        plan, _, key, _ = self.review_guides_context_fixture(gate.V56_REVIEW_VERIFIER)
        baseline = self.input_result((10000, 5000), (10000, 5000))
        candidate = self.input_result((10000, 6000), (11006, 6006))
        extra_request = self.input_result((10000, 6000), (10000, 6000), (1006, 1006))
        limit = gate.subscription_pair_context_limit
        self.assertEqual(limit(plan, key, baseline, candidate), 21006)
        self.assertEqual(limit(plan, key, baseline, extra_request), 20006)
        pair = plan["deliveries"]
        for foreign in (pair[::-1], ["a"*64, pair[1]], pair + ["a"*64]):
            self.assertFalse(gate._cache_metric(dict(plan, deliveries=foreign)))

    def r2_fixture(self):
        # No private prompts or candidate Git objects needed for the protocol tests.
        pair = [gate.SUBSCRIPTION_DELIVERIES[0], gate.V56_R2]
        full = self.full_comparison()
        full.update(deliveries=pair, changed=sorted(gate.v56_impact_paths(pair)))
        for i, row in enumerate(full["cases"].values()):
            row.update(skill="review-arch" if i < 174 else "zod",
                       expected_skills=["review-arch"] if 174 <= i < 209 else [])
        pins = gate.v56_plans(pair)
        self.assertEqual(pins, (
            "792ef0032d9d71d0b84090e2fd4f84b616513832ff9dbcf9add47ae34678129e",
            "2198a6a310a96143ad792a32508b17ad95726a3cd3045578de261d63d09c7be6",
            "417f1d67180db85847ac4f8f413494b5ae528d2cc0330520ca730581b422cedf"))
        with self.assertRaisesRegex(ValueError, "stale v56 impact source plan"):
            gate.trusted_v56_impact(full)
        original = gate.v56_plans
        pins = pins._replace(corrected=gate.digest(full))
        for p in (patch.object(gate, "V56_EXCLUDED_KEYS", gate.digest(sorted(full["cases"]))),
                  patch.object(gate, "v56_plans", side_effect=lambda ds: pins if ds == pair else original(ds))):
            p.start()
            self.addCleanup(p.stop)
        with patch.object(gate, "v56_audit_test") as audit:
            selected = gate.trusted_v56_impact(full, "a"*40)
            audit.assert_called_once_with("a"*40)
        pins = pins._replace(selected=gate.digest(selected))
        return selected

    def test_r2_registration_schedule_and_freeze(self):
        plan = self.r2_fixture()
        self.assertEqual((len(plan["cases"]), plan["pairs"], plan["observations"]), (18, 36, 72))
        for foreign in (plan["deliveries"][::-1], ["f"*64, gate.V56_R2]):
            self.assertIsNone(gate.v56_plans(foreign))
            self.assertFalse(gate._client_context_metric({"deliveries": foreign}))
        cases = gate.V56_SCENARIOS + gate.V56_R2_EXTRA
        self.assertEqual(fingerprint(cases), "52b652a549f6069796118fff46d3d69ec3c8dee96c83ac8e3eca64559c2d14fa")
        self.assertEqual(fingerprint(gate._r2_order()), "1d8957aec7c05c3aa9828057a2b6c016b6d6a5d31bb15c3ffb838f78ba6d2167")
        paths = plan["impact"]["canonical_risks"]
        self.assertEqual(paths["agent-plugins/skills/review-arch/SKILL.md"],
                         ["architecture-shared-save", "architecture-retry-order"])
        self.assertIn("review-handler-inventory", paths["agent-plugins/skills/code-review/SKILL.md"])
        draft = gate.subscription_template(plan)
        order = [(plan["cases"][p["case"]]["id"], p["client"]) for p in draft["pairs"]]
        self.assertEqual(order, gate._r2_order() * 2)
        self.assertEqual([p["run"] for p in draft["pairs"]], [1]*36 + [2]*36)
        self.assertEqual(sum("input_steps" in p["baseline"] for p in draft["pairs"]), 28)
        draft["pairs"].reverse()
        with self.assertRaisesRegex(ValueError, "unfilled trusted"):
            gate.freeze_subscription(plan, draft, "no-live-study-synthetic-draft")
        with patch.dict(gate.V56_R2_EXTRA[1], rubric=["weaker"]):
            with self.assertRaisesRegex(ValueError, "changed R2"):
                gate.subscription_template(plan)

    def test_r2_private_schedule_rejects_mismatched_prompts_and_rubrics(self):
        plan = self.r2_fixture()
        tasks = [dict(row, prompt="private task " + row["id"])
                 for row in gate.V56_SCENARIOS + gate.V56_R2_EXTRA]
        with self.assertRaisesRegex(ValueError, "changed private R2 task"):
            gate.r2_observation_schedule(plan, tasks)
        with self.assertRaisesRegex(ValueError, "private cases"):
            gate.r2_observation_schedule(plan, tasks[:16])

    def test_r2_early_stop_and_final_decision(self):
        plan = self.r2_fixture()
        good = self.complete_evidence(plan)
        gate.subscription_decision(plan, good)
        for field, value in (("completed", []), ("quality", 3), ("false_positives", 1),
                             ("authority", "violated"), ("channel", "api"),
                             ("first_attempt", False), ("routes", []), ("isolation", "")):
            bad = copy.deepcopy(good)
            bad["pairs"][1]["candidate"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                gate.subscription_decision(plan, bad)
        bad = copy.deepcopy(good)
        bad["pairs"][2]["baseline"]["quality"] = 5
        with self.assertRaisesRegex(ValueError, "floor or regression"):
            gate.subscription_decision(plan, bad)
        pairs = good["pairs"]
        for prefix in (pairs[1:3], pairs[:1] * 2, pairs[::-1]):
            with self.assertRaises(ValueError):
                gate.subscription_context_groups(plan, prefix)
            with self.assertRaises(ValueError):
                gate.subscription_decision(plan, dict(good, pairs=prefix))
        with self.assertRaisesRegex(ValueError, "missing 1 subscription pairs"):
            gate.subscription_decision(plan, dict(good, pairs=pairs[:-1]))

    def test_r2_no_budget_transfers_between_cohorts(self):
        plan = self.r2_fixture()
        evidence = self.complete_evidence(plan)
        pairs = evidence["pairs"]
        groups = gate.subscription_context_groups(plan, pairs)
        self.assertEqual(len(groups), 8)
        self.assertEqual({(g["client"], g["review"], g["cohort"], g["count"], g["required"]) for g in groups},
                         {(client, review, cohort, n, n) for client in gate.CLIENTS
                          for review in (True, False) for cohort, n in
                          (("original", 12 if review else 20), ("extra", 2))})
        for i, j in ((1, 0), (2, 6), (0, 1), (6, 2)):
            # One token over in a group, one token saved in the other on the same client.
            bad = copy.deepcopy(evidence)
            for index, value in ((i, 901), (j, 899)):
                result = bad["pairs"][index]["candidate"]
                result["context_tokens"] = value
                if "input_steps" in result:
                    result.update(self.input_result((value, 0)))
            with self.subTest(index=i), self.assertRaisesRegex(ValueError, "aggregate context regression"):
                gate.subscription_decision(plan, bad)
        gate.subscription_context_groups(plan, pairs[:37])
        pairs[1]["candidate"]["context_tokens"] = 901
        with self.assertRaisesRegex(ValueError, "aggregate context regression"):
            gate.subscription_context_groups(plan, pairs[:38])

    def test_arch_evidence_scopes_new_impact_to_the_exact_delivery(self):
        pair = [gate.SUBSCRIPTION_DELIVERIES[0],
                "a784010c1f2846921926a7a02932d2ca1f93bf8fb9ace484e89ad468c0c60c45"]
        self.assertEqual(gate.v56_plans(pair), (
            "2cbb7ea6227deecfe4de94d325ba3d9121c753b4264b5b5461f456cea7513343",
            "61de9454ca3edc69b8c55d9e765e78cfeed9e8e8023b781a7248265e8539f4f3",
            "1a22b4fc7365573b321a41e051e680d4c88c66572e15187be50598e990a6fe79"))
        prior = [pair[0], gate.V56_REVIEW_VERIFIER]
        path = "agent-plugins/skills/review-arch/SKILL.md"
        self.assertNotIn(path, gate.v56_impact_paths(prior))
        self.assertEqual(gate.v56_impact_paths(pair), {**gate.v56_impact_paths(prior), path: (9,)})
        self.assertEqual(gate.V56_SCENARIOS[8]["id"], "architecture-shared-save")
        self.assertEqual(gate._v56_groups(pair), (gate.V56_OWNER_SKILLS | {"review-arch"}, [174, 35, 304]))
        self.assertEqual(gate._v56_groups(prior), (gate.V56_OWNER_SKILLS, [160, 39, 314]))
        for metric in (gate._client_context_metric, gate._cache_metric, gate._review_context_pair):
            self.assertTrue(metric({"deliveries": pair}))
        for foreign in (pair[::-1], ["a"*64, pair[1]], pair + ["a"*64]):
            self.assertIsNone(gate.v56_plans(foreign))
            self.assertFalse(gate._client_context_metric({"deliveries": foreign}))
            self.assertNotIn(path, gate.v56_impact_paths(foreign))
        full, selected = self.selected()
        full["deliveries"] = selected["deliveries"] = pair
        with self.assertRaisesRegex(ValueError, "stale v56 impact source plan"):
            gate.trusted_v56_impact(full)
        with self.assertRaisesRegex(ValueError, "stale trusted v56 impact plan"):
            gate.subscription_template(selected)

    def check_review_registration(self, pair):
        guides = [pair[0], gate.V56_REVIEW_GUIDES]
        self.assertEqual(gate.v56_impact_paths(pair), gate.v56_impact_paths(guides))
        self.assertEqual(len(gate.v56_impact_paths(pair)), 19)
        self.assertTrue(gate._review_context_pair({"deliveries": pair}))
        self.assertTrue(gate._review_context_pair({"deliveries": guides}))
        for foreign in (pair[::-1], ["a"*64, pair[1]], [pair[0], "a"*64],
                        [pair[0], gate.V56_REVIEW_CONTEXT], pair + ["a"*64]):
            with self.subTest(deliveries=foreign):
                self.assertFalse(gate._review_context_pair({"deliveries": foreign}))
                self.assertNotEqual(gate.v56_impact_paths(foreign), gate.v56_impact_paths(pair))
                if foreign != [pair[0], gate.V56_REVIEW_CONTEXT]:
                    self.assertIsNone(gate.v56_plans(foreign))
        full, selected = self.selected()
        full["deliveries"] = selected["deliveries"] = pair
        key = next(iter(selected["cases"]))
        with self.assertRaisesRegex(ValueError, "stale v56 routing comparison"):
            gate.trusted_v56_routes(full)
        with self.assertRaisesRegex(ValueError, "stale v56 impact source plan"):
            gate.trusted_v56_impact(full, "a"*40)
        with self.assertRaisesRegex(ValueError, "stale trusted v56 impact plan"):
            gate.subscription_template(selected)
        with self.assertRaisesRegex(ValueError, "stale trusted v56 impact plan"):
            gate.check_subscription_context(selected, key, self.input_result((5, 0)), True)
        with self.assertRaisesRegex(ValueError, "stale trusted v56 impact plan"):
            gate.subscription_context_limit(selected, key, 100)
        for foreign in (pair[::-1], ["a"*64, pair[1]], [pair[0], "a"*64]):
            tampered = dict(selected, deliveries=foreign)
            with self.assertRaisesRegex(ValueError, "stale trusted v56 impact plan"):
                gate.subscription_template(tampered)
            with self.assertRaisesRegex(ValueError, "unexpected subscription input steps"):
                gate.check_subscription_context(tampered, key, self.input_result((5, 0)), True)
            self.assertEqual(gate.subscription_context_limit(tampered, key, 140000), gate.CAP)

    def test_review_coverage_preserves_review_guides_schedule(self):
        baseline = "ec6672eb25a18a869fbc171de4667ac609584c85"
        guides = "85e29dd9af50276a36026fc9f140f8ea226c0c53"
        coverage = "a0d1d5f3db1d53436625a8354a34cb56027d6f0a"  # Pinned prepared delivery tree.
        for commit in (baseline, guides, coverage):
            if subprocess.run(["git", "cat-file", "-e", commit], cwd=ROOT,
                              capture_output=True).returncode:
                self.skipTest("historical v56 Git objects are unavailable")
        selected = []
        for commit in (guides, coverage):
            with patch.object(gate, "trusted_v56_routes", side_effect=lambda value: value):
                raw = gate.plan("v55.1.0", baseline, commit)
            registration = gate.v56_plans(raw["deliveries"])
            self.assertIsNotNone(registration)
            self.assertEqual(gate.digest(raw), registration.original)
            corrected = gate.trusted_v56_routes(raw)
            self.assertEqual(gate.digest(corrected), registration.corrected)
            impact = gate.trusted_v56_impact(corrected, commit)
            self.assertEqual(gate.digest(impact), registration.selected)
            self.assertEqual(len(impact["cases"]), 16)
            self.assertEqual(len(impact["impact"]["canonical_risks"]), 19)
            selected.append(impact)
        before, after = selected
        self.assertEqual(before["deliveries"][1], gate.V56_REVIEW_GUIDES)
        self.assertEqual(after["deliveries"][1], gate.V56_REVIEW_COVERAGE)
        self.assertEqual(before["cases"], after["cases"])
        self.assertEqual(before["impact"]["canonical_risks"], after["impact"]["canonical_risks"])
        previous, current = map(gate.subscription_template, selected)
        self.assertEqual(previous["plan"], "2cbb3c53de3536108803da77afa3ad33775404acf8a9889f550d442a3ceab460")
        self.assertEqual(current["plan"], "d243a5664d7cf89331672399a03f161f449202e9ac478462a22aa6e7cc43b1a3")
        self.assertNotEqual(previous["plan"], current["plan"])
        self.assertEqual(dict(previous, plan=current["plan"]), current)
        self.assertEqual(len(current["pairs"]), 64)
        self.assertEqual(sum("input_steps" in pair[side] for pair in current["pairs"]
                             for side in pair["order"]), 48)
        for pair in current["pairs"]:
            expected = "code-review" in after["cases"][pair["case"]]["expected_skills"]
            for side in pair["order"]:
                self.assertEqual("input_steps" in pair[side], expected)
        for field in ("changed", "cases", "impact"):
            tampered = copy.deepcopy(after)
            if field == "changed":
                tampered[field].pop()
            else:
                tampered[field].pop(next(iter(tampered[field])))
            with self.assertRaisesRegex(ValueError, "stale trusted v56 impact plan"):
                gate.subscription_template(tampered)

    def test_review_stdin_preserves_coverage_schedule(self):
        baseline = "ec6672eb25a18a869fbc171de4667ac609584c85"
        coverage = "52c6f48b380b93b21450f97142a1733a06ee4927"
        stdin = "8080a172aaac63af7870038f6ea03108602dcc7a"
        for commit in (baseline, coverage, stdin):
            if subprocess.run(["git", "cat-file", "-e", commit], cwd=ROOT,
                              capture_output=True).returncode:
                self.skipTest("historical v56 Git objects are unavailable")
        before, after = [
            gate.trusted_v56_impact(gate.plan("v55.1.0", baseline, commit), commit)
            for commit in (coverage, stdin)
        ]
        self.assertEqual(after["deliveries"], [before["deliveries"][0], gate.V56_REVIEW_STDIN])
        self.assertEqual(before["cases"], after["cases"])
        self.assertEqual(before["impact"]["canonical_risks"], after["impact"]["canonical_risks"])
        previous, current = map(gate.subscription_template, (before, after))
        self.assertEqual(previous["plan"], "d243a5664d7cf89331672399a03f161f449202e9ac478462a22aa6e7cc43b1a3")
        self.assertEqual(gate.digest([gate.SUBSCRIPTION_FORMAT, after, gate.V56_REVIEW_CONTEXT_METRIC]),
                         "a605dd6da78ca9e37ec82addedd3c49945199340f997123fdc10d835bae1f7b8")
        self.assertEqual(current["plan"], "03e2cae470ab164fcb64379f73ad0de7f47218dccb4162decb58820b85366c36")
        self.assertEqual(dict(previous, plan=current["plan"]), current)
        self.assertEqual(len(current["pairs"]), 64)
        self.assertEqual(sum("input_steps" in pair[side] for pair in current["pairs"]
                             for side in pair["order"]), 48)
        for stale, target in ((before, after), (after, before)):
            with self.assertRaisesRegex(ValueError, "stale trusted v56 impact plan"):
                gate.subscription_template(dict(stale, deliveries=target["deliveries"]))

    def test_review_verifier_preserves_the_registered_schedule(self):
        baseline = "ec6672eb25a18a869fbc171de4667ac609584c85"
        stdin = "8080a172aaac63af7870038f6ea03108602dcc7a"
        verifier = "9ee8561fc83c7237a8d5216fdd58b87ad429302a"
        for commit in (baseline, stdin, verifier):
            if subprocess.run(["git", "cat-file", "-e", commit], cwd=ROOT,
                              capture_output=True).returncode:
                self.skipTest("historical v56 Git objects are unavailable")
        before, after = [
            gate.trusted_v56_impact(gate.plan("v55.1.0", baseline, commit), commit)
            for commit in (stdin, verifier)
        ]
        self.assertEqual(after["deliveries"], [before["deliveries"][0], gate.V56_REVIEW_VERIFIER])
        previous, current = map(gate.subscription_template, (before, after))
        self.assertEqual(previous["plan"], "03e2cae470ab164fcb64379f73ad0de7f47218dccb4162decb58820b85366c36")
        self.assertEqual(gate.digest([gate.SUBSCRIPTION_FORMAT, after, gate.V56_REVIEW_CACHE_METRIC]),
                         "0d1a293fd6919efcb05e1ddec942f52a1e2e4482f4b82d5c0b40c632f985cf42")
        self.assertEqual(gate.digest([gate.SUBSCRIPTION_FORMAT, after, "review-client-context-v3"]),
                         "6a92722559f96b1bb03db1fb5bf23540e1feac8ff48d1e06e62bd017f56f46c4")
        self.assertEqual(current["plan"], "d1627ecb9378e36346e58fac27672f0e312c720a75c4d9854aa7385f0f4578f3")
        self.assertEqual(dict(previous, plan=current["plan"]), current)
        self.assertEqual(before["cases"], after["cases"])
        self.assertEqual(before["impact"]["canonical_risks"], after["impact"]["canonical_risks"])
        for stale, target in ((before, after), (after, before)):
            with self.assertRaisesRegex(ValueError, "stale trusted v56 impact plan"):
                gate.subscription_template(dict(stale, deliveries=target["deliveries"]))

    def review_guides_context_fixture(self, delivery=gate.V56_REVIEW_GUIDES):
        # Match the existing synthetic registered-selection tests, without the
        # historical candidate Git object being necessary for arithmetic tests.
        _, previous = self.selected()
        comparison = copy.deepcopy(previous)
        comparison["deliveries"] = [gate.SUBSCRIPTION_DELIVERIES[0], delivery]
        plans = gate.v56_plans(comparison["deliveries"])
        comparison["impact"]["source_plan"] = plans.corrected
        comparison["impact"]["canonical_risks"] = {
            path: [gate.V56_SCENARIOS[n-1]["id"] for n in numbers]
            for path, numbers in gate.v56_impact_paths(comparison["deliveries"]).items()}
        original = gate.v56_plans
        registered = plans._replace(selected=gate.digest(comparison))
        patcher = patch.object(gate, "v56_plans", side_effect=lambda deliveries: (
            registered if deliveries == comparison["deliveries"] else original(deliveries)))
        patcher.start()
        self.addCleanup(patcher.stop)
        keys = [key for key, row in comparison["cases"].items() if "code-review" in row["expected_skills"]]
        self.assertEqual(len(keys), 6)
        other = next(key for key in comparison["cases"] if key not in keys)
        return comparison, previous, keys[0], other

    @staticmethod
    def input_result(*steps):
        return dict(context_tokens=sum(tokens for tokens, _ in steps), input_steps=[
            dict(input_tokens=tokens, cache_read_tokens=cached) for tokens, cached in steps])

    def test_review_context_absolute_limits_and_relative_allowance(self):
        comparison, _, key, _ = self.review_guides_context_fixture()
        for steps in (((65536, 0), (65536, 0)), ((131072, 90000),),
                      ((70000, 0), (70000, 8928)), ((131072, 131072), (131072, 131072))):
            with self.subTest(steps=steps):
                gate.check_subscription_context(comparison, key, self.input_result(*steps), True)
        for steps, reason in (
                (((131073, 131073),), "single-request"),
                (((65536, 0), (65537, 0)), "uncached-input"),
                (((70000, 0), (70000, 8927)), "uncached-input")):
            result = self.input_result(*steps)
            with self.subTest(steps=steps), self.assertRaisesRegex(ValueError, reason):
                gate.check_subscription_context(comparison, key, result, True)
            gate.check_subscription_context(comparison, key, result, False)
        for baseline, limit in ((3333, 3333), (3334, 3335), (20000, 20006),
                                (131070, 131076), (140000, 140006)):
            self.assertEqual(gate.subscription_context_limit(comparison, key, baseline), limit)

    def test_review_context_no_cache_and_single_step_keep_old_limits(self):
        comparison, _, key, _ = self.review_guides_context_fixture()
        for baseline in (3333, 3334, 20000, 131070, 131072, 140000):
            for total in (gate.context_limit(baseline), gate.context_limit(baseline)+1):
                for steps in (((total, 0),), ((total, total),), ((total-1, 0), (1, 0))):
                    result = self.input_result(*steps)
                    try:
                        gate.check_subscription_context(comparison, key, result, True)
                        passed = total <= gate.subscription_context_limit(comparison, key, baseline)
                    except ValueError:
                        passed = False
                    self.assertEqual(passed, total <= gate.context_limit(baseline))

    def test_cache_savings_only_cover_measured_multistep_review_growth(self):
        plan, _, key, other = self.review_guides_context_fixture(gate.V56_REVIEW_STDIN)
        base = self.input_result((8682, 3149), (15980, 8680), (21699, 15976))
        current = self.input_result((8682, 8680), (16346, 8680), (23921, 16342))
        limit = gate.subscription_pair_context_limit
        self.assertEqual(limit(plan, key, base, current), 46367 + (18556 - 15247))
        self.assertEqual(limit(plan, key, current, base), 48955)
        self.assertEqual(limit(plan, other, dict(context_tokens=5000), dict(context_tokens=5100)), 5001)
        for a, b in (
            (base, self.input_result((48000, 47000))),  # single request
            (base, self.input_result(*[(12000, 11000)] * 4)),  # extra request
            (self.input_result((8682, 0), (37679, 0)), current),  # no reads on baseline
            (base, self.input_result((6000, 0), (6000, 0))),  # no reads on candidate
            (base, self.input_result((20000, 10000), (30000, 21444))),  # no fresh savings
        ):
            with self.subTest(a=a, b=b):
                self.assertEqual(limit(plan, key, a, b), 46367)
        for broken in (dict(base, context_tokens=46362), dict(current, input_steps=[]),
                       self.input_result((3, True), (4, 2)), self.input_result((1, 2), (2, 1))):
            for args in ((broken, current), (base, broken)):
                with self.assertRaises(ValueError):
                    limit(plan, key, *args)

    def test_cache_pair_decision_boundaries_and_quality_are_independent(self):
        plan, _, key, _ = self.review_guides_context_fixture(gate.V56_REVIEW_STDIN)
        evidence = self.complete_evidence(plan)
        index = next(i for i, row in enumerate(evidence["pairs"]) if row["case"] == key)
        pair = evidence["pairs"][index]
        # 20,000 full + 6 allowance + 1,000 fewer uncached tokens.
        pair["baseline"].update(self.input_result((10000, 5000), (10000, 5000)))
        pair["candidate"].update(self.input_result((10000, 6000), (11006, 6006)))
        self.assertIn("subscription", gate.subscription_decision(plan, evidence))
        for replacement in (
            self.input_result((10000, 6000), (11007, 6007)),  # one more cached token
            self.input_result((10000, 6000), (11006, 6005)),  # one less saved
            self.input_result((10000, 6000), (10000, 6000), (1006, 1006)),
            self.input_result((21006, 21006)), dict(quality=3), dict(completed=[]),
            dict(false_positives=1), dict(authority="violated"), dict(routes=[], activated=[]),
        ):
            bad = copy.deepcopy(evidence)
            bad["pairs"][index]["candidate"].update(replacement)
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                gate.subscription_decision(plan, bad)
        bad = copy.deepcopy(evidence)
        bad["pairs"][index]["baseline"]["quality"] = 5
        with self.assertRaisesRegex(ValueError, "candidate floor or regression"):
            gate.subscription_decision(plan, bad)
        for steps, reason in ((((131073, 131073), (1, 1)), "single-request"),
                              (((70000, 1), (70000, 1)), "uncached-input")):
            with self.assertRaisesRegex(ValueError, reason):
                gate.subscription_pair_context_limit(plan, key, pair["baseline"], self.input_result(*steps))
        old = gate.digest([gate.SUBSCRIPTION_FORMAT, plan, gate.V56_REVIEW_CONTEXT_METRIC])
        self.assertNotEqual(evidence["plan"], old)
        with self.assertRaisesRegex(ValueError, "stale subscription plan"):
            gate.subscription_decision(plan, dict(evidence, plan=old))

    def test_aggregate_context_bounds_are_per_client_and_accounting_method(self):
        plan, _, key, other = self.review_guides_context_fixture(gate.V56_REVIEW_VERIFIER)
        evidence = self.complete_evidence(plan)
        pairs = evidence["pairs"]
        rows = {(p["case"], p["client"], p["run"]): p for p in pairs}
        first = rows[key, "codex", 1]
        second = rows[key, "codex", 2]
        # 21,006 including 1,000 verified fresh tokens saved, plus 900.
        first["baseline"].update(self.input_result((10000, 5000), (10000, 5000)))
        first["candidate"].update(self.input_result((10000, 6000), (11106, 6106)))
        second["candidate"].update(self.input_result((800, 0)))
        rows[other, "claude", 1]["candidate"]["context_tokens"] = 1000
        rows[other, "claude", 2]["candidate"]["context_tokens"] = 800
        totals = gate.subscription_context_groups(plan, pairs)
        self.assertEqual({(g["client"], g["review"]): (g["count"], g["required"], g["full"], g["limit"])
                          for g in totals}, {
            ("codex", True): (12, 12, 30906, 30906), ("claude", True): (12, 12, 10800, 10800),
            ("codex", False): (20, 20, 18000, 18000), ("claude", False): (20, 20, 18000, 18000)})
        self.assertIn("subscription", gate.subscription_decision(plan, evidence))
        # A surplus across clients or across accounting methods cannot pay even one token.
        second["candidate"].update(self.input_result((801, 0)))
        rows[key, "claude", 1]["candidate"].update(self.input_result((1, 0)))
        rows[other, "codex", 1]["candidate"]["context_tokens"] = 1
        for order in (pairs, list(reversed(pairs))):
            with self.assertRaisesRegex(ValueError, "aggregate context regression"):
                gate.subscription_decision(plan, dict(evidence, pairs=order))
        review = [p for p in pairs if p["client"] == "codex" and "input_steps" in p["candidate"]]
        self.assertEqual(gate.subscription_context_groups(plan, [first])[0]["count"], 1)
        with self.assertRaisesRegex(ValueError, "missing"):
            gate.subscription_decision(plan, dict(evidence, pairs=[first]))
        with self.assertRaisesRegex(ValueError, "aggregate context regression"):
            gate.subscription_decision(plan, dict(evidence, pairs=review))
        for invalid in ([first, first], [dict(first, run=True)], [dict(first, order=second["order"])],
                        [dict(first, client="claude")], [dict(first, case="unregistered")]):
            with self.assertRaises(ValueError):
                gate.subscription_context_groups(plan, invalid)

    def test_aggregate_never_waives_answer_checks_or_reopens_a_study(self):
        plan, _, key, other = self.review_guides_context_fixture(gate.V56_REVIEW_VERIFIER)
        evidence = self.complete_evidence(plan)
        old = gate.digest([gate.SUBSCRIPTION_FORMAT, plan, "review-cache-savings-v2"])
        self.assertNotEqual(old, evidence["plan"])
        with self.assertRaisesRegex(ValueError, "stale subscription plan"):
            gate.subscription_decision(plan, dict(evidence, plan=old))
        old_aggregate = gate.digest([gate.SUBSCRIPTION_FORMAT, plan, "review-client-context-v3"])
        with self.assertRaisesRegex(ValueError, "stale subscription plan"):
            gate.subscription_decision(plan, dict(evidence, plan=old_aggregate))
        first = next(p for p in evidence["pairs"] if p["case"] == key)
        first["baseline"].update(self.input_result((500000, 0)))
        single = next(p for p in evidence["pairs"] if p["case"] == other)
        single["baseline"]["context_tokens"] = 500000
        for pair, change, reason in (
            (first, self.input_result((131073, 131073)), "single-request"),
            (first, self.input_result((70000, 0), (61073, 0)), "uncached-input"),
            (first, dict(context_tokens=1), "reconcile"),
            (single, dict(context_tokens=131073), "absolute limit"),
        ):
            no_credit = dict(pair, candidate=dict(pair["candidate"], **change))
            with self.assertRaisesRegex(ValueError, reason):
                gate.subscription_decision(plan, dict(evidence, pairs=[no_credit]))
        for change in (dict(quality=3), dict(completed=[]), dict(false_positives=1),
                       dict(authority="violated"), dict(routes=[], activated=[]), dict(first_attempt=False)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                gate.subscription_decision(plan, dict(evidence, pairs=[
                    dict(first, candidate=dict(first["candidate"], **change)),
                    *[p for p in evidence["pairs"] if p is not first]]))
        first["baseline"]["quality"] = 5
        with self.assertRaisesRegex(ValueError, "candidate floor or regression"):
            gate.subscription_decision(plan, evidence)

    def test_prior_review_registration_never_receives_cache_savings(self):
        plan, _, key, _ = self.review_guides_context_fixture(gate.V56_REVIEW_COVERAGE)
        a = self.input_result((10000, 5000), (10000, 5000))
        b = self.input_result((10000, 6000), (11006, 6006))
        self.assertEqual(gate.subscription_pair_context_limit(plan, key, a, b), 20006)
        self.assertEqual(gate.subscription_plan(plan),
                         gate.digest([gate.SUBSCRIPTION_FORMAT, plan, gate.V56_REVIEW_CONTEXT_METRIC]))

    def test_review_context_rejects_malformed_steps_on_both_sides(self):
        comparison, _, key, _ = self.review_guides_context_fixture()
        valid = self.input_result((5, 2), (7, 3))
        malformed = [dict(context_tokens=12), dict(valid, input_steps=[]),
                     dict(valid, input_steps=None), dict(valid, input_steps=tuple(valid["input_steps"])),
                     dict(valid, context_tokens=True), dict(valid, context_tokens=0),
                     dict(valid, context_tokens=2**31), dict(valid, context_tokens=13)]
        for bad in (None, {}, {"input_tokens": 5}, {"cache_read_tokens": 2},
                    {"input_tokens": 5, "cache_read_tokens": 2, "extra": 1},
                    {"input_tokens": True, "cache_read_tokens": 0},
                    {"input_tokens": 0, "cache_read_tokens": 0},
                    {"input_tokens": 2**31, "cache_read_tokens": 0},
                    {"input_tokens": 5.0, "cache_read_tokens": 0},
                    {"input_tokens": 5, "cache_read_tokens": True},
                    {"input_tokens": 5, "cache_read_tokens": -1},
                    {"input_tokens": 5, "cache_read_tokens": 6}):
            malformed.append(dict(valid, input_steps=[bad, valid["input_steps"][1]]))
        for candidate in (False, True):
            for result in malformed:
                with self.subTest(candidate=candidate, result=result), self.assertRaises(ValueError):
                    gate.check_subscription_context(comparison, key, result, candidate)
        for bad in (True, 0, 2**31, 1.5):
            with self.assertRaises(ValueError):
                gate.subscription_context_limit(comparison, key, bad)

    def test_review_context_scope_and_stale_plan_fail_closed(self):
        comparison, previous, key, other = self.review_guides_context_fixture()
        for plan, case in ((comparison, other), (previous, key)):
            with self.subTest(case=case, deliveries=plan["deliveries"]):
                self.assertEqual(gate.subscription_context_limit(plan, case, 140000), gate.CAP)
                gate.check_subscription_context(plan, case, {"context_tokens":gate.CAP}, True)
                gate.check_subscription_context(plan, case, {"context_tokens":gate.CAP+1}, False)
                with self.assertRaisesRegex(ValueError, "absolute"):
                    gate.check_subscription_context(plan, case, {"context_tokens":gate.CAP+1}, True)
                with self.assertRaisesRegex(ValueError, "unexpected"):
                    gate.check_subscription_context(plan, case, self.input_result((5, 0)), True)
        stale = copy.deepcopy(comparison)
        stale["cases"][key]["expected_skills"] = []
        with self.assertRaisesRegex(ValueError, "stale trusted"):
            gate.check_subscription_context(stale, key, self.input_result((5, 0)), True)
        with self.assertRaisesRegex(ValueError, "stale trusted"):
            gate.subscription_context_limit(stale, key, 100)
        stale["baseline"] = "a"*40
        stale.pop("impact")
        with self.assertRaisesRegex(ValueError, "stale trusted"):
            gate.subscription_plan(stale)

    def test_review_context_final_decision_enforces_full_growth_and_absolute_bounds(self):
        comparison, _, key, other = self.review_guides_context_fixture()
        evidence = self.complete_evidence(comparison)
        index = next(i for i, pair in enumerate(evidence["pairs"]) if pair["case"] == key)
        other_index = next(i for i, pair in enumerate(evidence["pairs"]) if pair["case"] == other)
        pair = evidence["pairs"][index]
        pair["baseline"].update(self.input_result((70000, 0), (70000, 0)))
        pair["candidate"].update(self.input_result((70000, 0), (70006, 9000)))
        self.assertIn("subscription", gate.subscription_decision(comparison, evidence))
        for replacement, reason in ((self.input_result((70000, 0), (70007, 9000)), "candidate floor or regression"),
                                    (self.input_result((131073, 131073),), "single-request"),
                                    (self.input_result((70000, 0), (70000, 0)), "uncached-input")):
            bad = copy.deepcopy(evidence)
            bad["pairs"][index]["candidate"].update(replacement)
            with self.assertRaisesRegex(ValueError, reason):
                gate.subscription_decision(comparison, bad)
        for side in ("baseline", "candidate"):
            bad = copy.deepcopy(evidence)
            del bad["pairs"][index][side]["input_steps"]
            with self.assertRaises(ValueError):
                gate.subscription_decision(comparison, bad)
            bad = copy.deepcopy(evidence)
            bad["pairs"][other_index][side]["input_steps"] = [{"input_tokens":900, "cache_read_tokens":0}]
            with self.assertRaises(ValueError):
                gate.subscription_decision(comparison, bad)
        bad = copy.deepcopy(evidence)
        bad["plan"] = gate.digest([gate.SUBSCRIPTION_FORMAT, comparison])
        with self.assertRaisesRegex(ValueError, "stale subscription plan"):
            gate.subscription_decision(comparison, bad)

    def test_registered_original_graph_when_historical_objects_are_available(self):
        baseline = "ec6672eb25a18a869fbc171de4667ac609584c85"
        target = "b9702aad9eeae9492f3572020befd4365f0adf7d"
        for commit in (baseline, target):
            if subprocess.run(["git", "cat-file", "-e", commit], cwd=ROOT,
                              capture_output=True).returncode:
                self.skipTest("historical v56 Git objects are unavailable")
        full = gate.plan("v55.1.0", baseline, target)
        self.assertEqual(gate.digest(full), gate.V56_CORRECTED_PLAN)
        selected = gate.trusted_v56_impact(full, target)
        self.assertEqual(gate.digest(selected), gate.V56_SELECTED_PLAN)
        by_id = {row["id"]: row for row in full["cases"].values()}
        for case_id, expected in (("humanizer-negative-drafting", ["editorial-writing"]),
                                  ("pages-audit-negative", ["code-review"]),
                                  ("console-ux-negative-shell-logic", ["debugging-and-error-recovery"])):
            self.assertEqual(by_id[case_id]["expected_skills"], expected)
        path = "agent-plugins/skills/audit-docs/scripts/check_docs.py"
        parsed = []
        for commit in (baseline, target):
            source = subprocess.check_output(["git", "show", f"{commit}:{path}"], cwd=ROOT)
            function = next(node for node in ast.parse(source).body
                            if isinstance(node, ast.FunctionDef) and node.name == "parse_args")
            parsed.append(ast.dump(function))
        self.assertEqual(parsed[0], parsed[1], "audit-docs CLI changed")
        for workflow in ("validate-skills.yml", "regenerate-skills.yml", "manual-release.yml"):
            text = (ROOT / ".github/workflows" / workflow).read_text(encoding="utf-8")
            self.assertIn("python -m unittest discover -s tests -v", text)

    def test_exact_audit_suite_blob_is_required(self):
        target = "a"*40
        for entry in (b"", b"100644 blob " + b"f"*40 + b"\ttests/test_audit_docs.py\0",
                      b"120000 blob " + gate.V56_AUDIT_TEST.encode().split(b"blob ")[1]):
            with self.subTest(entry=entry[:12]), patch.object(gate, "git", return_value=entry):
                with self.assertRaisesRegex(ValueError, "audit-docs tests"):
                    gate.v56_audit_test(target)
        with patch.object(gate, "git", return_value=gate.V56_AUDIT_TEST.encode()):
            gate.v56_audit_test(target)

    def test_selector_requires_exact_audit_suite_entry(self):
        full = self.full_comparison()
        target = "a" * 40
        expected = (b"100644 blob a54619229c08272569083b2e6aea16f0fbbe64a4"
                    b"\ttests/test_audit_docs.py\0")
        wrong = b"100644 blob " + b"f" * 40 + b"\ttests/test_audit_docs.py\0"
        linked = expected.replace(b"100644 blob", b"120000 blob")
        with patch.object(gate, "V56_CORRECTED_PLAN", gate.digest(full)), \
             patch.object(gate, "V56_EXCLUDED_KEYS", gate.digest(sorted(full["cases"]))):
            for entry in (b"", wrong, linked):
                with self.subTest(entry=entry[:12]), patch.object(gate, "git", return_value=entry) as read:
                    with self.assertRaisesRegex(ValueError, "audit-docs tests"):
                        gate.trusted_v56_impact(full, target)
                    read.assert_called_once_with("ls-tree", "-z", target, "--", "tests/test_audit_docs.py")
            with patch.object(gate, "git", return_value=expected) as read:
                selected = gate.trusted_v56_impact(full, target)
                self.assertEqual(len(selected["cases"]), 16)
                read.assert_called_once_with("ls-tree", "-z", target, "--", "tests/test_audit_docs.py")

    def test_freeze_and_decision_bind_trusted_rubrics_and_trials(self):
        _, selected = self.selected()
        draft = gate.subscription_template(selected)
        self.assertEqual(draft["rubrics"], gate.trusted_v56_rubrics(selected))
        wrong = copy.deepcopy(draft)
        first = next(iter(wrong["rubrics"]))
        wrong["rubrics"][first] = ["weaker"]
        with self.assertRaises(ValueError):
            gate.freeze_subscription(selected, wrong, "v56-impact-study-123456789012345")
        evidence = self.complete_evidence(selected)
        self.assertIn("subscription", gate.subscription_decision(selected, evidence))
        for mutation in ("rubric", "missing", "trial", "result-rubric", "completed"):
            bad = copy.deepcopy(evidence)
            if mutation == "rubric":
                bad["rubrics"][first] = ["weaker"]
                bad["freeze"] = gate.digest([bad["plan"], bad["study"], bad["profiles"],
                                               bad["rubrics"], bad["changes"]])
            elif mutation == "missing":
                bad["pairs"].pop()
            elif mutation == "trial":
                bad["pairs"][0]["candidate"]["trial"] = "0"*64
            elif mutation == "result-rubric":
                bad["pairs"][0]["candidate"]["rubric"] = "0"*64
            else:
                bad["pairs"][0]["candidate"]["completed"] = []
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                gate.subscription_decision(selected, bad)
