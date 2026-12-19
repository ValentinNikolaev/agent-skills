# Upgrade from v37 or install the thematic marketplace

The marketplace name is `valentin-agent-plugins`. Starting with v38 the existing plugin installs review and verification skills. Its review command stays `agent-plugins:code-review`. Use `plugin:skill` for a qualified call. For example, replace `agent-plugins:review-arch` with `architecture:review-arch`. This table covers the current public inventory. Files in a plugin's `support/` directory are dependencies, not discoverable commands.

| Install this plugin | Use these skills |
| --- | --- |
| `agent-plugins` | `code-review`, `fix-pr`, `monitor-ci`, `plan-review`, `prove-checks`, `review-replay`, `review-retrospective`, `review-spec`, `verify-impl`, `vet-dependency` |
| `architecture` | `api-and-interface-design`, `planning-and-task-breakdown`, `review-arch`, `write-adr`, `write-spec` |
| `development` | `admin-dashboard-design`, `claude-api`, `clean-code-comments`, `code-simplification`, `console-ux-design`, `cross-repo-development`, `debugging-and-error-recovery`, `deprecation-and-migration`, `fastapi-development`, `go-benchmark`, `go-security-audit`, `php-modernization`, `test-driven-development`, `typescript-type-design`, `uv-project-workflow`, `zod` |
| `docs-and-pages` | `audit-docs`, `github-pages-audit`, `github-pages-content`, `github-pages-create`, `github-pages-design`, `github-pages-improve`, `plan-docs`, `write-api-reference`, `write-developer-docs` |
| `education` | `education-adaptive-tutoring`, `education-assessment-design`, `education-curriculum-analysis`, `education-exam-preparation`, `education-instructional-design`, `education-learning-analytics`, `education-learning-diagnostics`, `education-learning-science`, `education-materials-review`, `education-orchestrator` |
| `writing-and-career` | `ai-detector`, `discussion-reply`, `editorial-writing`, `humanizer`, `linkedin-featured-proof`, `linkedin-profile-optimizer`, `write-cover-letter` |
| `project-tools` | `audit-memory`, `business-viability-assessment`, `compare-skill-models`, `council`, `create-memory`, `end-of-task-report`, `flow-timing`, `ingest-memory`, `update-memory`, `wrap-agent-skill` |

## Install or upgrade

For a fresh Codex install, run `codex plugin marketplace add ValentinNikolaev/agent-skills --ref master`. For Claude Code, run `claude plugin marketplace add ValentinNikolaev/agent-skills@master`. An extracted release archive can also be added by absolute directory path in the corresponding client.

For existing Git-backed installations, refresh the marketplace with `codex plugin marketplace upgrade valentin-agent-plugins` or `claude plugin marketplace update valentin-agent-plugins`. Update the existing review plugin with `codex plugin add agent-plugins@valentin-agent-plugins` or `claude plugin update agent-plugins@valentin-agent-plugins`. Install each additional owner your projects call. For example:

```sh
codex plugin add architecture@valentin-agent-plugins
claude plugin install architecture@valentin-agent-plugins
```

To preserve the full v37 inventory, run the matching command for each of the six new owners. For a fresh install use the same commands for all seven, including `agent-plugins`. Reload plugins in Claude Code or start a fresh Codex session after changing the profile.

## Session update notices

Starting with v42, each installed plugin checks for a newer stable GitHub release at the start of a fresh session. Upgrade an older installation once using the commands above to receive the hook. If you install from an extracted archive, download and register the newer archive when you want to upgrade. A notice includes the installed version, available version and release link. Applying an update is a separate action.

- **Codex CLI** starts the check in the background on the first turn. Its 60-second limit includes verifying plugin contents and starting the shell when several profiles open together. Codex delivers a notice at the next safe point in the conversation, which can be the next turn. Review the installed plugin's SessionStart hook in `/hooks`. Codex can request another review when a plugin changes. The hook uses `python3` on macOS and Linux and `python` on Windows.
- **Orca** uses the hook in the active Codex or Claude Code account. For Codex, approve it in the same profile. Terminal sessions use the provider's notice. In native chats the hook requests a desktop notification on Windows, macOS or Linux (via `notify-send`). On a headless, SSH or WSL host, or if the notification command fails, it asks the assistant to include the notice in its next reply. Desktop notification permissions and focus settings control whether a banner is visible.
- **Claude Code** shows the notice even when marketplace auto-update is off. The hook requires `python3` on PATH. Customers who want automatic installation can enable it under `/plugin` → **Marketplaces** → **valentin-agent-plugins** for a Git-backed install. After an update, use `/reload-plugins` or start a fresh session.

The check requires Python 3 and a client that supports plugin SessionStart hooks. It makes one anonymous request to the repository's public GitHub Releases API per active profile every six hours, with a 1.5-second network budget. On failure it retries at a subsequent startup after 15 minutes. All installed plugins share one small SQLite file under the profile's `cache/valentin-agent-plugins/` directory and show each newer version once. The request sends no project paths, prompts, account IDs or installed versions.

Set `VALENTIN_SKILLS_UPDATE_CHECK=0` in the environment of the client (or the Orca host) to disable the check before it accesses the network or cache. On restricted customer machines, GitHub's **Watch → Custom → Releases** subscription also works independently of the client.

## Roll back to v37.0.0

Record the currently enabled plugin IDs and any project-local scopes. In the affected profile, remove each enabled thematic plugin including review with `codex plugin remove ID@valentin-agent-plugins` or `claude plugin uninstall ID@valentin-agent-plugins`. Remove the marketplace registration with `codex plugin marketplace remove valentin-agent-plugins` or `claude plugin marketplace remove valentin-agent-plugins`.

Use a separate checkout pinned to the original release:

```sh
git clone --branch v37.0.0 --depth 1 https://github.com/ValentinNikolaev/agent-skills.git agent-skills-v37
```

Register its absolute directory path with `codex plugin marketplace add PATH` or `claude plugin marketplace add PATH`. Install `agent-plugins@valentin-agent-plugins` again. Restore v37 names in consuming workflows, reload, and confirm the 58 commands have prefix `agent-plugins:`, including `agent-plugins:review-arch`. Keep the pinned directory available while this registration is in use. To resume upgrades, remove the local registration and repeat the Git-backed install above.
