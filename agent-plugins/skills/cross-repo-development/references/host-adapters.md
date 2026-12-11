# Host adapters

Use the host's native workspace and session operations where available. Treat project grouping, task links, and session restoration as capabilities to verify on the active version. A Git worktree has its own files, index, and HEAD and shares repository-level metadata with other worktrees of that repository. Terminal state, chat history and permissions belong to the host. Ports, databases and caches may still be shared. [Git worktree reference](https://git-scm.com/docs/git-worktree)

## What to verify on the active host

| Operation | Evidence to collect |
|---|---|
| Inspect | Access to the target repository and host's worktree, operation, and session state. An unavailable inventory is an unknown state for recovery. |
| Create | Ability to target the verified repository, base and execution host and obtain a worktree reference. Record the operation before requesting it. |
| Launch | Ability to root a new session in the verified worktree and obtain its receipt or session ID. |
| Resume | Ability to reopen the recorded session and confirm its target root. If history cannot move between ADEs, hand off the existing worktree, task state and proof references to a new authorized session only after accounting for the old owner. |
| Verify | Ability to run the target repository's prescribed checks using its required runtime and to identify the inputs actually tested. |

Use the task record across ADEs. Read provider IDs in their original host or namespace and record new IDs when switching. To change execution hosts, first verify the worktree and candidate revision on the destination and preserve any uncommitted work and required configuration on the origin. Treat disk paths on different hosts as distinct.

When project instructions require Docker Compose, use the repository's existing `docker compose` commands and isolated services. A local shell, a host-installed runtime, or a differently scoped Docker environment cannot stand in for that check. If Docker Compose is unavailable, record the check as blocked with the observed reason. Continue only the independent work that fits the project's instructions.

Optionally run `python -I "<skill-dir>/scripts/check_task.py" execution OBSERVATION.json` in a location permitted by the project. Set `action` to `research`, `inspect`, `create`, `launch`, `resume` or `verify`. For implementation actions, classify the specific host capability as `available`, `manual`, `unavailable` or `unknown`. For verification, record the names of the `required_runtime` and `observed_runtime` from the target project's rules and current session. Use `null` for an unobserved runtime. A matching `docker-compose` runtime means the required project isolation is in effect.

The helper returns `read-only`, `available`, `manual`, `inspect` or `blocked`. For manual operations use the available authorized application surface, then recheck the result. Inspect unknown capabilities before dispatch or testing. These are execution options and do not grant approval or prove that an operation ran.

## Orca

- In the desktop app, choose the target repository's project. Reopen the task's worktree there, or create a New Workspace from the target base and choose the agent as its starting surface. Attach the issue link in both workspaces when the tracker is supported and record both workspace references in the task. The Parent workspace picker is limited to the same repository. Cross-repository worktrees appear under their respective projects. [Orca worktree documentation](https://github.com/stablyai/orca/blob/main/docs/site/content/docs/model/worktrees.mdx)
- If host automation is available and authorized, use the installed Orca guides for discovery, placement, launch receipts and recovery. Select the target project explicitly and verify the execution host. Use a top-level worktree in the target project for a new cross-repository checkout, or pass its existing worktree selector for a supervised worker. Use Orca's own operations to retain workspace and session registration. [Orca CLI guide](https://github.com/stablyai/orca/blob/main/skill-guides/orca-cli.md) and [Orca orchestration guide](https://github.com/stablyai/orca/blob/main/skill-guides/orchestration.md)

## Codex

- In the desktop app, select the target repository project. Resume the matching worktree chat, or create a chat with **Worktree** and the target base. Codex can start at detached HEAD. Record that SHA and use **Create branch here** when the task needs a named branch. Store the shared task and origin link in the task record and give the link to the new chat. [Codex desktop worktrees](https://learn.chatgpt.com/docs/environments/git-worktrees)
- For a Git-managed checkout and an authorized Codex CLI session, set its root with `codex --cd <target-worktree>` or select the same path when resuming the session. [Codex CLI reference](https://learn.chatgpt.com/docs/cli/reference)

## Claude Code

- For a new Claude-managed worktree, start `claude --worktree <task-name>` from the target repository and verify the selected base. For a specific base, use a Git-managed worktree and start Claude Code in its root. To resume, follow Claude Code's launch-directory rules for the recorded session ID and recheck its root and revision. Reusing the creation flag can reset an existing checkout in some configurations. Verify retention when leaving the session. [Claude Code worktrees](https://code.claude.com/docs/en/worktrees)

## VS Code and other hosts

- In VS Code with a supported agent, select **New Worktree** for the target repository. In a multi-folder workspace that offers it, use the per-repository move prompt when changes expand. **New Worktree for All Folders** provisions worktrees up front, so reserve it for tasks already known to require changes in every Git folder. [VS Code worktrees](https://code.visualstudio.com/docs/agents/run/worktrees)
- Where the host can start a session in a user-managed directory, inspect existing worktrees with `git -C <target-checkout> worktree list --porcelain`. For a new task branch, use `git -C <target-checkout> worktree add -b <task-branch> <target-worktree> <base-ref>` and start the agent rooted at the resulting path. Use the task record for linkage. For a host-managed or remote checkout, use its documented session and checkout controls.
