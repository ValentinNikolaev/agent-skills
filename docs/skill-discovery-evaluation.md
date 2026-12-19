# Native skill discovery evaluation

`scripts/evaluate_skill_discovery.py` is an opt-in, repository-only evaluator. Its default mode reads the 615 activation fixtures and writes a deterministic plan without calling a model. Each fixture has a thematic skill, prompt, category and expected skill list. The minimal profile installs that theme's plugin; marketplace installs all seven; mixed adds two inert synthetic competitors. A missing expected skill in the minimal profile is reported as `missing-ownership`, separately from a host choosing an installed wrong skill.

```powershell
python scripts/evaluate_skill_discovery.py --output discovery-matrix.json
python -m unittest discover -s tests -p test_skill_discovery_evaluation.py -v
```

The first command produces 3,690 host/profile cells (615 × 3 × 2). The manifest contains the input hash, installed plugins and skills, expectation and ordering flag. For an explicitly ordered multi-skill fixture, add `"ordered": true` to that fixture; otherwise lists are compared without order. Positive, negative, incomplete and overlapping requests use the same grader. Empty expected and observed lists are `correct-abstention` only when invocation instrumentation is confirmed.

## Frozen pilot matrix

These six IDs cover a direct trigger, indirect trigger, abstention, missing ownership in minimal, incomplete request and multi-skill overlap:

1. `admin-dashboard-design-analytical-overview`
2. `admin-dashboard-design-operational-queue`
3. `admin-dashboard-design-grafana`
4. `admin-dashboard-design-read-only-review`
5. `admin-dashboard-design-unknown-rate-baseline`
6. `cross-repo-development-plan-and-execute`

Use the six IDs with `--case` six times and `--repetitions 2` to preview 72 cells per revision. A matched baseline/candidate comparison is 144 sessions, and requires separate authorisation. Before any live run, freeze the two revisions, host versions, models and efforts, allowed tools, timeouts, token and spend limits. The runner caps one invocation at 72 sessions and does not retry failures. Its current CLI has no token or spend limit enforcement; operate it only inside a separately enforced budget.

Live execution additionally requires `--live --model MODEL --output PATH`. The current Claude path stages selected plugins in a temporary directory, excludes plugin hooks, and invokes Claude restricted with only Skill and Read tools. It passes a small environment allowlist with a temporary home and the host's API key when present. The prompt alone is sent to the host; expectations stay in the parent process and output file, outside the temporary model workspace. No repository or user configuration is copied. The temporary workspace is removed after each session. Each completed live cell is saved atomically before the next starts. Do not run live evaluation in CI.

The trace parser accepts Claude `Skill` tool calls and Codex `skill_invocation` events as structural positive evidence, never a natural-language claim. A complete stream with no confirmed invocation-capable signal is `unverified`; Codex JSONL and Claude's empty Skill trace have not yet been proven to expose such a signal. Codex live runs currently fail closed before host launch because its read-only sandbox does not establish read confinement around the temporary workspace. Host incompatibility, timeout and missing instrumentation also remain unverified. These are explicit limits of the current native CLI integration. A live calibration with harmless prompts and inspected host event streams, plus a confined Codex adapter, are needed before treating abstention or Codex routing results as verified. This calibration and the 144-session matched comparison were not run for this PR.

The action-authority harness in `tests/test_skill_action_authority.py` supplies a skill directly. It remains separate from this native discovery runner.
