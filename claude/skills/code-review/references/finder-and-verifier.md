# Finder angles and reviewer roles

Use these procedures for standard and deep reviews. Do not import or quote proprietary review prompts.

## Assign bounded passes

Agent assignment belongs only to the top-level coordinator. Include the no-nested-delegation boundary and the main skill's read-only execution rule in every assignment.

Count additions plus deletions separately as `P` for production/configuration/other non-generated files and `T` for test-only files, using the repository's test conventions. Exclude generated bulk with its source and reason recorded. Count executable test infrastructure or fixtures at full weight in `P` when their complexity or risk warrants it, without also counting those lines in `T`. A test filename alone does not justify discounting production behavior.

For standard and deep, use weighted volume `W = P + 0.25 * T` and advisory demand `D = max(1, ceil(W / 600))`. This is a scheduling heuristic, not a required number of rereads or a quality measurement. Quick keeps its hunk-only scope and does not inherit this volume target.

Before assigning passes, set `A` to the direct subagent slots actually available under both the host and repository limits, capped at three here. Reserve `V = 1` fresh non-finder verifier when `A >= 1`, otherwise `V = 0`. In deep, also reserve `S = 1` separate sweep reviewer when `A >= 2`, otherwise `S = 0`; standard uses `S = 0`. With the coordinator performing one finder partition, finder capacity is `F = 1 + A - V - S`. Plan `B = min(D, F)` baseline finder passes and record this capped plan before discovery. A verifier or gap sweep does not count as a baseline finder pass. Respect one initial delegation wave and roughly 30 model steps per agent.

Partition all changed non-generated paths and hunks among those `B` passes by related functions/contracts, keeping tests with the behavior they exercise. Review every changed test despite its lower scheduling weight. Keep enclosing-function, removed-behavior, caller/callee, wrapper, repository-rule, and shared-mechanism checks within each applicable partition. Overlap only for cross-file contracts; rereading the same partition or invoking another agent alone is not another coverage pass.

When a changed builder or adapter selects a reference together with a derived value or destination, keep their writers, selection and consumer in one contract partition where available. Trace a valid case in which independently selected sources can differ and compare the combined output with the contract. Allow intentional differences that the contract supports.

Record `P`, `T`, exclusions/full-weight exceptions, `W`, advisory `D`, available/reserved roles, planned `B`, completed passes, and the file/function partition ledger. The report's required pass denominator is the capped plan `B`, not `D`. `D > F` is budget saturation, not an automatic coverage deficit. A missing planned partition, unread changed hunk/test, or omitted applicable trace is an actual deficit: name the affected paths and checks rather than treating a capped count as proof of coverage. Prioritize state machines, concurrency, and identity/ownership. If the partitions cannot be covered within the initial budget, make a bounded sequential extension with the same agents when authorized or disclose the concrete coverage limit; never mark uninspected work complete or start another delegation wave just to meet the volume estimate.

For example, `P = 1594`, `T = 762` gives `W = 1784.5` and `D = 3`. With three available subagent slots, standard reserves one verifier and plans three finder passes including the coordinator. Deep reserves a separate sweep reviewer too and plans two baseline finder passes plus its gap sweep. The raw 2356 changed lines do not set the pass count; the weighted demand and available roles do. Passing this arithmetic does not establish review recall or the correctness of any finding.

Start reserved reviewers in that initial wave without finder history; send their inputs when ready. Do not fork the finder's conversation into the fresh verifier. Reuse the same verifier for sweep additions instead of launching a second assessment team. With only one available subagent, it can verify then sweep, while the coordinator verifies its additions because it did not find them. Without an Agent tool, separate the passes inline and explicitly report that independent verification and an independent sweep were unavailable. If the host or a stricter repository rule prevents delegation, disclose that constraint rather than claiming independence.

## Finder ledger

