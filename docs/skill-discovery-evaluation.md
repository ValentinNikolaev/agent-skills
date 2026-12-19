# Native skill discovery evaluation

`scripts/evaluate_skill_discovery.py` is an opt-in, repository-only evaluator. Its default mode reads the current 617 activation fixtures and writes a deterministic plan without calling a model. Each fixture has a thematic skill, prompt, category and expected skill list. The minimal profile installs that theme's plugin; marketplace installs all seven; mixed adds two inert synthetic competitors. A missing expected skill in the minimal profile is reported as `missing-ownership`, separately from a host choosing an installed wrong skill.

```powershell
python scripts/evaluate_skill_discovery.py --output discovery-matrix.json
python -m unittest discover -s tests -p test_skill_discovery_evaluation.py -v
```

The first command currently produces 3,702 host/profile cells (617 × 3 × 2). The manifest contains the input hash, installed plugins and skills, expectation and ordering flag. For an explicitly ordered multi-skill fixture, add `"ordered": true` to that fixture; otherwise lists are compared without order. Positive, negative, incomplete and overlapping requests use the same grader. Empty expected and observed lists are `correct-abstention` only when invocation instrumentation is confirmed.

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

## Isolated Codex export and trace import

The Codex path uses a two-phase bundle. Export is offline and creates one case/profile/host cell without expected answers or credentials. The bundle contains `prompt.txt`, selected staged skills, a disposable Codex home, an identity manifest, and a copy of the runner as the native entry point:

```powershell
python scripts/evaluate_skill_discovery.py --export-bundle OUTSIDE_REPO/bundle --case admin-dashboard-design-analytical-overview --profile minimal --host codex --model FROZEN_MODEL --effort medium --host-version 'FROZEN_CODEX_VERSION'
```

Save the export identity separately before transfer. Move the bundle to an independently confined VM/container with no user files mounted. Provide only that host's credential through its process environment. Run `python evaluate_skill_discovery.py --execute-bundle .` from the bundle root there. The entry point checks the staged file hashes and exact host version, starts the native CLI with the staged home and prompt, and writes `trace.jsonl` and `receipt.json` outside its model workspace. It passes only the relevant host API key. The bundle carries no grading keys. The external isolation boundary is mandatory for Codex because its read-only sandbox alone does not confine reads. Do not execute the bundle on the ordinary desktop or in CI.

Return the bundle with its trace and receipt. Import on the controller checkout using the original fixture and a separate output path:

```powershell
python scripts/evaluate_skill_discovery.py --import-bundle RETURNED_BUNDLE --case admin-dashboard-design-analytical-overview --expected-identity ORIGINAL_EXPORT_IDENTITY --output RESULT.json
```

Import checks the exact bundle file set and hashes, prompt hash, case, profile, plugin and skill list, trace hash, identity, host, model, effort and exact host version. A trace without a separately validated calibration record stays `unverified` even if it contains a plausible skill event. After inspecting positive and negative native event traces from a harmless pilot, an independent reviewer may create a controller-side calibration JSON with `host`, `host_version`, `event_schema` (`codex-skill-invocation-v1` or `claude-skill-tool-v1`), `reviewer`, `control_trace_hashes` and a precise `evidence` reference. Pin its approved file digest outside the bundle and pass `--calibration FILE --calibration-sha256 DIGEST`. This record is a manual trust assertion: its fields and digest alone do not prove that the claimed controls ran. The calibration file must remain outside the bundle. This PR supplies no calibration record and makes no live routing claim. A complete stream with no invocation still needs host abstention instrumentation; an ordinary calibration record does not make silence a verified abstention.
