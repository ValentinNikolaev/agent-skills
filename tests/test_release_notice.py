import contextlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent-plugins/hooks"))
import release_notice as notice


class ReleaseNoticeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.profile = Path(temp.name)

    def test_all_owners_and_parallel_sessions_share_one_request_and_notice(self):
        def delayed():
            time.sleep(.05)
            return "42.10.0"

        fetch = Mock(side_effect=delayed)
        versions = ["42.10.0", "43.0.0"] + ["42.9.9"] * 7
        with ThreadPoolExecutor(max_workers=len(versions)) as pool:
            results = list(pool.map(lambda version: notice.check(self.profile, version, fetch), versions))
        self.assertEqual(results[:2], [None, None])
        self.assertEqual(results.count("42.10.0"), 1)
        fetch.assert_called_once_with()
        self.assertIsNone(notice.check(self.profile, "40.0.0", fetch))

    def test_retry_after_failure_then_a_second_release(self):
        fetch = Mock(side_effect=[None, "42.0.0", "42.1.0"])
        for now, expected in [(100, None), (999, None), (1000, "42.0.0"),
                              (22599, None), (22600, "42.1.0")]:
            with patch.object(time, "time", return_value=now):
                self.assertEqual(notice.check(self.profile, "41.0.0", fetch), expected)
        self.assertEqual(fetch.call_count, 3)

    def test_fresh_cache_is_readable_while_another_process_holds_the_write_lock(self):
        fetch = Mock(return_value="42.10.0")
        self.assertIsNone(notice.check(self.profile, "42.10.0", fetch))
        database = self.profile / "cache/valentin-agent-plugins/release-notice.sqlite3"
        with contextlib.closing(sqlite3.connect(database)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            for installed in ("42.10.0", "43.0.0"):
                self.assertIsNone(notice.check(self.profile, installed, fetch))
        self.assertEqual(notice.check(self.profile, "41.0.0", fetch), "42.10.0")
        with contextlib.closing(sqlite3.connect(database)) as writer:
            writer.execute("BEGIN IMMEDIATE")
            self.assertIsNone(notice.check(self.profile, "41.0.0", fetch))
        fetch.assert_called_once_with()

    def test_github_response_must_be_a_stable_tag(self):
        base = dict(tag_name="v42.0.0", draft=False, prerelease=False)
        for change, expected in [({}, "42.0.0"), ({"draft": True}, None), ({"prerelease": True}, None),
                                 ({"tag_name": "v42.0.0-rc.1"}, None), ({"tag_name": "v42.0.0\ntext"}, None)]:
            response = io.BytesIO(json.dumps({**base, **change}).encode())
            with patch.object(urllib.request, "urlopen", return_value=response):
                self.assertEqual(notice.fetch_release(), expected)
        with patch.object(urllib.request, "urlopen", side_effect=TimeoutError):
            self.assertIsNone(notice.fetch_release())

    def test_generated_owners_resolve_the_installed_version_and_deliver_to_each_client(self):
        layout = json.loads((ROOT / "agent-plugins/marketplace-layout.json").read_text())
        for owner in layout:
            root = ROOT / "plugins" / owner
            for client in ("codex", "claude"):
                manifest = json.loads((root / f".{client}-plugin/plugin.json").read_text())
                hook_file = root / manifest.get("hooks", "./hooks/hooks.json")
                group, = [entry for entry in json.loads(hook_file.read_text())["hooks"]["SessionStart"]
                          if "release_notice.py" in str(entry["hooks"])]
                self.assertEqual(group["matcher"], "^startup$")
                self.assertIn("release_notice.py", str(group["hooks"]))
                if client == "codex":
                    handler, = group["hooks"]
                    self.assertIs(handler.get("async"), True, "Release checks must not block the first turn")
                    self.assertGreaterEqual(handler["timeout"], 60, "Allow for concurrent plugin verification and startup")
                script = root / "hooks/release_notice.py"
                self.assertEqual(script.read_text(), (ROOT / "agent-plugins/hooks/release_notice.py").read_text())
                output = io.StringIO()
                env = {"CODEX_HOME": str(self.profile), "CLAUDE_CONFIG_DIR": str(self.profile),
                       "ORCA_STRUCTURED_SESSION": "1"}
                with patch.dict(os.environ, env, clear=True), patch.object(notice, "__file__", str(script)), \
                        patch.object(notice, "check", return_value="99.0.0") as check, \
                        patch.object(notice, "desktop_notice", return_value=False), contextlib.redirect_stdout(output):
                    notice.main(client)
                version = manifest["version"].split("+")[0]
                check.assert_called_once_with(self.profile, version)
                result = json.loads(output.getvalue())
                self.assertIn(f"{owner} is on v{version}", result["systemMessage"])
                self.assertIn(result["systemMessage"], result["hookSpecificOutput"]["additionalContext"])

    def test_opt_out_does_not_open_network_or_profile(self):
        with patch.dict(os.environ, {"VALENTIN_SKILLS_UPDATE_CHECK": "0"}), \
                patch.object(sqlite3, "connect") as database, patch.object(urllib.request, "urlopen") as network:
            notice.main("codex")
        database.assert_not_called()
        network.assert_not_called()

    def test_orca_headless_fallback_and_linux_desktop_delivery(self):
        with patch.dict(os.environ, {"SSH_CONNECTION": "remote"}, clear=True):
            self.assertFalse(notice.desktop_notice("message"))
        with patch.object(sys, "platform", "linux"), patch.dict(os.environ, {"DISPLAY": ":1"}, clear=True), \
                patch.object(subprocess, "run") as run:
            run.return_value.returncode = 0
            self.assertTrue(notice.desktop_notice("message"))
            self.assertEqual(run.call_args.args[0], ["notify-send", "--app-name=Orca", "Valentin Agent Plugins", "message"])
            run.side_effect = FileNotFoundError
            self.assertFalse(notice.desktop_notice("message"))
