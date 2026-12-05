"""Autonomous flow bootstrap for SessionStart and SubagentStart (stdlib only).

The plugin injects a short core into the model context, so no project needs a
CLAUDE.md or AGENTS.md note for it. The hook is silent until the user opts in
once (`python flow_bootstrap.py init`), when `AGENT_FLOW=off`, or when the
profile disables it. Only the user's own profile can switch it on: a profile
inside a project can switch it off, and can add rules only when the user's
profile sets `trust_project_profile`. It never blocks, never prints plain text, and exits 0 on
every error (the error goes to <home>/errors.log).

Hook input (JSON on stdin): hook_event_name, session_id, source, cwd, agent_id,
transcript_path.

With `"log": true` in the user's profile the hook also appends one line per
session and subagent event to <home>/sessions/<session>.log: time, session,
event, ids and, at the end of a session or subagent, aggregate token counts read
from the transcript. It never records prompts, replies, paths or file contents.
Hook output (JSON on stdout): hookSpecificOutput.additionalContext. Codex accepts
only this form; Claude Code accepts it as well.
"""

import datetime
import hashlib
import json
import os
import re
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
HANDLED_EVENTS = ("SessionStart", "SubagentStart", "SubagentStop", "SessionEnd")
MAX_TRANSCRIPT_BYTES = 40 * 1024 * 1024
SESSION_LOG_SECONDS = 30 * 24 * 3600
MAX_ERROR_LOG_BYTES = 1024 * 1024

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
    own = user_profile_path()
    for parent in (directory, *directory.parents):
        candidate = parent / ".agent-flow" / PROFILE_NAME
        if candidate.is_file() and not same_file(candidate, own):
            return candidate
    return None


