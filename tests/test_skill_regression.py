"""Offline comparisons with synthetic measurements and GitHub responses."""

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
