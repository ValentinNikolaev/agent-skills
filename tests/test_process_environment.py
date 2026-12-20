"""Environment fixtures must preserve the native child process environment."""

import os
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
EMPTY_KEY = "LLM_SKILLS_TEST_EMPTY_VALUE"


def _check_fixtures():
    sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
    names = [
        "test_paired.Paired.test_preflight_rejects_api_login",
        "test_release_notice.ReleaseNoticeTests.test_generated_owners_resolve_the_installed_version_and_deliver_to_each_client",
        "test_release_notice.ReleaseNoticeTests.test_opt_out_does_not_open_network_or_profile",
        "test_release_notice.ReleaseNoticeTests.test_orca_headless_fallback_and_linux_desktop_delivery",
        "test_skill_discovery_evaluation.DiscoveryEvaluationTests.test_isolated_entry_point_passes_only_host_key",
    ]
    probe = [sys.executable, "-I", "-c", "import os, sys; print(repr(os.environ.get(sys.argv[1])))", EMPTY_KEY]
    if subprocess.check_output(probe, text=True).strip() != "''":
        raise SystemExit("Empty environment value missing before running fixtures")

    # POSIX can restore an empty value after deleting it. Observe removal as
    # well as the final inherited value so this regression is detectable there.
    removed = False

    def record_unset(event, args):
        nonlocal removed
        if event == "os.unsetenv" and os.fsdecode(args[0]) == EMPTY_KEY:
            removed = True

    sys.addaudithook(record_unset)
    for name in names:
        suite = unittest.defaultTestLoader.loadTestsFromName(name)
        result = unittest.TextTestRunner().run(suite)
        if not result.wasSuccessful() or result.testsRun != 1 or result.skipped:
            raise SystemExit("Fixture did not run successfully: " + name)
        if removed:
            raise SystemExit("Empty environment value removed during " + name)
        if subprocess.check_output(probe, text=True).strip() != "''":
            raise SystemExit("Empty environment value lost after " + name)


class ProcessEnvironmentTests(unittest.TestCase):
    def test_environment_fixtures_preserve_inherited_empty_values(self):
        # Seed the empty value at process creation, since assigning an empty
        # string through os.environ on Windows removes it from the native environment.
        result = subprocess.run([sys.executable, "-I", "-B", str(Path(__file__).resolve())], cwd=ROOT,
                                env={**os.environ, EMPTY_KEY: ""}, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    _check_fixtures()