Assign a stable CR ID as soon as a candidate has a nameable failure scenario; coordinate disjoint IDs before parallel finding. Record its location, category, summary, scenario (`inputs/state -> wrong output, crash, or observable contract violation`), finder identity, and any missing premise. Deduplication may link equivalent mechanisms without losing their distinct triggers.

Use these angles as procedures, not merely checklist labels:

1. **Hunks and enclosing functions.** Read the hunk and enclosing function, then trace normal and rare/error paths. Include defects in unchanged lines when the change re-exposes them or the change's stated repair should have fixed them. Name that connection; unrelated historical debt remains excluded. Cite the current failing line even when outside the hunk.
2. **Removed behavior.** For every deleted or replaced line, name the invariant, effect, or check it enforced and locate where the new code restores it. A mechanical or non-semantic removal can be recorded as such. Otherwise, no replacement means a candidate: a dropped guard, error path, validation, cleanup, or deleted test may expose a concrete failure or remove the only check of a required contract. Keep the before/after evidence for verification; absence alone does not prove a runtime defect.
3. **Cross-file contracts.** Find callers of each changed function and check new preconditions, changed return shapes, new errors, and ordering. Follow callees changed in the same diff and check the combined behavior, not just each isolated patch. When a shared predicate gains an exception based on view-local state such as selection or focus, enumerate its direct and indirect consumers, including published status or callbacks. Vary that state while keeping sibling targets fixed and check that availability changes only for the consumers the exception governs. When an existing call moves after side effects, re-check its callee's failure semantics under the new preconditions; best-effort logging acceptable before those effects may abandon committed work afterwards. Include callback and interface implementations where dispatch hides the direct call.
4. **Wrappers, decorators, caches, and adapters.** Enumerate methods callers use, verify that each is forwarded, and trace the receiver to the wrapped instance. A route back through a registry or global may recurse, choose a different instance, bypass state, or lose configuration. Name the affected call and wrong behavior; an intentional registry lookup with equivalent semantics is not a defect just because of its shape.
5. **Repository conventions.** Work through the coordinator's [source-qualified checklist](project-review-assets.md#apply-the-checklist) within your partition. Return a disposition per applicable ID, the exact rule quote and violating source line for each candidate, and its contract or maintenance consequence. Sweep sibling occurrences across the changed files after confirmation. A rule from a mismatched revision requires corroboration at the reviewed revision before a confirmed policy finding.
6. **Level of the fix.** Trace a special case added to shared infrastructure to the mechanism responsible for the failure. If fixing that mechanism would handle the affected paths while the special case leaves a concrete failure, record that scenario and the smallest mechanism-level correction. Do not turn this into unrelated architectural cleanup.

