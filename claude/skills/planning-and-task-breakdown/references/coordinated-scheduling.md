# Coordinated scheduling

Use this policy only when the caller authorised multiple tasks and the controller can retain their continuations. For each task, save a continuation outside its repository before switching: ID and start order, authority and completion condition, pinned target and revision (including run attempt where relevant), status, last action and result, and exact evidence needed to resume. Reload it after interruption. A missing or unreadable continuation blocks switching; never infer authority from a provider response. A plugin handling one task works independently without this planning skill.

| Current state | Rule | Controller decision |
|---|---|---|
| Running | STAY | Continue the current task. |
| Waiting on CI, reviewer, or another external event; continuation saved | OLDEST_READY | Release capacity and start the earliest-started authorised ready task that fits existing capacity. A wait alone creates no agent or new task. Recheck the waiting task at bounded intervals or on its recorded event. |
| Waiting; continuation unavailable or coordinator capability missing | STAY | Keep the current task's standalone wait and completion behavior. Report the missing handoff support; do not silently abandon it. |
| Multiple tasks ready after either completion order or an interruption | OLDEST_READY | Resume the earliest-started task first. Preserve a later task's continuation before pausing it. A newer task finishing first never erases an earlier one. |
| Completion evidence verified for a task | CLOSE_ONE | Mark only that task done; keep every other continuation until its own completion condition is met. |

A waiting skill returns its task ID, pinned target and revision, last action, and exact resume evidence. The controller records that handoff and chooses the next task. Without coordinator support, each plugin follows its own requested completion condition.
