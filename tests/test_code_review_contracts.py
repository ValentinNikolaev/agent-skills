"""Check executable review cases and the report contract, not model recall.

Only repository-owned fixture programs execute. The helper consumes reviewer
assessments; it does not infer findings from Python source or verify quotations.
"""

from copy import deepcopy
import difflib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "agent-plugins/skills/code-review/scripts/prepare_review_report.py"
SPEC = importlib.util.spec_from_file_location("review_report_contract", SCRIPT)
contract = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(contract)
CASES = json.loads((ROOT / "tests/fixtures/code_review_contract_cases.json").read_text(encoding="utf-8"))


def document(*candidates, mode="independent"):
    value = {
        "verification_mode": mode,
        "references_read": ["references/finder-and-verifier.md", "references/deep-review.md"],
        "convention_coverage": [],
        "candidates": list(candidates),
    }
    ids = [c["id"] for c in candidates if c["category"] == "conventions"
           and contract.citation_valid(c.get("rule"), needs_line=False)]
    if ids:
        value["references_read"].append(dict(path="AGENTS.md", source="example", revision="abc", rule_ids=["Absence"]))
        value["convention_coverage"].append(dict(path="AGENTS.md", id="Absence", status="applied (findings)", findings=ids))
    return value


def finding(identity, *, priority="P2", category="correctness", verdict="CONFIRMED"):
    result = deepcopy(CASES[0]["candidate"])
    result.update(id=identity, priority=priority, category=category)
    assessment = result["assessments"][0]
    assessment["verdict"] = verdict
    if verdict == "PLAUSIBLE":
        assessment["confirmation"] = "Exercise the supported empty-store configuration."
    if verdict == "REFUTED":
        assessment.update(
            refutation="guard-in-diff",
            reason="The added None guard returns before the subscript for the proposed input.",
            evidence={"file": "lookup.py", "line": 2, "quote": "    if user is None:"},
        )
    if category == "conventions":
        result["rule"] = {"file": "AGENTS.md", "quote": "Return None for absent users."}
    return result


