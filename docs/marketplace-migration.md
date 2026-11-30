# Upgrade from v37 or install the thematic marketplace

The marketplace name is `valentin-agent-plugins`. Starting with v38 the existing plugin installs nine review and verification skills. Its review command stays `agent-plugins:code-review`. The other 49 commands require the plugin in the table. Use `plugin:skill` for a qualified call. For example, replace `agent-plugins:review-arch` with `architecture:review-arch`.

| Install this plugin | Use these skills |
| --- | --- |
| `agent-plugins` | `code-review`, `fix-pr`, `monitor-ci`, `plan-review`, `prove-checks`, `review-retrospective`, `review-spec`, `verify-impl`, `vet-dependency` |
| `architecture` | `api-and-interface-design`, `planning-and-task-breakdown`, `review-arch`, `write-adr`, `write-spec` |
| `development` | `claude-api`, `clean-code-comments`, `code-simplification`, `console-ux-design`, `debugging-and-error-recovery`, `deprecation-and-migration`, `fastapi-development`, `go-benchmark`, `go-security-audit`, `php-modernization`, `test-driven-development`, `typescript-type-design`, `uv-project-workflow`, `zod` |
| `docs-and-pages` | `audit-docs`, `github-pages-audit`, `github-pages-content`, `github-pages-create`, `github-pages-design`, `github-pages-improve` |
| `education` | `education-adaptive-tutoring`, `education-assessment-design`, `education-curriculum-analysis`, `education-exam-preparation`, `education-instructional-design`, `education-learning-analytics`, `education-learning-diagnostics`, `education-learning-science`, `education-materials-review`, `education-orchestrator` |
| `writing-and-career` | `ai-detector`, `discussion-reply`, `editorial-writing`, `humanizer`, `linkedin-featured-proof`, `linkedin-profile-optimizer`, `write-cover-letter` |
| `project-tools` | `audit-memory`, `business-viability-assessment`, `council`, `create-memory`, `ingest-memory`, `update-memory`, `wrap-agent-skill` |

## Install or upgrade

For a fresh Codex install, run `codex plugin marketplace add ValentinNikolaev/agent-skills --ref master`. For Claude Code, run `claude plugin marketplace add ValentinNikolaev/agent-skills@master`. An extracted release archive can also be added by absolute directory path in the corresponding client.

For existing Git-backed installations, refresh the marketplace with `codex plugin marketplace upgrade valentin-agent-plugins` or `claude plugin marketplace update valentin-agent-plugins`. Update the existing review plugin with `codex plugin add agent-plugins@valentin-agent-plugins` or `claude plugin update agent-plugins@valentin-agent-plugins`. Install each additional owner your projects call. For example:

```sh
codex plugin add architecture@valentin-agent-plugins
claude plugin install architecture@valentin-agent-plugins
```

To preserve the full v37 inventory, run the matching command for each of the six new owners. For a fresh install use the same commands for all seven, including `agent-plugins`. Reload plugins in Claude Code or start a fresh Codex session after changing the profile.

## Roll back to v37.0.0

Record the currently enabled plugin IDs and any project-local scopes. In the affected profile, remove each enabled thematic plugin including review with `codex plugin remove ID@valentin-agent-plugins` or `claude plugin uninstall ID@valentin-agent-plugins`. Remove the marketplace registration with `codex plugin marketplace remove valentin-agent-plugins` or `claude plugin marketplace remove valentin-agent-plugins`.

Use a separate checkout pinned to the original release:

```sh
git clone --branch v37.0.0 --depth 1 https://github.com/ValentinNikolaev/agent-skills.git agent-skills-v37
```

Register its absolute directory path with `codex plugin marketplace add PATH` or `claude plugin marketplace add PATH`. Install `agent-plugins@valentin-agent-plugins` again. Restore v37 names in consuming workflows, reload, and confirm the 58 commands have prefix `agent-plugins:`, including `agent-plugins:review-arch`. Keep the pinned directory available while this registration is in use. To resume upgrades, remove the local registration and repeat the Git-backed install above.
