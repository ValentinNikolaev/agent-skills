# Dependencies, merge and rollout

In the plan and task record, give each dependent action an owner, prerequisite and observable evidence. Require only inputs it uses. Share the agreed interface so consumers can work with mocks in parallel. Pin integration checks to candidate revisions.

| Phase | Evidence to model |
|---|---|
| Implementation | Accepted contract or required upstream artifact. Mark independent work ready when its own inputs exist. |
| Merge | Required repo review and CI at the expected PR revisions, any prerequisite PRs, and boundary evidence when required by the task plan. Check whether merge itself triggers rollout. |
| Rollout | Required artifact or deployment revision, environment, compatibility for combinations that will coexist, and the feature enablement or migration conditions. Confirm the result on its target environment. |

Order merges and deployments to avoid incompatible combinations. For breaking API, data or schema changes follow the deprecation and migration workflow. Record coexisting consumers, rollback or forward recovery and retirement conditions.

Separate deployment from write enablement. If an old build can still save records, name a distinct integration check for the new write, an unrelated edit by the old or rollback build and a new read of that same record. Pin both builds and the data format. Compare the edited field and the value that must survive. Read-only evidence cannot clear this check. If old writers are excluded, record the evidence enforcing that exclusion.

For `ADMIN-142`, the agreed filter contract unblocks both implementations. The UI can merge independently if the control stays disabled without backend support. Enable it after verifying the expected backend SHA in the target environment and current integration success. Mark deployment pending for an older revision and unobserved for an unknown revision.

## Check one action

Run `python -I "<skill-dir>/scripts/check_task.py" delivery OBSERVATION.json` for one planned action. The input describes readiness for that action. It grants no permissions and performs no delivery operations.

| Field | Values |
|---|---|
| `phase` | `implementation`, `merge`, `rollout` |
| `prerequisites` | Object keyed by named requirements. States are `passed`, `pending`, `running`, `failed`, `blocked`, or `null` for unobserved evidence. Use an empty object only for an action with no prerequisites. |
| `requires_integration` | Explicit Boolean set according to the agreed plan for this action |
| `integration` | Current input and evidence observation from the integration check, when required |

A failed or blocked prerequisite, or a confirmed current integration failure, returns `blocked`. Pending, missing, or stale evidence returns `wait`. The action is `ready` when all prerequisites pass. Preserve separate merge and rollout observations, and report readiness and authorization separately.
