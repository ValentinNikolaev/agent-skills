# Task record and recovery

Maintain one record in the existing authorized task tracker or durable coordination state. Use an authorized persistent handoff note when the host can only carry links. Pick a stable task key from the tracker or assign one once in the origin. Use the repository's verified remote or provider ID as the key for its entry. A fork has its own identity. Host, branch, and paths are placement details. Read-only research needs no implementation task record, worktree, or session.

## Fields to keep

| Scope | Fields |
|---|---|
| Task | Stable ID or URL, originating repository and workspace, coordinator, outcome expected |
| Repository | Repository ID, scope, owner, host or environment, intended base SHA, branch when assigned |
| Placement | Worktree ID or exact path, session or dispatch ID, most recently observed head SHA |
| Progress | Status, next action, pending operation if any, blocker or evidence link when applicable |

Use the existing tracker format. For example, `ADMIN-142` can link origin `frontend / workspace-17` to a backend entry with owner, base SHA, and `pending: create worktree / backend / operation-23`. Leave unknown identifiers empty until observed. Record the current head separately from the original base.

## Reconcile a lost or interrupted request

1. Assign one coordinator to update the record. Before requesting placement or launch, persist the intended target and operation. Save the host's operation or retry ID as soon as it is available. If a single operation creates and launches, track both effects under that request.
2. Inspect the target host's worktree inventory, sessions and operation results. Confirm candidates by task, repository, host, worktree and branch or recorded base for a new detached checkout. An active session counts only once it is bound to the verified worktree. Treat ambiguity, unavailable inventory, or missing previously recorded work that may still exist as unknown. Preserve the observed state and identifiers before taking another action.
3. If a matching active session exists, coordinate with its owner. Before resuming an inactive session or starting a new one, confirm that no previous operation can still launch a session. Start a new session only when the matching worktree exists and the host confirms that there is no existing session to resume. Create a worktree only after verifying that neither a suitable checkout nor an operation that can create one exists.
4. For a known in-flight request, wait on or recover that same request. For an unknown outcome, query the host or use its documented replay with the same operation ID when supported. When none of those paths can establish the outcome, record the blocker and keep the existing checkout and uncommitted work available. Save the worktree and session receipts after verification, then clear the pending operation and record the next step.

## Check an observation

Optionally run `python -I "<skill-dir>/scripts/check_task.py" recovery OBSERVATION.json` before retrying. This helper evaluates a snapshot supplied by the coordinator. Use the host inventory or receipt to establish what happened, and the user's authorization and host permissions to decide what action is allowed.

| Field | Values |
|---|---|
| `worktree` | `matching`, `absent`, `unknown`, `conflict` |
| `session` | `active`, `resumable`, `absent`, `unknown`, `conflict` |
| `operation` | `settled` when no relevant request can still take effect, `pending`, `unknown` |

Use `absent` only after a reliable search of the correct host. For example, `{"worktree":"matching","session":"unknown","operation":"unknown"}` returns `inspect`. After the host confirms the operation ended and the session is absent, the same worktree returns `launch`. An active session returns `reuse` without authorizing another launch. Collect read-only information directly, with no placement or launch decision.
