# Dependencies, merge and rollout

Use the existing implementation plan and task record. For each action that can wait on another repository, record its owner, prerequisite and observable completion evidence. Add dependencies only where the result will actually be used. Hand off the agreed interface so an independent consumer can work on a mock while a producer implements it. Pin integration prerequisites to the candidate revisions.

| Phase | Evidence to model |
|---|---|
| Implementation | Accepted contract or required upstream artifact. Mark independent work ready when its own inputs exist. |
| Merge | Required repo review and CI at the expected PR revisions, any prerequisite PRs, and boundary evidence when required by the task plan. Check whether merge itself triggers rollout. |
| Rollout | Required artifact or deployment revision, environment, compatibility for combinations that will coexist, and the feature enablement or migration conditions. Confirm the result on its target environment. |

Derive the order from compatibility and the project's delivery process. A compatible change may allow independent PRs, with enablement waiting for the producer to be deployed and verified. For a breaking API, data, or schema change, use the existing deprecation and migration workflow. Record which old and new consumers must coexist, how rollback or forward recovery works, and when obsolete behavior can be retired. Record an explicit order when deployment or merge would otherwise leave a broken combination.

For `ADMIN-142`, the accepted filter contract makes frontend and backend implementation ready. If the UI safely keeps the new control disabled when the backend capability is absent, its PR can follow its own merge prerequisites. Enabling the filter additionally waits for deployment of the expected backend and a current successful integration check. Name the deployment prerequisite with the target environment and expected SHA. Mark it pending when the target still serves an older revision, or unobserved when the deployed revision cannot be determined.

## Check one action

Run `python -I "<skill-dir>/scripts/check_task.py" delivery OBSERVATION.json` for one planned action. The input describes readiness for that action. It grants no permissions and performs no delivery operations.

| Field | Values |
|---|---|
| `phase` | `implementation`, `merge`, `rollout` |
| `prerequisites` | Object keyed by named requirements. States are `passed`, `pending`, `running`, `failed`, `blocked`, or `null` for unobserved evidence. Use an empty object only for an action with no prerequisites. |
| `requires_integration` | Explicit Boolean set according to the agreed plan for this action |
| `integration` | Current input and evidence observation from the integration check, when required |

A failed or blocked prerequisite, or a confirmed current integration failure, returns `blocked`. Pending, missing, or stale evidence returns `wait`. The action is `ready` when all prerequisites pass. Preserve separate merge and rollout observations, and report readiness and authorization separately.
