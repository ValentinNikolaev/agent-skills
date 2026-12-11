"""Exercise the portable cross-repository decisions without invoking an ADE."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "agent-plugins" / "skills" / "cross-repo-development" / "scripts" / "check_task.py"
)
spec = importlib.util.spec_from_file_location("cross_repo_check_task", SCRIPT)
check_task = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_task)


class RecoveryTests(unittest.TestCase):
    def test_interrupted_launch_reuses_worktree_after_confirming_no_session(self):
        state = dict(worktree="matching", session="unknown", operation="unknown")
        self.assertEqual(check_task.recovery_action(state), "inspect")
        self.assertEqual(check_task.recovery_action(dict(state, operation="pending")), "wait")
        state.update(session="absent", operation="settled")
        self.assertEqual(check_task.recovery_action(state), "launch")
        self.assertEqual(check_task.recovery_action(dict(state, session="active")), "reuse")

    def test_active_session_with_lost_receipt_is_reused_and_inactive_can_resume(self):
        state = dict(worktree="matching", session="active", operation="unknown")
        self.assertEqual(check_task.recovery_action(state), "reuse")
        self.assertEqual(
            check_task.recovery_action(dict(state, session="resumable", operation="settled")),
            "resume",
        )

    def test_creation_requires_absence_of_checkout_session_and_prior_operation(self):
        state = dict(worktree="absent", session="absent", operation="settled")
        self.assertEqual(check_task.recovery_action(state), "create")
        self.assertEqual(check_task.recovery_action(dict(state, operation="pending")), "wait")
        self.assertEqual(check_task.recovery_action(dict(state, worktree="unknown")), "inspect")
        self.assertEqual(check_task.recovery_action(dict(state, session="active")), "blocked")
        self.assertEqual(check_task.recovery_action(dict(state, worktree="conflict")), "blocked")

    def test_incomplete_observation_cannot_authorize_creation(self):
        with self.assertRaises(ValueError):
            check_task.recovery_action(dict(worktree="absent", session="absent"))

    def test_recovery_cli_uses_only_the_supplied_observation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "observation.json"
            original = json.dumps(dict(worktree="matching", session="absent", operation="settled"))
            path.write_text(original, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-I", str(SCRIPT), "recovery", str(path)],
                capture_output=True, text=True, timeout=15, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "launch")
            self.assertEqual(path.read_text(encoding="utf-8"), original)


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.current = {
            "revisions": {"frontend": "a" * 40, "backend": "b" * 40},
            "contract": "admin-filter@2",
            "environment": "integration-compose@4",
            "check": "admin filter through real API",
        }
        self.evidence = dict(self.current, outcome="pass", proof="logs/filter-contract.txt")

    def status(self, current=None, evidence=None):
        return check_task.integration_status({
            "current": self.current if current is None else current,
            "evidence": self.evidence if evidence is None else evidence,
        })

    def test_exact_inputs_accept_pass_and_preserve_failure(self):
        self.assertEqual(self.status(), "pass")
        self.assertEqual(self.status(evidence=dict(self.evidence, outcome="fail")), "fail")

    def test_only_backend_sha_changes_then_integration_is_stale(self):
        candidate = dict(self.current, revisions={"frontend": "a" * 40, "backend": "c" * 40})
        self.assertEqual(self.status(candidate), "stale")
        self.assertEqual(self.status(candidate, dict(candidate, outcome="pass", proof="retest")), "pass")

    def test_contract_environment_check_or_repo_set_change_invalidates_evidence(self):
        for field, value in (
            ("contract", "admin-filter@3"),
            ("environment", "production-like@1"),
            ("check", "health endpoint only"),
            ("revisions", {**self.current["revisions"], "sdk": "d" * 40}),
        ):
            with self.subTest(field=field):
                self.assertEqual(self.status(dict(self.current, **{field: value})), "stale")

    def test_dirty_input_or_missing_integration_run_is_unverified(self):
        candidate = dict(self.current, revisions={"frontend": "a" * 40, "backend": None})
        self.assertEqual(self.status(candidate), "unverified")
        self.assertEqual(check_task.integration_status({
            "current": self.current, "component_ci": {"frontend": "pass", "backend": "pass"},
        }), "unverified")

    def test_branch_or_missing_proof_cannot_establish_a_pass(self):
        with self.assertRaises(ValueError):
            self.status(dict(self.current, revisions={"frontend": "feature", "backend": "b" * 40}))
        with self.assertRaises(ValueError):
            self.status(evidence=dict(self.evidence, proof=""))


class DeliveryTests(unittest.TestCase):
    def test_contract_completion_allows_parallel_implementation(self):
        work = {
            "phase": "implementation",
            "prerequisites": {"API contract accepted": "pending"},
            "requires_integration": False,
        }
        self.assertEqual(check_task.delivery_readiness(work), "wait")
        work["prerequisites"]["API contract accepted"] = "passed"
        for repository in ("frontend", "backend"):
            with self.subTest(repository=repository):
                self.assertEqual(check_task.delivery_readiness(work), "ready")

    def test_merge_readiness_does_not_establish_rollout_readiness(self):
        merge = {
            "phase": "merge",
            "prerequisites": {"candidate CI": "passed", "candidate review": "passed"},
            "requires_integration": False,
        }
        self.assertEqual(check_task.delivery_readiness(merge), "ready")
        deployment = "staging backend serves candidate-b"
        rollout = dict(merge, phase="rollout", prerequisites={deployment: None})
        self.assertEqual(check_task.delivery_readiness(rollout), "wait")
        rollout["prerequisites"][deployment] = "pending"  # Staging still serves candidate-a.
        self.assertEqual(check_task.delivery_readiness(rollout), "wait")
        rollout["prerequisites"][deployment] = "blocked"
        self.assertEqual(check_task.delivery_readiness(rollout), "blocked")

    def test_release_waits_on_missing_or_stale_integration_and_blocks_confirmed_failure(self):
        rollout = {
            "phase": "rollout",
            "prerequisites": {"backend deployed": "passed", "frontend deployed": "passed"},
            "requires_integration": True,
        }
        self.assertEqual(check_task.delivery_readiness(rollout), "wait")
        current = {
            "revisions": {"frontend": "a" * 40, "backend": "b" * 40},
            "contract": "admin-filter@2", "environment": "staging@4", "check": "filter endpoint",
        }
        old = dict(current, revisions={"frontend": "a" * 40, "backend": "c" * 40})
        rollout["integration"] = {
            "current": current,
            "evidence": dict(old, outcome="pass", proof="previous staging run"),
        }
        self.assertEqual(check_task.delivery_readiness(rollout), "wait")
        rollout["integration"]["evidence"] = dict(current, outcome="fail", proof="staging run")
        self.assertEqual(check_task.delivery_readiness(rollout), "blocked")
        rollout["integration"]["evidence"]["outcome"] = "pass"
        self.assertEqual(check_task.delivery_readiness(rollout), "ready")

    def test_integration_requirement_must_be_explicit(self):
        with self.assertRaises(ValueError):
            check_task.delivery_readiness({"phase": "merge", "prerequisites": {}})


class ExecutionTests(unittest.TestCase):
    def test_read_only_research_provisions_nothing_even_when_host_can_launch(self):
        self.assertEqual(
            check_task.execution_route({"action": "research", "capability": "available"}),
            "read-only",
        )

    def test_can_inspect_target_when_session_launch_is_manual_or_unavailable(self):
        self.assertEqual(
            check_task.execution_route({"action": "inspect", "capability": "available"}),
            "available",
        )
        for capability, expected in (
            ("manual", "manual"), ("unavailable", "blocked"), ("unknown", "inspect"),
        ):
            with self.subTest(capability=capability):
                self.assertEqual(
                    check_task.execution_route({"action": "launch", "capability": capability}),
                    expected,
                )

    def test_compose_policy_blocks_fallback_and_accepts_confirmed_compose(self):
        state = {
            "action": "verify", "capability": "available", "required_runtime": "docker-compose",
        }
        for runtime, expected in (
            (None, "inspect"), ("host", "blocked"), ("docker-compose", "available"),
        ):
            with self.subTest(runtime=runtime):
                self.assertEqual(
                    check_task.execution_route(dict(state, observed_runtime=runtime)), expected,
                )
        self.assertEqual(
            check_task.execution_route(dict(state, capability="unavailable")), "blocked",
        )

    def test_capability_is_specific_to_the_requested_operation(self):
        self.assertEqual(
            check_task.execution_route({"action": "create", "capability": "available"}),
            "available",
        )
        self.assertEqual(
            check_task.execution_route({"action": "resume", "capability": "unknown"}),
            "inspect",
        )


if __name__ == "__main__":
    unittest.main()
