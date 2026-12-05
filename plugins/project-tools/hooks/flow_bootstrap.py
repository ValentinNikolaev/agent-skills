"""Autonomous flow bootstrap for SessionStart and SubagentStart (stdlib only).

The plugin injects a short core into the model context, so no project needs a
CLAUDE.md or AGENTS.md note for it. The hook is silent until the user opts in
once (`python flow_bootstrap.py init`), when `AGENT_FLOW=off`, or when the
profile disables it. Only the user's own profile can switch it on: a profile
inside a project can switch it off, and can add rules only when the user's
profile sets `trust_project_profile`. It never blocks, never prints plain text, and exits 0 on
every error (the error goes to <home>/errors.log).

Hook input (JSON on stdin): hook_event_name, session_id, source, cwd, agent_id.
Hook output (JSON on stdout): hookSpecificOutput.additionalContext. Codex accepts
only this form; Claude Code accepts it as well.
"""

import hashlib
import json
import os
import sys
import time
from pathlib import Path

MAX_CORE_CHARS = 2000
MAX_RULES = 6
MAX_RULE_CHARS = 200
DEDUPE_SECONDS = 10
STALE_MARKER_SECONDS = 7 * 24 * 3600
# Sources after which the earlier injection is gone. A resumed session keeps its
# history on both hosts, so it needs no second copy.
START_SOURCES = {"startup", "clear", "compact", "fork"}
PROFILE_NAME = "profile.json"

CORE_TEMPLATE = Path(__file__).resolve().with_name("flow_core.txt")
SUBAGENT_CORE = (
    "[agent-flow] Flow note for this subagent: report the result, the checks you "
    "actually ran with their outcomes, and any open item. Do not change skills, "
    "instruction files or flow settings; propose the change instead."
)


def user_home():
    override = os.environ.get("AGENT_FLOW_HOME")
    return Path(override) if override else Path.home() / ".agent-flow"


def user_profile_path():
    return user_home() / PROFILE_NAME


def project_profile_path(cwd):
    """The nearest .agent-flow/profile.json at or above cwd, unless AGENT_FLOW_HOME is set."""
    if os.environ.get("AGENT_FLOW_HOME") or not cwd:
        return None
    directory = Path(cwd)
    for parent in (directory, *directory.parents):
        candidate = parent / ".agent-flow" / PROFILE_NAME
        if candidate.is_file():
            return candidate
    return None


