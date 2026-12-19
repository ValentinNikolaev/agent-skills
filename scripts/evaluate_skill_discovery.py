"""Opt-in native skill-discovery evaluation. Dry-run never starts a host."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/activation_cases.json"
PLUGINS = ROOT / "plugins"
PROFILES = ("minimal", "marketplace", "mixed")
HOSTS = ("codex", "claude")


def catalog():
    owners = {}
    for plugin in sorted(PLUGINS.iterdir()):
        if not plugin.is_dir():
            continue
        for skill in (plugin / "skills").glob("*/SKILL.md"):
            name = skill.parent.name
            if name in owners:
                raise ValueError(f"duplicate skill: {name}")
            owners[name] = plugin.name
    return owners


def cases():
    data = json.loads(FIXTURES.read_text(encoding="utf-8"))
    if len({c["id"] for c in data}) != len(data):
        raise ValueError("duplicate case id")
    for case in data:
        if case["category"] not in {"direct", "indirect", "negative", "incomplete", "overlap"}:
            raise ValueError(case["id"])
    return data


def plugins_for(case, profile, owners):
    if profile not in PROFILES:
        raise ValueError(profile)
    if case["skill"] not in owners:
        raise ValueError(f"unknown theme: {case['skill']}")
    return sorted({owners[case["skill"]]} if profile == "minimal" else set(owners.values()))


def plan(case, profile, owners, ordered=None):
    plugins = plugins_for(case, profile, owners)
    installed = sorted(s for s, p in owners.items() if p in plugins)
    if profile == "mixed":
        installed.extend(["synthetic-a", "synthetic-b"])
    expected = case["expected_skills"]
    if ordered is None:
        ordered = case.get("ordered", False)
    if not isinstance(ordered, bool):
        raise ValueError(f"invalid order flag: {case['id']}")
    return {"id": case["id"], "category": case["category"], "profile": profile,
            "plugins": plugins, "installed_skills": installed,
            "input_hash": hashlib.sha256(case["prompt"].encode()).hexdigest(),
            "expected": expected, "ordered": ordered}


def grade(expected, observed, installed, *, ordered=False, instrumented=True):
    if not instrumented:
        return "unverified"
    if any(s not in installed for s in expected):
        return "missing-ownership"
    if expected == [] and observed == []:
        return "correct-abstention"
    if ordered:
        return "pass" if expected == observed else "wrong-selection"
    return "pass" if sorted(expected) == sorted(observed) else "wrong-selection"


def parse_trace(host, lines):
    """Accept only structural native invocation events, never assistant prose."""
    invoked = []
    seen_start = seen_end = False
    for line in lines:
        try:
            event = json.loads(line)
        except (ValueError, TypeError):
            continue
        if not isinstance(event, dict):
            return invoked, False, "invalid native event schema"
        if host == "claude":
            if event.get("type") == "system" and event.get("subtype") == "init":
                seen_start = True
            if event.get("type") == "result":
                seen_end = True
            if event.get("type") == "assistant":
                message = event.get("message")
                if not isinstance(message, dict) or not isinstance(message.get("content"), list):
                    return invoked, False, "invalid native event schema"
                for block in message["content"]:
                    if not isinstance(block, dict):
                        return invoked, False, "invalid native event schema"
                    if block.get("type") == "tool_use" and block.get("name") == "Skill":
                        inputs = block.get("input")
                        if not isinstance(inputs, dict):
                            return invoked, False, "invalid native event schema"
                        name = inputs.get("skill")
                        if isinstance(name, str):
                            invoked.append(name.split(":")[-1])
        elif host == "codex":
            if event.get("type") == "thread.started":
                seen_start = True
            if event.get("type") == "turn.completed":
                seen_end = True
            item = event.get("item", {})
            if not isinstance(item, dict):
                return invoked, False, "invalid native event schema"
            if event.get("type") == "item.completed" and item.get("type") == "skill_invocation":
                name = item.get("skill")
                if isinstance(name, str):
                    invoked.append(name.split(":")[-1])
        else:
            raise ValueError(host)
    if not seen_start or not seen_end:
        return invoked, False, "incomplete native event stream"
    # A complete stream without an explicit invocation-capable signal cannot
    # prove abstention. Hosts must emit this capability marker in their trace.
    capability = False
    for line in lines:
        try:
            marker = json.loads(line)
        except ValueError:
            continue
        if isinstance(marker, dict) and marker.get("type") == "skill_discovery.instrumentation" and marker.get("source") == host:
            capability = True
    if host == "codex" and not capability:
        return invoked, False, "Codex JSONL lacks confirmed skill-invocation instrumentation"
    if host == "claude":
        # Claude's Skill tool_use is positive evidence. An empty trace cannot
        # distinguish abstention from a host that suppressed the Skill tool.
        if not invoked and not capability:
            return [], False, "no Skill tool invocation or abstention instrumentation"
    return invoked, True, None


def stage(workspace, selection, host):
    workspace.mkdir(parents=True, exist_ok=True)
    for name in selection["plugins"]:
        source = PLUGINS / name
        target = workspace / "plugins" / name
        shutil.copytree(source, target, ignore=shutil.ignore_patterns("hooks", "*.jsonl"))
    if selection["profile"] == "mixed":
        for name in ("synthetic-a", "synthetic-b"):
            folder = workspace / "plugins" / name
            (folder / "skills" / name).mkdir(parents=True)
            (folder / "skills" / name / "SKILL.md").write_text(
                f"---\nname: {name}\ndescription: Synthetic routing competitor for offline evaluation.\n---\n\nNo actions.\n", encoding="utf-8")
            (folder / ".claude-plugin").mkdir()
            (folder / ".claude-plugin" / "plugin.json").write_text(
                json.dumps({"name": name, "skills": "./skills/"}), encoding="utf-8")
    if host == "codex":
        home = workspace / "codex-home"
        home.mkdir()
        skills = home / "skills"
        skills.mkdir()
        for plugin in selection["plugins"]:
            for source in (workspace / "plugins" / plugin / "skills").iterdir():
                if source.is_dir():
                    shutil.copytree(source, skills / source.name)
        if selection["profile"] == "mixed":
            for name in ("synthetic-a", "synthetic-b"):
                shutil.copytree(workspace / "plugins" / name / "skills" / name, skills / name)
        return home
    return workspace


def command(host, workspace, selection, model, effort):
    if host == "codex":
        return ["codex", "exec", "--json", "--ephemeral", "--ignore-user-config",
                "--sandbox", "read-only", "--skip-git-repo-check", "-C", str(workspace),
                "-m", model, "-c", f'model_reasoning_effort="{effort}"', "-"]
    cmd = ["claude", "--print", "--output-format", "stream-json", "--restricted",
           "--strict-mcp-config", "--setting-sources", "", "--tools", "Skill,Read",
           "--permission-mode", "dontAsk", "--model", model, "--effort", effort]
    for name in selection["plugins"] + (["synthetic-a", "synthetic-b"] if selection["profile"] == "mixed" else []):
        cmd += ["--plugin-dir", str(workspace / "plugins" / name)]
    return cmd


def run_one(case, selection, host, model, effort, timeout):
    # Codex's read-only sandbox does not establish a read boundary around the
    # temporary workspace. No paid session starts until a confined adapter is
    # available and its skill event format has been calibrated.
    if host == "codex":
        return {"host": host, "host_version": None, "model": model, "effort": effort,
                "enabled_skills": selection["installed_skills"], "input_hash": selection["input_hash"],
                "observed_invocations": [], "result": "unverified",
                "unverified_reason": "Codex CLI read confinement and skill invocation instrumentation unavailable"}
    with tempfile.TemporaryDirectory(prefix="skill-discovery-") as temp:
        workspace = Path(temp)
        home = stage(workspace, selection, host)
        env = {k: os.environ[k] for k in ("PATH", "SystemRoot", "WINDIR", "TMP", "TEMP",
                                           "OPENAI_API_KEY", "ANTHROPIC_API_KEY") if k in os.environ}
        env["HOME"] = str(workspace)
        env["USERPROFILE"] = str(workspace)
        if host == "codex":
            env["CODEX_HOME"] = str(home)
        try:
            result = subprocess.run(command(host, workspace, selection, model, effort), input=case["prompt"],
                                    text=True, capture_output=True, timeout=timeout, cwd=workspace, env=env)
            observed, instrumented, reason = parse_trace(host, result.stdout.splitlines())
            if result.returncode:
                instrumented, reason = False, f"host exited {result.returncode}"
        except (OSError, subprocess.TimeoutExpired) as exc:
            observed, instrumented, reason = [], False, type(exc).__name__
    try:
        version = subprocess.run([host, "--version"], capture_output=True,
                                 text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        version = None
    return {"host": host, "host_version": version, "model": model, "effort": effort,
            "enabled_skills": selection["installed_skills"], "input_hash": selection["input_hash"],
            "observed_invocations": observed, "result": grade(selection["expected"], observed,
            selection["installed_skills"], ordered=selection["ordered"], instrumented=instrumented),
            "unverified_reason": reason}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", action="append", help="Case ID (repeatable); omitted selects all")
    parser.add_argument("--profile", choices=PROFILES, action="append")
    parser.add_argument("--host", choices=HOSTS, action="append")
    parser.add_argument("--model")
    parser.add_argument("--effort", choices=("low", "medium", "high"), default="medium")
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--live", action="store_true", help="Opt in to paid native host sessions")
    parser.add_argument("--output", type=Path, help="Write full manifest/results outside model workspace")
    args = parser.parse_args()
    selected = [c for c in cases() if not args.case or c["id"] in args.case]
    if args.case and len(selected) != len(set(args.case)):
        parser.error("unknown or repeated case ID")
    if args.live and (not args.model or not args.output):
        parser.error("live runs require explicit model and output path")
    if args.live and not args.case:
        parser.error("live runs require frozen case IDs")
    if args.timeout <= 0:
        parser.error("timeout must be positive")
    if args.repetitions <= 0:
        parser.error("repetitions must be positive")
    if args.live and len(selected) * len(args.profile or PROFILES) * len(args.host or HOSTS) * args.repetitions > 72:
        parser.error("live run exceeds 72-session per-revision ceiling")
    owners = catalog()
    rows = []
    def save():
        if args.output:
            scratch = args.output.with_name(args.output.name + ".tmp")
            scratch.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
            scratch.replace(args.output)
    for case in selected:
        for profile in args.profile or PROFILES:
            entry = plan(case, profile, owners)
            for host in args.host or HOSTS:
                for repetition in range(1, args.repetitions + 1):
                    row = {"case_id": case["id"], "host": host, "repetition": repetition, **entry}
                    if args.live:
                        row["observation"] = run_one(case, entry, host, args.model, args.effort, args.timeout)
                    rows.append(row)
                    if args.live:
                        save()
    output = json.dumps(rows, indent=2)
    if args.output:
        save()
    else:
        print(output)


if __name__ == "__main__":
    main()
