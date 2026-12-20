---
name: fix-pr
description: Triage existing GitHub PR comments and apply valid minimal fixes; not for a fresh code review.
---

# Fix Pull Request Feedback

Inspect all review feedback, preserve non-actionable items in the report, apply the smallest correct fixes, and verify the result. This workflow may edit files but must not create unrequested external or Git state changes.

## Route exclusively

- Use this skill only when the user asks to address feedback already attached to a GitHub pull request.
- Use `code-review` for a fresh read-only review of code or a pull-request diff.
- If the user supplies a local review report rather than GitHub feedback, use ordinary implementation workflow for the requested findings. Clarify only when the intended selection is ambiguous.

## Protect local and external state

1. Parse and confirm the PR owner, repository, number, and local repository identity.
2. Record the starting branch, `HEAD`, `git status --short`, and the existing diff before editing.
3. Preserve unrelated changes. Continue around non-overlapping work or use an isolated checkout when needed; do not stash, reset, clean, overwrite, or include another task's changes. Ask only when overlapping edits cannot be safely isolated.
4. Use the host's checkout or worktree mechanism to reach the verified PR head within the authorized task. Honor existing session authorization and report the selected location; do not switch an actively used checkout underneath another session.
5. Commit, stage, or push only within the user's delivery request or standing authorization. Resolve threads, submit reviews, or post comments only when those external actions are explicitly authorized.
6. Use read-only GitHub queries. Do not accept arbitrary API methods, GraphQL documents, or mutation input.

Accept PR references as a canonical pull-request URL, a URL ending in `/files`, `/commits`, or `/checks`, or `owner/repo#number`. Strip query parameters and trailing view paths. Stop with accepted formats when parsing fails.

## Fetch complete review data

Prefer the bundled `read_pr_review.py` when the GitHub CLI is authenticated. Resolve `<skill-dir>` to the directory containing this `SKILL.md`, then run `python -I "<skill-dir>/scripts/read_pr_review.py"`. It uses fixed read-only GraphQL queries, follows pagination for reviews, issue comments, review threads, and thread comments, and exposes no mutation option. A connected provider is acceptable only when it returns equivalent pagination and thread state.

Collect:

- PR URL, title, author, base/head branches, base/head OIDs, and review decision;
- reviews and their state;
- every inline thread with stable ID/URL, path, current and original lines, resolution, outdated state, authors, timestamps, and comments;
- every issue-level PR comment;
- pagination completeness and any provider limits.

If only flat comments are available, label resolution, outdated state, and thread identity as unknown. Never infer them.

## Verify the exact source revision

Compare local `git rev-parse HEAD` with the provider's `headRefOid` before editing.

- If they match, continue.
- If they differ, report both OIDs and fetch the exact PR head into a safe isolated checkout before editing. Follow the state-protection rules above; do not merge, rebase, or force-update unrelated work.
- Compare OIDs again and record the new baseline. If the exact head cannot be obtained safely, report the blocker rather than editing a stale approximation.

## Classify every item

Process current code and the full thread conversation before assigning a disposition. Use stable IDs `PRF-001`, `PRF-002`, and so on.

Priority:

- `P0`: immediate safety, security, or irreversible-loss issue.
- `P1`: blocking correctness or requested-change item.
- `P2`: material but non-blocking improvement.
- `P3`: optional cleanup.
- `none`: no code change is requested.

Disposition:

- `open`: concrete, still-unsatisfied request with a current target;
- `already-addressed`: current PR head satisfies the request even though the thread is unresolved;
- `resolved`: provider marks the thread resolved;
- `question`: human response or clarification is required;
- `skipped`: praise, author-only discussion, non-requesting bot summary, or outdated item with no current target;
- `blocked`: actionable intent exists but the target, expected behavior, or authorization is insufficient.

Do not treat a bot summary as a human request. For a multi-comment thread, interpret the latest reviewer position together with later author replies and current code; do not mechanically select one comment while ignoring resolution context.

For outdated threads, locate the referenced symbol or behavior and confirm that the acceptance condition still applies. File or text-pattern existence alone is insufficient.

When a comment depends on a claim about a library, framework, or API, verify that claim against the project's pinned version and an authoritative source such as the installed package, official documentation, or source code. Record conflicting or unavailable evidence as a question; reviewer confidence is not evidence. Do not require one documentation provider or create a tracker item merely to dispose of a comment.

## Report before editing

Present a compact inventory before changes:

```text
ID | Priority | Disposition | Thread/comment URL | Reviewer | Timestamp | Path:line | Request | Planned target
```

Include all non-actionable items. Pause only when an `open` item requires a broad redesign or any item is `question` or `blocked` in a way that materially changes implementation.

## Apply minimal, correct fixes

For every `open` item:

1. Read the target file, surrounding implementation, tests, and path-scoped instructions.
2. Restate the reviewer's acceptance condition.
3. Check whether current code already satisfies it; if so, change the disposition to `already-addressed`.
4. Treat a GitHub suggestion block as proposed text, not authoritative code. Verify its semantics, contracts, imports, security, error behavior, style rules, and test impact before applying it.
5. If the original range moved, locate the current code by symbol and behavior. Stop when identity is uncertain.
6. Implement the smallest change that meets the acceptance condition.
7. Add or adjust tests when behavior changes or the feedback exposes a missing case.

Do not expand feedback into unrelated cleanup or speculative refactoring.

For generated targets, edit the authoritative source when identifiable and authorized, then run the documented generator. Do not hand-edit generated output. For renamed files, use read-only history to prove the new location. For deleted targets, use `blocked` unless the reviewer clearly described a surviving behavior.

## Verify portably

Inspect repository instructions and manifests, then run the narrowest available checks for changed files using the host's normal command capability:

1. required generation;
2. formatter or format check;
3. lint or static analysis;
4. compile or build;
5. focused tests;
6. broader tests when the change warrants them. When a fix changes a shared predicate, safety rule or default that tests may pin, run the project's full CI test command, not only the touched packages, and `git grep` the tests for literals that fix the old behavior.

Use documented commands first. Request any command permission the host requires; do not weaken or skip a check silently because a platform-specific allowlist is absent. Separate edit-caused failures from pre-existing, environment, or provider failures. When a coordinator owns multiple tasks and can apply `planning-and-task-breakdown`'s Coordinated scheduling policy, return the waiting PR identity, current head, last action and evidence needed to resume; the coordinator chooses the next task. Without that policy or coordinator capability, keep following the requested PR through the agreed completion condition. Waiting alone never calls for another agent.

After the last edit and verification command, read the checkout's current diff and status again. If a checkout tool returned these together before editing, call it again for the final state. Compare the two snapshots so the report identifies the verified local changes and accounts for any pre-existing work.

## Final report

Return:

- PR identity, title, exact reviewed head OID, and current local branch/OID;
- each stable `PRF-*` item with priority, final disposition, source URL, reviewer, timestamp, request summary, and resulting file context;
- fixes applied and tests changed;
- unresolved questions, blocked items, generated targets, and provider limits;
- verification commands and results;
- final working-tree state and actions still requiring human authorization.

Do not claim that a thread is resolved merely because code changed. Only GitHub thread state or an explicitly authorized resolution action can establish that.
