---
name: planning-and-task-breakdown
description: Create ordered implementation plans and coordinate which authorised task resumes after a wait. Use for planning or multi-task scheduling; not reviewing an existing plan.
---

# Planning and Task Breakdown

Turn an established goal or specification into executable steps. Adapted from Addy Osmani's `planning-and-task-breakdown` workflow; see the bundled license and repository third-party notice.

## Route precisely

- Use when the user asks for a plan, task breakdown, execution order, or handoff for work not yet implemented. Also load its Coordinated scheduling policy when a controller already has multiple authorised tasks and must choose which one to resume; that use does not call for a new plan.
- Use `plan-review` to assess an existing plan without rewriting it, `review-spec` to assess requirements, and `code-review` for a completed diff.
- Do not expand a trivial one-step change into a multi-phase plan. Do not implement merely because the plan is complete.

## Build the plan

1. Read repository instructions, the requested outcome, authoritative requirements, current code boundaries, and available verification commands. Identify missing input that materially changes the approach; otherwise state a bounded assumption.
2. List independently observable deliverables. Map each explicit requirement to a step, including migration, data handling, interface compatibility, and recovery only where applicable.
3. Order steps by real dependencies. Prefer small vertical slices that leave a useful checkable state. Name parallel work only when interfaces and ownership are clear enough to avoid conflicting edits. When coordinating execution across authorised tasks, apply the scheduling policy below. A plan alone does not start work or grant authority for another task.
4. For each step, state its output, prerequisites, affected area, acceptance evidence, and the test or inspection that would expose failure. Avoid invented file paths and commands; verify named targets in the repository.
5. Place a checkpoint after a material integration boundary. Include rollback or recovery when a step can cause externally visible or irreversible effects.

When steps require edits in multiple Git repositories, name each repository, its expected checkout and owner, and the order for verifying their shared contract. During implementation, apply `cross-repo-development` when the work expands to another repository.

## Coordinated scheduling

Use this policy only when the caller authorised multiple tasks and the controller can retain their continuations. For each task, save a continuation outside its repository before switching: ID and start order, authority and completion condition, pinned target and revision (including run attempt where relevant), status, last action and result, and exact evidence needed to resume. Reload it after interruption. A missing or unreadable continuation blocks switching; never infer authority from a provider response. A plugin handling one task works independently without this planning skill.

| Current state | Rule | Controller decision |
|---|---|---|
| Running | STAY | Continue the current task. |
| Waiting on CI, reviewer, or another external event; continuation saved | OLDEST_READY | Release capacity and start the earliest-started authorised ready task that fits existing capacity. A wait alone creates no agent or new task. Recheck the waiting task at bounded intervals or on its recorded event. |
| Waiting; continuation unavailable or coordinator capability missing | STAY | Keep the current task's standalone wait and completion behavior. Report the missing handoff support; do not silently abandon it. |
| Multiple tasks ready after either completion order or an interruption | OLDEST_READY | Resume the earliest-started task first. Preserve a later task's continuation before pausing it. A newer task finishing first never erases an earlier one. |
| Completion evidence verified for a task | CLOSE_ONE | Mark only that task done; keep every other continuation until its own completion condition is met. |

A waiting skill returns its task ID, pinned target and revision, last action, and exact resume evidence. The controller records that handoff and chooses the next task. Without coordinator support, each plugin follows its own requested completion condition.

## Report

Return the goal and sources, assumptions, ordered steps with dependencies and acceptance checks, risks or decisions that affect execution, and the first executable step. Show a compact requirement-to-step map when requirements are numerous. Respond in chat unless the user requested a plan file. A plan is not evidence that code has been implemented or tested.
