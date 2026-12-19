# Behavioural evaluation contract

Use the [versioned baseline](https://github.com/ValentinNikolaev/agent-skills/tree/master/docs/experiments/behavioural-baseline) as the case and grading inventory for a release comparison. Pin the baseline commit, candidate skill revision, fixture hashes and grading rules before any model session. A link to `master` is an entry point, not an immutable trial identity.

Exercise three separate mechanisms:

1. **Action authority:** `tests/test_skill_action_authority.py` grades requested authority, fixture tool calls, final provider state and the final claim. Replay its saved positive and false-report controls without starting a model. A passing control establishes that the scorer rejects the injected contradiction; it is not evidence that a model obeyed the skill.
2. **Discovery:** `scripts/evaluate_skill_discovery.py` plans activation cases against minimal, marketplace and mixed installations. An exported bundle hides its grading key from the host. Import only a native trace with the original identity and approved instrumentation calibration. Missing invocation instrumentation is `unverified`; a planned case is not an observed selection. Live runs require explicit opt-in and a fixed budget.
3. **Route cost:** `scripts/route_cost.py` counts the complete declared reading route and separately records actual reads and telemetry. Word counts are not token estimates. Missing runtime input, output, cached input, elapsed time or completion data remain unknown. Include failed attempts in cost per completion.

Keep the manifest and sanitised result for each trial, including failed attempts, skipped controls and unevaluated cells. Include one clean or negative control for a behaviour change. Re-run the offline baseline replay before promotion. Package the skill in each standalone plugin layout and check references and helpers there, not only in the source checkout. Report the measured cells, failures, skips and missing cells separately. Never fill a missing model cell with an offline score or a historical answer from another revision.
