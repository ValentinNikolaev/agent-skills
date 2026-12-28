---
name: cross-repo-development
description: Coordinate, resume, verify or deliver an implementation task across Git repositories, with a dedicated worktree and agent session per edited repository. Skip for standalone read-only research and ordinary single-repository work.
---

# Cross-Repository Development

Use the existing task plan and tracker or orchestration state. Keep one task identity across repositories. The coordinator owns placement, handoffs, and cross-repository verification. Use the [task record and recovery procedure](references/task-record.md) to coordinate implementation. Read [host adapters](references/host-adapters.md) for the active environment.

## Detect and place the work

When asked to plan and then implement, use `planning-and-task-breakdown` for the requested plan. Send the user the plan before the first edit, including edits by a collaborator. Map each repository to its change and verification step. Show one example from the producer and the corresponding consumer behavior. For a shared interface, agree on the producer and consumer behavior from the requirements, including how to distinguish omitted values from explicit defaults. State the dependency order and how to check both revisions together. Resolve material conflicts before editing. Continue with authorized implementation once the contract is clear.

1. Research dependencies in authorized read-only sources. When read access to an existing checkout is available, record the ref being inspected and use that checkout. If all required changes fit the originating repository, continue there. If another repository needs edits, identify its deliverable and why it belongs there. A plan-only request stops at describing placement and dependencies.
2. Resolve the target by repository identity and execution host. Use the host's registered project when it has a registry. Verify the repository root or remote and the intended starting ref. Resolve ambiguity before provisioning. When the target is missing, use the authorized project registration or checkout flow and verify the resulting identity. Record [delivery prerequisites](references/delivery.md) so ready work can proceed and dependent work can wait for its inputs.
3. Before editing, look up the task and target repository in the task record and host state. Reuse a dedicated worktree that matches the task, repository, host and intended branch. Establish one owner for editing that worktree. Preserve unrelated and uncommitted changes. If no suitable worktree exists, create one in the target project from its intended base, outside the originating worktree.
4. Link the worktree to the shared task and originating workspace using the native tracker when supported. Save the placement and pending operation before requesting creation or launch. Record the verified worktree and session identifiers when they become available.

## Hand off and verify

1. Start or resume the responsible agent in the target worktree through the authorized host surface. Give it the task link, target scope, dependencies or interface contract, and acceptance checks. Verify the launch receipt or active session. In that session, confirm its Git top-level path, expected branch or detached base, and terminal working directory before edits. Apply the target repository's instructions, including its required runtime and test commands. Make all target edits from that worktree.
2. If provisioning or launch is interrupted, reconcile the task record with the host's worktrees, sessions and pending operations before retrying. Resume or coordinate with an existing owner. Launch only after confirming the worktree exists, no prior operation can still launch a session, and no active or resumable session exists. If placement or recovery is blocked, record the missing evidence and continue independent work.
3. Record each repository's head SHA, verification results, and PR when one exists. Check [integration evidence](references/integration.md) at the actual boundary against the exact revisions, contract and environment. If any input changes, repeat the affected integration check. Verify merge and rollout prerequisites separately when those actions are in scope. Keep the worktree and session available while work remains active. Report the task link, workspace and session references, results, and blockers.

## Activation checks

- An Admin UI feature needs an API change. Use the existing frontend workspace and a dedicated backend worktree and session under the same task. Record the API contract and check the frontend against the backend revision.
- The frontend only needs to check whether the existing API accepts a field. Read the backend at a known ref. Provision zero worktrees and zero implementation sessions.
- A retry finds the backend worktree and an active session for the same task. Resume or coordinate with that session before launching any replacement.
- A request to review a completed diff follows the review workflow. A single-repository change follows its existing implementation flow.
