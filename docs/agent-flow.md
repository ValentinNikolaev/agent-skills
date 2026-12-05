# Agent flow bootstrap

The `project-tools` plugin ships one hook, `flow_bootstrap.py`, that gives the model a short
working core at the start of a session. The plugin brings the core itself, so no project
needs a `CLAUDE.md` or `AGENTS.md` note for it. The hook is a no-op until you opt in once.

## Opt in once per user

```sh
python "<plugin-root>/hooks/flow_bootstrap.py" init --alias myname
```

This creates `~/.agent-flow/profile.json`. From then on every new session on Claude Code
and Codex receives the core. Nothing is created in your projects. Check the state with
`python "<plugin-root>/hooks/flow_bootstrap.py" status`, which says why the hook is silent
or which profile is active. Without the script path, create the file by hand:

```json
{ "schema": 1, "enabled": true, "alias": "myname", "legacy_core": false, "rules": [] }
```

## What it does

- Injects about 650 characters (hard cap 2,000) as JSON `additionalContext` on session
  start, `/clear` and compaction, and on a Codex fork, plus a one-sentence note to each
  subagent.
- Does not inject on `resume`: both hosts keep the earlier injection in the resumed
  history, so a second copy would only cost tokens.
- Never blocks, never prints plain text, exits 0 on every error and writes the error to
  `<home>/errors.log`, which starts over once it passes 1 MB.
- Delivers once per session and source even when two registrations run it (a 10-second
  marker window under `<home>/seen/`). A filesystem problem delivers twice rather than
  not at all.
- The core ranks lowest: project instructions and the user's explicit request win.

## Profile lookup and switches

Only your own profile switches the hook on. A repository you clone can never opt you in or
add instructions to your sessions.

1. The user profile: `AGENT_FLOW_HOME/profile.json` when that variable is set (a directory
   that also holds the markers and the error log, and the only location read), otherwise
   `~/.agent-flow/profile.json`. Without it the hook is silent.
2. A project profile, `.agent-flow/profile.json` in the working directory or its nearest
   parent, is read only when `AGENT_FLOW_HOME` is not set. It can switch the hook off
   (`enabled: false` or `legacy_core: true`). Its `alias` and `rules` apply only when the
   user profile has `"trust_project_profile": true`. Otherwise they are ignored.

| Switch | Effect |
|---|---|
| `AGENT_FLOW=off` in the environment | silent |
| `"enabled"` | only `true` or an absent key keeps the hook on; any other value is silent |
| `"legacy_core": true` | silent. Use it in a repository that already injects its own flow core, to avoid a double injection. |
| `"alias"` | the name shown in the core (whitespace collapsed, 40 characters) |
| `"rules"` | up to six extra rule lines (200 characters each), numbered after the built-in five |
| `"trust_project_profile": true` | user profile only: let a project profile supply `alias` and `rules` |

The profile is private data. Keep company names and project rules there, not in the plugin.
`status` reports which profile is in force. The error log is written only for a user who has
a profile.

## Optional session log

Set `"log": true` in your own profile to record one line per event in
`<home>/sessions/l.<session>.<id>.<writer>.log`: `time | session | event | detail`. Events are session
start (including resume), subagent start and stop, and session end. The detail holds the
source or reason, the agent type and a short id, and at the end of a session or subagent the
aggregate token counts read from the transcript (`usage claude in=… cache_read=… cache_write=… out=…`
or `usage codex in=… cached=… out=… reasoning=…`). The hook never records prompts, replies,
working directories or file contents, and skips a transcript over 40 MB. A project profile
cannot turn the log on. The main session and each subagent write their own file, because
appends from several processes to one file can lose lines on Windows, and `sessions` merges the
files by session. Log files older than 30 days are deleted when a new one is created.

`python "<plugin-root>/hooks/flow_bootstrap.py" sessions` lists the recorded sessions with
their first and last event time, event count and last usage line.

## Per-skill usage report

`python "<plugin-root>/hooks/flow_bootstrap.py" skills <transcript.jsonl> [...]` reads the
Claude Code transcript files you name (it never searches for them) and prints, per skill, the
calls, how many the model made (`auto`) and how many you typed as a slash command (`user`),
and the token usage of the turn each call sat in. Treat the tokens as a turn total, not the
cost of the skill: the turn also holds your prompt, tool results and the rest of the work, a
turn that calls several skills is counted for each (the `shared` column), and typed built-in
commands such as `/compact` appear as well. Subagent entries are ignored. The output holds
skill names and numbers only, never prompt or reply text. A Codex rollout, a file with no assistant entries, a transcript with
no usage data and a file that cannot be read are reported and fail the run, so a format change
shows up as an error instead of as zeros.

## Host facts the design relies on

Measured on Claude Code 2.1.332 and Codex CLI 0.172.0 on Windows: plain stdout reaches the
model only on Claude, so the hook uses JSON on both; a synchronous (`async: false`) hook
injects before the first response while an asynchronous one arrives a step late; subagents
do not inherit the parent's injection, so `SubagentStart` carries its own note; about 9,000
characters arrive whole, which is why the core stays far below that.

## Ownership

Hooks are generated per plugin. Only `project-tools` carries the bootstrap
(`agent-plugins/hooks/project-tools/`); the other six plugins keep the release notice alone,
so the core is never injected twice by different plugins.
