"""SessionStart hook for the Valentin Agent Plugins marketplace (stdlib only)."""

import json
import os
import re
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path


REPOSITORY = "ValentinNikolaev/agent-skills"
RELEASES = f"https://github.com/{REPOSITORY}/releases"
CORE = r"(?:0|[1-9][0-9]{0,8})"
VERSION = rf"{CORE}\.{CORE}\.{CORE}"


def fetch_release():
    import threading
    import urllib.request
    from http.client import HTTPException

    # DNS resolution can outlast a socket timeout. Bound the entire request.
    result = []

    def request():
        try:
            req = urllib.request.Request(
                f"https://api.github.com/repos/{REPOSITORY}/releases/latest",
                headers={"User-Agent": "valentin-agent-plugins-release-notice"},
            )
            with urllib.request.urlopen(req, timeout=1.5) as response:
                release = json.loads(response.read(256 * 1024))
            if release["draft"] is False and release["prerelease"] is False:
                tag = re.fullmatch(f"v({VERSION})", release["tag_name"])
                if tag:
                    result.append(tag[1])
        except (OSError, HTTPException, ValueError, KeyError, TypeError, RecursionError):
            pass

    worker = threading.Thread(target=request, daemon=True)
    worker.start()
    worker.join(1.5)
    return result[0] if result else None


def needs_notice(installed, latest, shown):
    if not latest or latest == shown or not re.fullmatch(VERSION, latest):
        return False
    return tuple(map(int, latest.split("."))) > tuple(map(int, installed.split(".")))


def check(profile, installed, fetch=fetch_release):
    cache = profile / "cache" / "valentin-agent-plugins"
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(cache / "release-notice.sqlite3", timeout=2.5)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS release_state "
                   "(id INTEGER PRIMARY KEY, next_check INTEGER, latest TEXT, shown TEXT)")
        select_state = "SELECT next_check, latest, shown FROM release_state WHERE id = 1"
        state = db.execute(select_state).fetchone()
        if state and time.time() < state[0] and not needs_notice(installed, state[1], state[2]):
            return None

        # Re-read under the write lock: another owner may have fetched or notified.
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT OR IGNORE INTO release_state VALUES (1, 0, NULL, NULL)")
        next_check, latest, shown = db.execute(select_state).fetchone()
        now = int(time.time())
        if now >= next_check:
            latest = fetch()
            interval = 6 * 3600 if latest else 15 * 60
            db.execute("UPDATE release_state SET next_check = ?, latest = ? WHERE id = 1",
                       (now + interval, latest))
        if not needs_notice(installed, latest, shown):
            return None
        db.execute("UPDATE release_state SET shown = ? WHERE id = 1", (latest,))
        return latest


def desktop_notice(message):
    """Orca's native chat can hide successful hook output. Use the local desktop."""
    import subprocess

    if os.environ.get("SSH_CONNECTION") or os.environ.get("WSL_DISTRO_NAME"):
        return False
    title = "Valentin Agent Plugins"
    script = None
    env = None
    if sys.platform == "win32":
        powershell = """
$ErrorActionPreference = 'Stop'
$manager = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime]
$toast = [Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, ContentType=WindowsRuntime]
$xml = $manager::GetTemplateContent('ToastText02')
$text = $xml.GetElementsByTagName('text')
[void]$text.Item(0).AppendChild($xml.CreateTextNode('Valentin Agent Plugins'))
[void]$text.Item(1).AppendChild($xml.CreateTextNode($env:VALENTIN_RELEASE_MESSAGE))
$notifier = $manager::CreateToastNotifier('com.stablyai.orca')
if ($notifier.Setting -ne 'Enabled') { exit 1 }
$notifier.Show($toast::new($xml))
"""
        # Windows PowerShell 5.1 provides the WinRT types; pwsh need not be installed.
        shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        command = [str(shell), "-NoProfile", "-NonInteractive", "-Command", powershell]
        env = {**os.environ, "VALENTIN_RELEASE_MESSAGE": message}
    elif sys.platform == "darwin":
        command = ["/usr/bin/osascript", "-", message]
        script = 'on run argv\n display notification (item 1 of argv) with title "Valentin Agent Plugins"\nend run'
    elif sys.platform.startswith("linux") and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        command = ["notify-send", "--app-name=Orca", title, message]
    else:
        return False
    try:
        result = subprocess.run(command, input=script, text=True, env=env, timeout=1.5,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def main(client):
    if os.environ.get("VALENTIN_SKILLS_UPDATE_CHECK") == "0":
        return
    config = {"codex": "CODEX_HOME", "claude": "CLAUDE_CONFIG_DIR"}[client]
    profile = Path(os.environ.get(config) or Path.home() / f".{client}")
    if not profile.is_absolute():
        return
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / f".{client}-plugin/plugin.json").read_text(encoding="utf-8"))
    installed = manifest["version"].split("+", 1)[0]
    if re.fullmatch(VERSION, installed) and re.fullmatch(r"[a-z0-9-]+", manifest["name"]):
        latest = check(profile, installed)
        if latest:
            message = (f"Valentin Agent Plugins v{latest} is available "
                       f"({manifest['name']} is on v{installed}). "
                       f"Release notes and downloads: {RELEASES}/tag/v{latest}")
            output = {"systemMessage": message}
            if os.environ.get("ORCA_STRUCTURED_SESSION") == "1" and not desktop_notice(message):
                output["hookSpecificOutput"] = {
                    "hookEventName": "SessionStart",
                    "additionalContext": "Include this package update notice once in your next reply: " + message,
                }
            print(json.dumps(output))


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
        # A notification must never prevent work in an offline or read-only profile.
        pass