def same_file(first, second):
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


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
            try:
                age = time.time() - marker.stat().st_mtime
            except FileNotFoundError:  # another run is replacing it right now
                return False
            if age <= DEDUPE_SECONDS:
                return False
            # Claim the stale marker by renaming it; only one run can succeed.
            retired = marker.with_name(f"{marker.name}.old{os.getpid()}")
            try:
                os.replace(marker, retired)
            except FileNotFoundError:  # a rival run claimed it first
                return False
            except PermissionError:  # something else holds the marker: deliver rather than stay silent
                return True
            try:
                os.close(os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            except FileExistsError:
                return False
            finally:
                try:
                    retired.unlink()
                except OSError:
                    pass
            return True
        cleanup(directory)
        return True
    except OSError:
        return True


def cleanup(directory, max_age=None):
    cutoff = time.time() - (STALE_MARKER_SECONDS if max_age is None else max_age)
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


def clean_field(value, limit=60):
    """One short token for a log field. Anything outside letters, digits and . _ : - becomes _."""
    return re.sub(r"[^A-Za-z0-9._:-]+", "_", str(value or ""))[:limit].strip("_") or "-"


def transcript_usage(path):
    """Aggregate token counts from a Claude Code or Codex transcript, or a reason it was skipped.

    Only numbers leave this function. A Claude message appears on several lines, so
    the last usage per message id counts once. A Codex rollout reports running totals.
    """
    try:
        file = Path(path)
        if file.stat().st_size > MAX_TRANSCRIPT_BYTES:
            return "usage=skipped(size)"
        claude = {}
        codex = None
        with open(file, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if '"usage"' not in line and '"token_count"' not in line:
                    continue
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(entry, dict):
                    continue
                message = entry.get("message")
                if isinstance(message, dict) and isinstance(message.get("usage"), dict):
                    claude[message.get("id") or entry.get("uuid") or len(claude)] = message["usage"]
                body = entry.get("payload")
                if isinstance(body, dict) and body.get("type") == "token_count":
                    info = body.get("info")
                    if isinstance(info, dict) and isinstance(info.get("total_token_usage"), dict):
                        codex = info["total_token_usage"]
    except Exception:  # A transcript can be huge, deep or malformed; the log line must still be written.
        return "usage=unavailable"

    def number(usage, key):
        value = usage.get(key)
        return value if isinstance(value, int) and not isinstance(value, bool) else 0

    if claude:
        parts = [("in", "input_tokens"), ("cache_read", "cache_read_input_tokens"),
                 ("cache_write", "cache_creation_input_tokens"), ("out", "output_tokens")]
        totals = {label: sum(number(u, key) for u in claude.values()) for label, key in parts}
        return "usage claude " + " ".join(f"{label}={value}" for label, value in totals.items())
    if codex:
        parts = [("in", "input_tokens"), ("cached", "cached_input_tokens"), ("out", "output_tokens"),
                 ("reasoning", "reasoning_output_tokens")]
        return "usage codex " + " ".join(f"{label}={number(codex, key)}" for label, key in parts)
    return "usage=none"


def write_session_log(payload, event):
    """Append one line to the file of this session and writer.

    Parallel subagents of one session run in separate processes, and appends to one file
    from several Windows processes can lose lines, so each subagent writes its own file
    and `sessions` merges them by session id.
    """
    session = payload.get("session_id")
    if not session:
        return
    parts = []
    if event == "SessionStart":
        parts.append("source=" + clean_field(payload.get("source")))
    elif event in ("SubagentStart", "SubagentStop"):
        parts.append("agent=" + clean_field(payload.get("agent_type")))
        parts.append("id=" + clean_field(payload.get("agent_id"), 24))
    elif event == "SessionEnd":
        parts.append("reason=" + clean_field(payload.get("reason")))
    if event == "SessionEnd" and payload.get("transcript_path"):
        parts.append(transcript_usage(payload["transcript_path"]))
    if event == "SubagentStop":
        path = payload.get("agent_transcript_path")
        if path:
            parts.append(transcript_usage(path))
    stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    line = f"{stamp} | {clean_field(session, 80)} | {event} | {' '.join(parts) or '-'}\n"
    directory = user_home() / "sessions"
    directory.mkdir(parents=True, exist_ok=True)
    writer = clean_field(payload.get("agent_id") or "main", 24) if event.startswith("Subagent") else "main"
    target = directory / f"{safe_key('l', session)}.{writer}.log"
    fresh = not target.exists()
    with open(target, "a", encoding="utf-8", newline="") as handle:
        handle.write(line)
    if fresh:
        cleanup(directory, SESSION_LOG_SECONDS)


def decide(payload):
    """Return (event, core) to inject, or None for silence."""
    if os.environ.get("AGENT_FLOW", "").lower() == "off":
        return None
    event = payload.get("hook_event_name")
    if event not in HANDLED_EVENTS:
        return None
    profile, _ = effective_profile(payload.get("cwd"))
    if profile is None:
        return None
    if profile.get("log") is True:
        try:
            write_session_log(payload, event)
        except OSError as exc:
            log_error(f"session log: {type(exc).__name__}")
    if event in ("SessionEnd", "SubagentStop"):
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
        target = directory / "errors.log"
        mode = "a"
        if target.exists() and target.stat().st_size > MAX_ERROR_LOG_BYTES:
            mode = "w"  # keep the log bounded: start over instead of growing without limit
        with open(target, mode, encoding="utf-8") as handle:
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


def option_value(argv, name):
    """The value after an option, None when the option is absent. A missing value exits with a message."""
    if name not in argv:
        return None
    index = argv.index(name)
    if index + 1 >= len(argv):
        raise SystemExit(f"flow_bootstrap: {name} needs a value")
    return argv[index + 1]


def init(argv):
    home = user_home()
    alias = option_value(argv, "--alias") or "default"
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
    cwd = option_value(argv, "--cwd") or os.getcwd()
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


def sessions(argv):
    """List the recorded sessions: first and last event time, events, and the last session usage line."""
    directory = user_home() / "sessions"
    files = sorted(directory.glob("*.log")) if directory.is_dir() else []
    by_session = {}
    for file in files:
        for line in file.read_text(encoding="utf-8", errors="replace").splitlines():
            fields = line.split(" | ")
            if len(fields) >= 4:
                by_session.setdefault(fields[1], []).append(fields)
    rows = []
    for entries in by_session.values():
        entries.sort(key=lambda fields: fields[0])
        if entries:
            usage = ""
            for entry in reversed(entries):
                position = (" " + entry[3]).find(" usage")
                if entry[2] == "SessionEnd" and position >= 0:
                    usage = entry[3][position:].strip()
                    break
            rows.append((entries[0][0], f"{entries[0][0]} .. {entries[-1][0]}  {entries[0][1]}  "
                                        f"events={len(entries)}  {usage}".rstrip()))
    if not rows:
        print("no session logs (set \"log\": true in the user profile to record them)")
        return 0
    for _, text in sorted(rows):
        print(text)
    return 0


def is_prompt(entry, message):
    """A real user prompt starts a turn. Tool results, injected skill text and summaries do not."""
    if entry.get("type") != "user" or entry.get("isSidechain") or entry.get("isMeta") or entry.get("isCompactSummary"):
        return False
    origin = entry.get("origin")
    if isinstance(origin, dict) and origin.get("kind") == "task-notification":
        return False
    content = message.get("content")
    if isinstance(content, str):
        return not content.lstrip().startswith(("<local-command", "<task-notification"))
    if isinstance(content, list):
        kinds = {block.get("type") for block in content if isinstance(block, dict) and isinstance(block.get("type"), str)}
        return "text" in kinds and "tool_result" not in kinds
    return False


def skill_turns(path, seen):
    """Read a transcript once per report. Return (turns, error), or (None, None) for a duplicate.

    skills is a list of (name, "auto" | "user"); usage maps a message id to its last usage dict.
    """
    file = Path(path)
    try:
        info = file.stat()
        identity = (info.st_dev, info.st_ino) if info.st_ino else os.path.normcase(os.path.realpath(file))
        if identity in seen:
            return None, None
        if info.st_size > MAX_TRANSCRIPT_BYTES:
            return None, f"{file.name}: skipped, over {MAX_TRANSCRIPT_BYTES // (1024 * 1024)} MB"
        handle = open(file, encoding="utf-8", errors="replace")
    except OSError:
        return None, f"{file.name}: cannot be read"
    turns, current, assistant_seen, usage_seen, rollout, calls = [], None, False, False, False, set()
    with handle:
        # Iterate the file, not str.splitlines(): Claude writes U+2028 raw inside JSON strings.
        for line in handle:
            try:
                entry = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(entry, dict) or entry.get("isSidechain"):
                continue
            rollout = rollout or isinstance(entry.get("payload"), dict)
            message = entry.get("message") if isinstance(entry.get("message"), dict) else {}
            if is_prompt(entry, message):
                current = {"skills": [], "usage": {}}
                turns.append(current)
                content = message.get("content")
                text = content if isinstance(content, str) else " ".join(
                    block["text"] for block in content
                    if isinstance(block, dict) and isinstance(block.get("text"), str))
                found = re.search(r"<command-name>/?([^<\s]{1,80})</command-name>", text)
                if found:
                    current["skills"].append((clean_field(found.group(1), 60), "user"))
            elif entry.get("type") == "assistant":
                assistant_seen = True
                if current is None:
                    current = {"skills": [], "usage": {}}
                    turns.append(current)
                if isinstance(message.get("usage"), dict):
                    usage_seen = True
                    key = next((v for v in (message.get("id"), entry.get("uuid")) if isinstance(v, str) and v),
                               len(current["usage"]))
                    current["usage"][key] = message["usage"]
                content = message.get("content")
                for block in content if isinstance(content, list) else []:
                    if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Skill":
                        name = block["input"].get("skill") if isinstance(block.get("input"), dict) else None
                        call_id = block.get("id")
                        if isinstance(name, str) and name and not (isinstance(call_id, str) and call_id in calls):
                            if isinstance(call_id, str):
                                calls.add(call_id)
                            current["skills"].append((clean_field(name, 60), "auto"))
    if not assistant_seen:
        if rollout:
            return None, f"{file.name}: looks like a Codex rollout, which is not supported (no verified skill record)"
        return None, f"{file.name}: no assistant entries, nothing to report"
    if not usage_seen:
        return None, f"{file.name}: assistant entries carry no usage; the transcript format is not recognised"
    seen.add(identity)
    return turns, None


def skill_report(paths):
    """Aggregate per skill: calls, how invoked, and the usage of the turn each call sat in."""
    totals, errors, turn_count, files = {}, [], 0, 0
    seen = set()
    for path in paths:
        turns, error = skill_turns(path, seen)
        if error:
            errors.append(error)
        if turns is None:
            continue
        files += 1
        turn_count += len(turns)
        for turn in turns:
            names = sorted({name for name, _ in turn["skills"]})
            if not names:
                continue
            usage = {"in": 0, "cache_read": 0, "cache_write": 0, "out": 0}
            keys = {"in": "input_tokens", "cache_read": "cache_read_input_tokens",
                    "cache_write": "cache_creation_input_tokens", "out": "output_tokens"}
            for item in turn["usage"].values():
                for label, key in keys.items():
                    value = item.get(key)
                    usage[label] += value if isinstance(value, int) and not isinstance(value, bool) else 0
            for name in names:
                row = totals.setdefault(name, {"calls": 0, "auto": 0, "user": 0, "shared": 0, **{k: 0 for k in usage}})
                row["shared"] += 1 if len(names) > 1 else 0
                for skill, how in turn["skills"]:
                    if skill == name:
                        row["calls"] += 1
                        row[how] += 1
                for label, value in usage.items():
                    row[label] += value
    return totals, errors, files, turn_count


def skills_command(argv):
    """Per-skill call and turn-usage report over transcript files named on the command line."""
    if not argv or argv[0] in ("-h", "--help"):
        print("usage: flow_bootstrap.py skills <claude-transcript.jsonl> [...]")
        print("Counts Skill-tool calls and typed slash commands per skill and sums the token usage of the")
        print("turn each call sat in. Usage is a turn total, not the cost of the skill; turns that call")
        print("several skills are counted for each (see shared). Claude Code transcripts only.")
        return 0
    totals, errors, files, turn_count = skill_report(argv)
    for error in errors:
        print(error)
    if not files:
        return 1
    print(f"files={files} turns={turn_count} skills={len(totals)}")
    if totals:
        print("skill | calls | auto | user | shared | in | cache_read | cache_write | out")
    for name, row in sorted(totals.items(), key=lambda item: (-item[1]["out"], item[0])):
        print(" | ".join([name] + [str(row[k]) for k in
                                    ("calls", "auto", "user", "shared", "in", "cache_read", "cache_write", "out")]))
    return 0 if not errors else 1


def main(argv):
    command = argv[1] if len(argv) > 1 else ""
    if command in ("init", "status", "sessions", "skills"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if command == "sessions":
        return sessions(argv[2:])
    if command == "skills":
        return skills_command(argv[2:])
    if command == "init":
        return init(argv[2:])
    if command == "status":
        return status(argv[2:])
    return run_hook()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