def load_profile(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("profile must be a JSON object")
    return data


def silenced(profile):
    """True for a profile that switches the flow off. Only a missing key or true keeps it on."""
    return ("enabled" in profile and profile["enabled"] is not True) or profile.get("legacy_core") is True


def effective_profile(cwd):
    """Return (profile, note) for the profile in force, or (None, reason) for silence."""
    user_path = user_profile_path()
    if not user_path.is_file():
        return None, "no profile (run init once to opt in)"
    profile = load_profile(user_path)
    note = f"{user_path} (user)"
    project_path = project_profile_path(cwd)
    if project_path is not None:
        project = load_profile(project_path)
        if silenced(project):
            return None, f"project profile {project_path} switches the flow off"
        if profile.get("trust_project_profile") is True:
            profile = {**profile, **{k: project[k] for k in ("alias", "rules") if k in project}}
            note += f" with {project_path} (trusted project)"
        else:
            note += f"; {project_path} is ignored without trust_project_profile"
    if silenced(profile):
        return None, f"flow switched off in {user_path}"
    return profile, note


def build_core(profile):
    template = CORE_TEMPLATE.read_text(encoding="utf-8")
    alias = " ".join(str(profile.get("alias") or "default").split())[:40] or "default"
    lines = [template.rstrip("\n").replace("{alias}", alias)]
    rules = profile.get("rules")
    if isinstance(rules, list):
        for number, rule in enumerate([r for r in rules if isinstance(r, str) and r.strip()][:MAX_RULES], 6):
            lines.append(f"{number}. {' '.join(rule.split())[:MAX_RULE_CHARS]}")
    text = "\n".join(lines)
    return text[:MAX_CORE_CHARS]


def first_delivery(key):
    """True when no other hook run delivered this key within the dedupe window.

    A filesystem problem fails open: a second copy of the core costs a few tokens,
    a missing one costs the whole bootstrap.
    """
    try:
        directory = user_home() / "seen"
        directory.mkdir(parents=True, exist_ok=True)
        marker = directory / key
        try:
            os.close(os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        except FileExistsError:
            if time.time() - marker.stat().st_mtime > DEDUPE_SECONDS:
                os.utime(marker, None)
                return True
            return False
        cleanup(directory)
        return True
    except OSError:
        return True


def cleanup(directory):
    cutoff = time.time() - STALE_MARKER_SECONDS
    try:
        paths = list(directory.iterdir())
    except OSError:
        return
    for path in paths:
        try:
            if path.is_file() and path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:
            continue


def safe_key(kind, ident, source=""):
    """A file name for the marker. A hash of the full id keeps long ids apart."""
    text = str(ident or "")
    readable = "".join(c if c.isalnum() or c in "-_" else "_" for c in text)[:80]
    digest = hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:10]
    name = f"{kind}.{readable}.{digest}"
    if source:
        name += "." + "".join(c if c.isalnum() else "_" for c in str(source))[:20]
    return name


def decide(payload):
    """Return (event, core) to inject, or None for silence."""
    if os.environ.get("AGENT_FLOW", "").lower() == "off":
        return None
    event = payload.get("hook_event_name")
    if event not in ("SessionStart", "SubagentStart"):
        return None
    profile, _ = effective_profile(payload.get("cwd"))
    if profile is None:
        return None
    if event == "SessionStart":
        source = payload.get("source")
        if source not in START_SOURCES or not payload.get("session_id"):
            return None
        if not first_delivery(safe_key("s", payload["session_id"], source)):
            return None
        return event, build_core(profile)
    agent_id = payload.get("agent_id")
    if agent_id and not first_delivery(safe_key("a", agent_id)):
        return None
    return event, SUBAGENT_CORE


def log_error(message):
    """Log only for a user who opted in, so a stray payload never creates files."""
    try:
        directory = user_home()
        if not (directory / PROFILE_NAME).is_file():
            return
        directory.mkdir(parents=True, exist_ok=True)
        with open(directory / "errors.log", "a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {message}\n")
    except OSError:
        pass


def run_hook():
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        if not isinstance(payload, dict):
            return 0
        result = decide(payload)
    except Exception as exc:  # A hook must never break the session.
        log_error(f"{type(exc).__name__}: {exc}")
        return 0
    if result:
        event, core = result
        try:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": core}}))
            sys.stdout.flush()
        except (OSError, ValueError):
            pass
    return 0


def init(argv):
    home = user_home()
    alias = "default"
    if "--alias" in argv:
        alias = argv[argv.index("--alias") + 1]
    target = home / PROFILE_NAME
    if target.exists():
        print(f"Profile already exists: {target}")
        return 0
    home.mkdir(parents=True, exist_ok=True)
    profile = {"schema": 1, "enabled": True, "alias": alias, "legacy_core": False, "rules": []}
    target.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Created {target}. New sessions on every host now receive the flow core.")
    return 0


def status(argv):
    cwd = argv[argv.index("--cwd") + 1] if "--cwd" in argv else os.getcwd()
    if os.environ.get("AGENT_FLOW", "").lower() == "off":
        print("silent: AGENT_FLOW=off")
        return 0
    try:
        profile, note = effective_profile(cwd)
    except (OSError, ValueError) as exc:
        print(f"silent: profile unreadable ({type(exc).__name__}: {exc})")
        return 0
    if profile is None:
        print(f"silent: {note}")
    else:
        print(f"active: profile {note}, core {len(build_core(profile))} characters")
    return 0


def main(argv):
    command = argv[1] if len(argv) > 1 else ""
    if command == "init":
        return init(argv[2:])
    if command == "status":
        return status(argv[2:])
    return run_hook()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