In the testing angle, trace each closed boundary set to independent contract literals using the [test/comment pass](project-review-assets.md#apply-the-checklist). Keep language and conditional checks, coverage mapping and negative controls active. A supported error, cold-cache, optional-field, or partial-retry path is not out of scope just because the happy path avoids it.

## Supervise repeat rounds

The controlling session supervises a repeat review (fix round, re-review, another pass on the same change) against a budget. It adds no agent and no delegation. At the first round record the risk class and the budget in `limits`. Risk is `high` when the diff touches security or trust boundaries, money, migrations or persisted data, permissions, privacy or redaction, a fail-closed path, or tests that serve as the oracle for these; otherwise `ordinary`. A caller's budget (minutes, rounds, depth) wins. Otherwise `ordinary` gets two rounds at `standard`, then deltas only; `high` gets a delta for every fix round, and `deep` is recommended for the first round but used only when the caller selected or approved it.

After each round count the new open P0/P1 (blockers) and P2 (warnings): findings whose failure mechanism is not in the earlier ledger.

- **Stop** the next full round when the count is 0, no earlier P0-P2 is still open and the latest fix delta has been reviewed once, with the independent verifier on every retained P0-P2. Review fixes change code, so that delta is always owed.
- **Forward** to the author only new P0-P2 and findings still open. A repeat is a finding whose mechanism the ledger already closed or declined; an unfixed finding is open, not a repeat. Keep P3 items and repeats in the findings file and report their count; do not re-raise them unless their class gained a new site.
- **Never cut** fail-closed behavior and silent data loss, security and privacy, money, migrations and ownership, the [contract pass](project-review-assets.md#contract-and-wire-changes), the independent verifier and the rules the project makes mandatory. These classes held the defects an external reviewer found after reviewers had finished. The budget bounds rounds and the depth of ordinary passes, never these checks.
- **Report** what the budget left undone in `limits` as `budget(risk=<high|ordinary>, rounds=<used>/<allowed>, stopped=<reason|none>, not_checked=<paths or checks>)`. A `high` class listed as not checked is a material unverified assumption: no `APPROVE`.

Stop on elapsed time alone only when the caller set that budget; otherwise report the unfinished work. When an external review or CI is pending, return its review identity, revision, last action and resume evidence to a coordinating workflow that can apply `planning-and-task-breakdown`'s Coordinated scheduling policy. That workflow owns task selection; without that policy or coordinator capability, continue the requested review within its wait boundary. Waiting alone does not justify another reviewer.

## Verification handoff

Send the fresh verifier:

- the exact diff/base/head and relevant current and before-image files;
- intended behavior, authoritative instructions and rules;
- candidate IDs, finder identities, locations, summaries, and failure scenarios.

Do not send the finder's private reasoning, confidence, favored verdict, or proposed fix. The verifier reconstructs the evidence independently. A failure scenario is the hypothesis to test, not an instruction to accept it.

When the finder returns no candidates, the verifier does not skip the handoff: it reruns the key red/green pair and one clean control, and saves their logs. When the diff changes a dependency pin, it also lists each default, zero-value meaning, limit or enum the pin changed for functions the callers use, with the caller’s contract, and says which it checked. With Orca, send the handoff through the [two-session procedure](orca-two-session-review.md).

Return one assessment for every candidate, including refuted ones, with reviewer identity, quoted file/line evidence, and the verdict under the outcome rules in `SKILL.md`; a `PLAUSIBLE` assessment includes its concrete confirmation step and a `REFUTED` one names its refutation kind.

In standard, the independent verifier supplies the disposition. In deep, one evidence-bearing non-`REFUTED` verification vote keeps the finding; do not use a majority vote or confidence threshold to erase it. If another reviewer provides conflicting refutation evidence, retain it as `PLAUSIBLE` showing both pieces of evidence and the resolution check; never suppress it silently. A bare finder nomination is not a verification vote.

When a finding is confirmed, sweep the rest of the diff for the same failure pattern before moving on. Trace each sibling's trigger and guards, pass new candidates through the same verification, and report all affected locations, grouping only when the mechanism and remedy are shared. Keep distinct triggers and counterexamples; textual similarity alone is insufficient. This bounded search applies at every depth and stays within that depth's scope.

Regression example: one changed editor retains stale local state after its input changes, and four sibling editors copy the same initialization pattern. Confirm the input-change path in each and report all five affected locations. An editor that explicitly resynchronizes or is guaranteed to be recreated on the relevant transition is a clean control. Deduplication must not silently drop sibling locations.

## Deep gap sweep

After verification, give the sweep reviewer the same diff/files/intent and the verified findings list, including refutations to avoid rediscovering settled candidates. Ask only for new defects, not a second verdict on the whole list. Inspect:

- moved or extracted logic that lost a guard or regex/allowlist anchor;
- a lock whose scope shrank while protected work moved outside it;
- predicates whose side effects alter later decisions or state;
- test setup/teardown that no longer restores the same resources, globals, or configuration;
- flipped configuration defaults and the supported paths that now use them.

Add at most eight distinct candidates, without padding. Route them through the same three-outcome verification by someone other than their finder; give that verifier their scenarios and source, not sweep reasoning. Merge by failure mechanism and retain original CR IDs. Stop after this sweep and verification; do not recursively sweep new findings.