class ReviewContractTests(unittest.TestCase):
    def small_delta(self, *candidates):
        value = document(*candidates)
        value["references_read"] = [contract.SMALL_DELTA_REFERENCE]
        value["delta"] = {
            "base": "abc1234", "head": "def5678", "logic_lines": 60,
            "closures": "CR-001 fixed: submitting twice now keeps the dialog open.",
            "accessibility": "The dialog returns focus to its trigger on close.",
            "permissions": "This change only moves keyboard focus.",
            "mutants": "Author supplied a total without named mutations: unverified.",
        }
        return value

    def test_delta_small_caps_only_verified_incidental_p3s(self):
        extra = [dict(finding(f"CR-{i:03}", priority="P3"), delta_check="extra") for i in range(10, 15)]
        extra[0]["assessments"] = finding("CR-010", verdict="REFUTED")["assessments"]
        required = [
            dict(finding("CR-001", priority="P1"), delta_check="closure"),
            dict(finding("CR-002", priority="P3"), delta_check="accessibility"),
            dict(finding("CR-003"), delta_check="permissions"),
            dict(finding("CR-004", priority="P3", category="coverage"), delta_check="mutant"),
        ]
        value = self.small_delta(*reversed(extra), *required)
        for cap in (None, 20):
            result = contract.prepare_report(value, depth="delta-small", max_findings=cap)
            self.assertEqual({item["id"] for item in result["findings"]},
                             {c["id"] for c in required + extra[1:4]})
            self.assertEqual(result["omitted_ids"], ["CR-014"])
            self.assertEqual(result["cut_count"], 1)
            self.assertTrue(result["has_blocker"])
        hidden = contract.prepare_report(value, depth="delta-small", max_findings=0)
        self.assertEqual(hidden["findings"], [])
        self.assertEqual(hidden["delta"], value["delta"])
        self.assertTrue(hidden["has_blocker"])

    def test_delta_small_eligibility_and_required_evidence(self):
        value = self.small_delta()
        for lines in (0, 60):
            value["delta"]["logic_lines"] = lines
            result = contract.prepare_report(value, depth="delta-small")
            self.assertEqual(result["findings"], [])
        for lines in (-1, 61, True, None):
            value["delta"]["logic_lines"] = lines
            with self.assertRaisesRegex(contract.ContractError, "0 to 60"):
                contract.prepare_report(value, depth="delta-small")
        for field in self.small_delta()["delta"]:
            incomplete = self.small_delta()
            del incomplete["delta"][field]
            with self.subTest(field=field), self.assertRaises(contract.ContractError):
                contract.prepare_report(incomplete, depth="delta-small")
        value["references_read"] = [contract.FINDER_REFERENCE]
        with self.assertRaisesRegex(contract.ContractError, "INCOMPLETE"):
            contract.prepare_report(value, depth="delta-small")

    def test_delta_small_rejects_unclassified_or_material_incidental_findings(self):
        candidate = finding("CR-002")
        for lane in (None, "extra"):
            with self.subTest(lane=lane), self.assertRaises(contract.ContractError):
                contract.prepare_report(self.small_delta(dict(candidate, delta_check=lane)), depth="delta-small")

    def test_standard_and_deep_require_coordinator_reference_even_without_findings(self):
        for depth in ("standard", "deep"):
            for candidates in ((), (finding("CR-001"),)):
                for ledger in ([], ["references/review-shell.md"]):
                    value = document(*candidates)
                    value["references_read"] = ledger
                    with self.subTest(depth=depth, ledger=ledger, count=len(candidates)):
                        with self.assertRaisesRegex(contract.ContractError, "INCOMPLETE"):
                            contract.prepare_report(value, depth=depth, max_findings=0)
                value.pop("references_read")
                with self.assertRaisesRegex(contract.ContractError, "INCOMPLETE"):
                    contract.prepare_report(value, depth=depth)

    def test_deep_requires_its_vote_and_sweep_reference(self):
        value = document()
        value["references_read"].remove(contract.DEEP_REFERENCE)
        with self.assertRaisesRegex(contract.ContractError, "deep-review.md"):
            contract.prepare_report(value, depth="deep")
        self.assertEqual(contract.prepare_report(value, depth="standard")["findings"], [])

    def test_reference_ledger_is_preserved_and_quick_can_omit_it(self):
        value = document()
        value["references_read"].append("references/review-shell.md")
        for depth in ("standard", "deep", "quick"):
            report = contract.prepare_report(value, depth=depth)
            self.assertEqual(report["references_read"], value["references_read"])
            self.assertIsNot(report["references_read"], value["references_read"])
        del value["references_read"]
        self.assertEqual(contract.prepare_report(value, depth="quick")["references_read"], [])
        for ledger in (None, "references/finder-and-verifier.md", [None], [""]):
            value["references_read"] = ledger
            with self.subTest(ledger=ledger), self.assertRaises(contract.ContractError):
                contract.prepare_report(value, depth="quick")

    def test_cli_missing_mandatory_reference_fails_without_report(self):
        value = document()
        del value["references_read"]
        for depth, status in (("standard", 2), ("deep", 2), ("quick", 0)):
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--input", "-", "--depth", depth],
                input=json.dumps(value), capture_output=True, text=True, timeout=5, check=False,
            )
            self.assertEqual(result.returncode, status, result.stderr)
            if status:
                self.assertEqual(result.stdout, "")
                self.assertIn("INCOMPLETE", result.stderr)
                self.assertIn("references/finder-and-verifier.md", result.stderr)
            else:
                self.assertEqual(json.loads(result.stdout)["references_read"], [])

    def test_removed_guard_case_and_control_exhibit_the_failure(self):
        case = CASES[0]
        diff = list(difflib.unified_diff(case["before"].splitlines(), case["after"].splitlines()))
        self.assertIn("-    if user is None:", diff)
        self.assertFalse(any(line.startswith("+") and "if user is None" in line for line in diff))
        self.assertEqual(case["candidate"]["angle"], "removed-behavior")
        self.assert_runtime_pair(case)
        report = contract.prepare_report(document(case["candidate"]))
        self.assertEqual([(item["id"], item["verdict"]) for item in report["findings"]], [("CR-001", "CONFIRMED")])
        self.assertTrue(report["has_blocker"])

    def assert_runtime_pair(self, case):
        for revision in ("before", "after"):
            result = subprocess.run(
                [sys.executable, "-I", "-c", case[revision] + "\n" + case["probe"]],
                capture_output=True, text=True, timeout=5, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, case[f"{revision}_stdout"])
        evidence = case["candidate"]["assessments"][0]["evidence"]
        self.assertEqual(case["after"].splitlines()[evidence["line"] - 1], evidence["quote"])

    def test_rare_reachable_nil_stays_plausible_not_retracted(self):
        case = CASES[1]
        self.assert_runtime_pair(case)
        report = contract.prepare_report(document(case["candidate"]))
        self.assertEqual(report["findings"][0]["verdict"], "PLAUSIBLE")
        self.assertTrue(report["findings"][0]["confirmation"])
        self.assertEqual(report["refuted"], [])
        self.assertEqual(report["rejected"], [])

    def test_conventions_reject_missing_rule_quote_or_path(self):
        candidate = finding("CR-003", category="conventions")
        valid = contract.prepare_report(document(candidate))
        self.assertEqual(len(valid["findings"]), 1)
        for rule in (None, {}, {"file": "AGENTS.md"}, {"quote": "Return None."}, {"file": "AGENTS.md", "quote": " "}):
            with self.subTest(rule=rule):
                candidate["rule"] = rule
                result = contract.prepare_report(document(candidate), depth="deep")
                self.assertEqual(result["findings"], [])
                self.assertEqual(result["rejected"][0]["id"], "CR-003")
                self.assertEqual(result["refuted"], [])

    def test_max_findings_orders_severity_then_correctness_before_cleanup(self):
        inputs = [
            finding("CR-001", category="cleanup"),
            finding("CR-002", category="conventions"),
            finding("CR-009", category="correctness", verdict="PLAUSIBLE"),
            finding("CR-008", category="security"),
            finding("CR-007", category="coverage"),
            finding("CR-006", priority="P1", category="conventions"),
            finding("CR-010", priority="P0"),
            finding("CR-003", priority="P3"),
        ]
        original = deepcopy(inputs)
        result = contract.prepare_report(document(*inputs), max_findings=4)
        self.assertEqual([item["id"] for item in result["findings"]], ["CR-010", "CR-006", "CR-008", "CR-007"])
        self.assertEqual(result["omitted_ids"], ["CR-009", "CR-001", "CR-002", "CR-003"])
        self.assertEqual(result["cut_count"], 4)
        self.assertEqual(result["retained_count"], 8)
        self.assertEqual(inputs, original)

    def test_zero_cap_does_not_clear_an_omitted_blocker(self):
        result = contract.prepare_report(document(finding("CR-001", priority="P1")), max_findings=0)
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["cut_count"], 1)
        self.assertTrue(result["has_blocker"])

    def test_cap_preserves_categories_and_counts_every_overflow(self):
        items = [finding("CR-001", priority="P1"), finding("CR-002", priority="P1"),
                 finding("CR-003", category="conventions", priority="P3")]
        value = document(*items)
        result = contract.prepare_report(value, max_findings=2)
        self.assertEqual([r["id"] for r in result["findings"]], ["CR-001", "CR-003"])
        self.assertEqual(result["further_findings_by_category"], {"correctness": 1})
        zero = contract.prepare_report(value, max_findings=0)
        self.assertEqual(zero["further_findings_by_category"], {"correctness": 2, "conventions": 1})

    def test_missing_rule_fails_even_if_all_findings_are_cut(self):
        value = document(finding("CR-003", category="conventions"))
        source = {"path": "rules/service.md", "source": "handbook", "revision": "abc",
                  "rule_ids": ["TEST-2", "Handle unknown sizes"]}
        value["references_read"].append(source)
        value["convention_coverage"].append(dict(path=source["path"], id="TEST-2",
                                                  status="applied (findings)", findings=["CR-003"]))
        with self.assertRaisesRegex(contract.ContractError, "missing coverage"):
            contract.prepare_report(value, max_findings=0)
        value["convention_coverage"].append(dict(path=source["path"], id="Handle unknown sizes",
                                                  status="not checked", reason="No capture available"))
        result = contract.prepare_report(value, max_findings=0)
        self.assertEqual(result["convention_coverage"], value["convention_coverage"])
        value["convention_coverage"][0]["findings"] = ["CR-027"]
        with self.assertRaisesRegex(contract.ContractError, "retained findings"):
            contract.prepare_report(value)

    def test_unresolved_project_rules_stop_the_round_without_a_caller_waiver(self):
        value = document()
        source = {"path": "rules/server.md", "unresolved": "gitlink object unavailable locally"}
        value["references_read"].append(source)
        for depth in ("quick", "standard", "deep"):
            with self.subTest(depth=depth), self.assertRaisesRegex(
                    contract.ContractError, "INCOMPLETE: project rules unresolved at rules/server.md"):
                contract.prepare_report(value, depth=depth, max_findings=0)
        for waiver in ("", " ", None, True):
            value["rules_waiver"] = waiver
            with self.subTest(waiver=waiver), self.assertRaisesRegex(contract.ContractError, "INCOMPLETE"):
                contract.prepare_report(value)
        value["rules_waiver"] = "Caller: review this round without the shared rules."
        result = contract.prepare_report(value)
        self.assertEqual(result["rule_source_limits"], [source])
        self.assertEqual(result["rules_waiver"], value["rules_waiver"])
        self.assertNotIn("rules_waiver", contract.prepare_report(document()))

    def test_rule_rows_spanning_file_types_list_the_checked_extensions(self):
        value = document()
        value["references_read"].append(dict(path="rules/conventions.md", source="handbook",
                                             revision="abc", rule_ids=["Comment budget"]))
        row = dict(path="rules/conventions.md", id="Comment budget", status="applied (none)",
                   extensions=[".go", ".proto"])
        value["convention_coverage"].append(row)
        self.assertEqual(contract.prepare_report(value)["convention_coverage"][0]["extensions"], [".go", ".proto"])
        for extensions in ([], [""], ".go", [".go", None]):
            row["extensions"] = extensions
            with self.subTest(extensions=extensions), self.assertRaisesRegex(contract.ContractError, "extensions"):
                contract.prepare_report(value)

    def test_wire_fields_keep_unconfirmed_premises_as_author_questions(self):
        field = {"field": "quota_origin", "consumer": "unused",
                 "consumer_evidence": "Reader returns only reply.size at client.py:21",
                 "external_fact": "assumed"}
        value = document()
        value["contract_fields"] = [field]
        with self.assertRaisesRegex(contract.ContractError, "question"):
            contract.prepare_report(value)
        field["question"] = "Which reader needs quota_origin, and which capture establishes its unit?"
        self.assertEqual(contract.prepare_report(value, max_findings=0)["questions"][0]["question"], field["question"])
        field.update(consumer="used", consumer_evidence="client.py:21 reads reply.quota_origin",
                     external_fact="confirmed", fact_evidence="Captured provider response, quota_origin = west")
        self.assertFalse(contract.prepare_report(value)["questions"])

    def test_unicode_rule_quotes_survive_legacy_pipe_encodings(self):
        candidate = finding("CR-001", category="conventions")
        candidate["rule"]["quote"] = "Absent user → return None"
        result = subprocess.run([sys.executable, str(SCRIPT), "--input", "-"],
                                input=json.dumps(document(candidate)), env=dict(os.environ, PYTHONIOENCODING="ascii"),
                                capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)["findings"][0]["rule"], candidate["rule"])

    def test_nonblocking_ui_categories_survive_uncapped_file_preparation(self):
        candidates = [
            finding("CR-001", priority="P2", category="ux"),
            finding("CR-002", priority="P2", category="accessibility", verdict="PLAUSIBLE"),
            finding("CR-003", priority="P3", category="ui"),
        ]
        capped = contract.prepare_report(document(*candidates), max_findings=0)
        self.assertEqual(capped["retained_count"], 3)
        self.assertEqual(capped["omitted_ids"], ["CR-001", "CR-002", "CR-003"])
        self.assertFalse(capped["has_blocker"])
        for depth in ("quick", "standard", "deep"):
            with self.subTest(depth=depth):
                artifact = contract.prepare_report(document(*candidates), depth=depth)
                self.assertEqual(
                    [(item["id"], item["priority"], item["category"], item["verdict"])
                     for item in artifact["findings"]],
                    [("CR-001", "P2", "ux", "CONFIRMED"),
                     ("CR-002", "P2", "accessibility", "PLAUSIBLE"),
                     ("CR-003", "P3", "ui", "CONFIRMED")],
                )
                self.assertEqual(artifact["cut_count"], 0)
                self.assertFalse(artifact["has_blocker"])

    def test_deep_keeps_one_non_refuted_vote_and_its_evidence(self):
        candidate = finding("CR-001", verdict="REFUTED")
        vote = finding("CR-001", verdict="PLAUSIBLE")["assessments"][0]
        vote["reviewer"] = "verifier-2"
        candidate["assessments"].append(vote)
        result = contract.prepare_report(document(candidate), depth="deep")
        self.assertEqual(result["findings"][0]["verdict"], "PLAUSIBLE")
        self.assertEqual(len(result["findings"][0]["assessments"]), 2)
        self.assertTrue(result["findings"][0]["confirmation"])
        self.assertEqual(result["refuted"], [])
        with self.assertRaises(contract.ContractError):
            contract.prepare_report(document(candidate), depth="standard")

    def test_refutation_requires_evidence_and_does_not_consume_cap(self):
        candidate = finding("CR-001", verdict="REFUTED")
        result = contract.prepare_report(document(candidate, finding("CR-002")), max_findings=1)
        self.assertEqual([item["id"] for item in result["findings"]], ["CR-002"])
        self.assertEqual(result["refuted"][0]["id"], "CR-001")
        self.assertEqual(result["cut_count"], 0)
        for field in ("evidence", "refutation", "reason"):
            broken = deepcopy(candidate)
            del broken["assessments"][0][field]
            with self.subTest(field=field), self.assertRaises(contract.ContractError):
                contract.prepare_report(document(broken))
        candidate["assessments"][0]["refutation"] = "unlikely-in-production"
        with self.assertRaises(contract.ContractError):
            contract.prepare_report(document(candidate))

    def test_independent_verification_requires_a_different_person(self):
        candidate = finding("CR-001")
        candidate["assessments"][0]["reviewer"] = candidate["finder"]
        with self.assertRaises(contract.ContractError):
            contract.prepare_report(document(candidate))
        self.assertEqual(contract.prepare_report(document(candidate, mode="inline"))["verification_mode"], "inline")

    def test_invalid_limits_duplicate_ids_and_missing_scenarios_fail(self):
        for limit in (-1, 1.5, True):
            with self.subTest(limit=limit), self.assertRaises(contract.ContractError):
                contract.prepare_report(document(finding("CR-001")), max_findings=limit)
        with self.assertRaises(contract.ContractError):
            contract.prepare_report(document(finding("CR-001"), finding("CR-001")))
        candidate = finding("CR-001")
        candidate["failure_scenario"] = ""
        with self.assertRaises(contract.ContractError):
            contract.prepare_report(document(candidate))

    def test_skill_report_command_reads_stdin_at_selected_depth(self):
        skill = (SCRIPT.parents[1] / "SKILL.md").read_text(encoding="utf-8")
        prefix = 'python -I "<skill-dir>/scripts/prepare_review_report.py" '
        commands = [part for part in skill.split("`") if part.startswith(prefix)]
        self.assertEqual(len(commands), 1)
        self.assertIn("--depth <depth>", commands[0])
        options = commands[0].removeprefix(prefix).replace("<depth>", "quick").split()
        result = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), *options],
            input=json.dumps(document(finding("CR-001"))), capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["depth"], "quick")
        self.assertEqual([item["id"] for item in report["findings"]], ["CR-001"])

    def test_cli_stdin_and_invalid_contract_exit_status(self):
        for limit, expected_status in (("1", 0), ("-1", 2)):
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "--input", "-", "--max-findings", limit],
                input=json.dumps(document(CASES[1]["candidate"])),
                capture_output=True, text=True, timeout=5, check=False,
            )
            self.assertEqual(result.returncode, expected_status, result.stderr)
            if expected_status == 0:
                self.assertEqual(json.loads(result.stdout)["findings"][0]["verdict"], "PLAUSIBLE")
            else:
                self.assertEqual(result.stdout, "")

    def test_compact_cli_preserves_hidden_blocker_deep_votes_and_errors(self):
        candidate = finding("CR-004", priority="P1", verdict="REFUTED")
        vote = finding("CR-004", verdict="PLAUSIBLE")["assessments"][0]
        vote.update(reviewer="other", confirmation="Vérifier le résultat vide.")
        candidate["assessments"].append(vote)
        for depth in ("deep", "standard"):
            cmd = [sys.executable, str(SCRIPT), "--input", "-", "--depth", depth, "--max-findings", "0"]
            def invoke(options):
                return subprocess.run(cmd + options, input=json.dumps(document(candidate)), capture_output=True, text=True)
            plain, compact = invoke([]), invoke(["--compact"])
            self.assertEqual((plain.returncode, plain.stderr), (compact.returncode, compact.stderr))
            if depth == "deep":
                self.assertEqual(plain.returncode, 0, plain.stderr)
                expanded = json.loads(compact.stdout)
                self.assertEqual(expanded, json.loads(plain.stdout))
                self.assertTrue(expanded["has_blocker"])
                self.assertEqual(expanded["omitted_ids"], ["CR-004"])
            else:
                self.assertEqual(compact.returncode, 2)
                self.assertEqual(plain.stdout, compact.stdout)


if __name__ == "__main__":
    unittest.main()
