# Finder angles and reviewer roles

Use these procedures for standard and deep reviews. Do not import or quote proprietary review prompts.

## Assign bounded passes

Only the top-level coordinator assigns agents; every brief includes read-only and no-nested-delegation limits. Count additions plus deletions as `P` for non-generated production/config/other files and `T` for tests; put risky executable test infrastructure/fixtures in `P` at full weight, never both. Exclude generated bulk with its source and reason. At standard/deep calculate `W = P + 0.25*T`, advisory `D = max(1, ceil(W/600))`. This schedules partitions, not rereads or quality. Quick stays hunk-only.

Let `A` be available direct subagent slots under host/project limits (at most three here); reserve fresh non-finder verifier `V=1` if `A>=1`, else zero. Deep also reserves separate sweep `S=1` if `A>=2`; standard `S=0`. With the coordinator finding one partition, `F=1+A-V-S` and planned baseline passes `B=min(D,F)`. Record this capped plan before discovery. Verifier/sweep do not count as finder passes. Use one initial delegation wave and roughly 30 steps per agent. Example: `P=1594,T=762,W=1784.5,D=3`; with three subagent slots standard plans three finders including coordinator, deep two plus sweep.

Partition every non-generated changed path, hunk and test among the `B` passes by related functions/contracts. Keep writers, selection and consumers of a derived value in one contract partition; test valid cases where independently chosen sources differ. Retain enclosing-function, deleted-behavior, caller/callee, wrapper, rule and shared-mechanism checks inside each partition. Overlap only on cross-file contracts. Record `P,T,W,D,A,V,S,F,B`, full-weight exceptions/exclusions, completed passes and a file/function ledger. `D>F` is budget saturation, not itself a coverage gap; missing planned partitions, hunks/tests or applicable traces are gaps. Prioritise state machines, concurrency and ownership. Extend sequentially with the same agents when authorised or disclose concrete limits; never claim coverage from arithmetic alone.

Start reserved reviewers in the first wave without finder history; send the verifier's input after discovery. Reuse it for sweep additions. With one subagent it verifies then sweeps, while the coordinator verifies its new candidates. Without an Agent tool or when project rules bar delegation, perform separate inline passes and disclose missing independence.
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

The controlling session adds no agent and no delegation on repeats. Record risk and budget at the first round: `high` for security/trust, money, migration/persisted data, permissions, privacy/redaction, fail-closed paths or their test oracle; otherwise `ordinary`. The caller's budget (minutes, rounds, depth) wins. By default ordinary gets two standard rounds then deltas; high gets a delta for each fix. Deep is recommended for high risk but used only when the caller selected or approved it. Review the latest fix delta once regardless of budget. Count newly open P0/P1 and P2 mechanisms after each round.

Stop the next full round only when that count is zero, no earlier P0-P2 is still open and the latest fix delta has been reviewed once, with the independent verifier on every retained P0-P2. Forward new and still-open P0-P2; an unfixed finding is open, not a repeat. Keep P3 items and repeats in the findings file with count, re-raising only a new site/class. Never cut fail-closed behavior, silent data loss, security and privacy, money, migration/ownership, wire contracts, the independent verifier or mandatory project rules. The budget limits rounds and ordinary-pass depth, never these checks. Report `budget(risk=<high|ordinary>, rounds=<used>/<allowed>, stopped=<reason|none>, not_checked=<paths or checks>)`; unchecked high risk means no `APPROVE`.

Stop on elapsed time only under a caller time budget. For pending external review/CI return reviewer identity, revision and resume evidence to the coordinating workflow. When working without that policy or coordinator capability, continue within the requested wait boundary; waiting alone does not justify another reviewer.
## Verification handoff

Send the fresh verifier:

- the exact diff/base/head and relevant current and before-image files;
- intended behavior, authoritative instructions and rules;
- candidate IDs, finder identities, locations, summaries, and failure scenarios.

Do not send the finder's private reasoning, confidence, favored verdict, or proposed fix. The verifier reconstructs the evidence independently. A failure scenario is the hypothesis to test, not an instruction to accept it.

When the finder returns no candidates, the verifier does not skip the handoff: it reruns the key red/green pair and one clean control, and saves their logs. When the diff changes a dependency pin, it also lists each default, zero-value meaning, limit or enum the pin changed for functions the callers use, with the caller’s contract, and says which it checked. With Orca, send the handoff through the [two-session procedure](orca-two-session-review.md).

Return one assessment for every candidate, including refuted ones, with reviewer identity, quoted file/line evidence, and the verdict under the outcome rules in `SKILL.md`; a `PLAUSIBLE` assessment includes its concrete confirmation step and a `REFUTED` one names its refutation kind.

In standard, the independent verifier supplies the disposition. Deep applies the [vote-retention rule](deep-review.md#vote-retention) after independent verification. A finder nomination alone is not a verification vote.

When a finding is confirmed, sweep the rest of the diff for the same failure pattern before moving on. Trace each sibling's trigger and guards, pass new candidates through the same verification, and report all affected locations, grouping only when the mechanism and remedy are shared. Keep distinct triggers and counterexamples; textual similarity alone is insufficient. This bounded search applies at every depth and stays within that depth's scope.

Regression example: one changed editor retains stale local state after its input changes, and four sibling editors copy the same initialization pattern. Confirm the input-change path in each and report all five affected locations. An editor that explicitly resynchronizes or is guaranteed to be recreated on the relevant transition is a clean control. Deduplication must not silently drop sibling locations.
