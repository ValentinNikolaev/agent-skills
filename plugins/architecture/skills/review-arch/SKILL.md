---
name: review-arch
description: Review system boundaries and architecture tradeoffs; not line-level code review.
---

# Architecture Review

Assess the architecture of a named system, subsystem, or design decision. Report structural risks grounded in the system's actual goals and constraints. Do not edit code or create a report file unless requested.

## Route precisely

- Use this skill when the question concerns system structure, ownership, dependency direction, integration topology, or quality tradeoffs.
- Use `review-spec` when a proposed specification or revision is the primary artifact and the question is whether its design is sound.
- Use `verify-impl` for requirement-by-requirement conformance of existing code to a spec.
- Use `code-review` for correctness of changed lines and ordinary pull-request readiness. A changed architecture may warrant both reviews when explicitly requested, with separate scopes.
- Use `plan-review` for an ordered implementation plan.

## Scope and economical inputs

Own system boundaries, responsibilities, data/lifecycle ownership, failure isolation, operator walkthroughs for screen-changing designs, and architecture alternatives. Not my scope: requirement-by-requirement coverage and acceptance testability (`review-spec`), implementation step ordering and step-by-step worst-case timing/capacity arithmetic (`plan-review`), or line-level defects (`code-review`). Use supplied requirements and calculations as constraints rather than repeating those reviews; identify needed evidence without starting extra reviewers automatically.

Without shared context, follow the ordinary procedure below. With `shared_context=PATH`, apply the [reuse checks](../../support/plan-review/references/review-cost-examples.md#reuse-shared-evidence) and, for snapshots, the [shared facts contract](../../support/review-retrospective/references/run-contract.md#optional-shared-facts) before reuse in every mode. Keep all required reads. Trace affected boundaries again before judging ownership, failure isolation and trade-offs.

Accept `light` (also `--mode light`) for a small plan or proposal confined to one repository with no concurrency or storage changes, when the question concerns architecture; an ordered implementation-plan review still routes to `plan-review`. Reuse its research section and shared context without re-deriving established facts. Inspect only doubtful or missing material evidence and the affected boundary. If eligibility cannot be established, use the normal review and state why. Report at most five findings, most severe first, keeping the existing scenario, impact, correction, and verdict fields. Disclose any omitted count and base the verdict on all discovered issues and limits; never hide a critical risk behind the cap or start a broader review automatically.

This skill never selects or switches models; see [before/after scope and cost examples](references/review-cost-examples.md) when using these inputs or selecting a model tier.

## Build a bounded model

Capture the run record as the [run contract](../../support/review-retrospective/references/run-contract.md#capture-records)
describes, retaining the original design/input revision, report identity,
model/mode, scope, and limits in the requested report or inline handoff.

1. Name the system boundary, users, purpose, scale, deployment environment, and known quality priorities. Source these from the request and directly relevant documents; mark unknowns instead of assuming enterprise-scale needs.
2. Read applicable repository instructions and relevant architecture decisions. Reuse supplied shared context and research as above; inspect representative implementation paths only for missing or doubtful boundary facts. Follow data and control across the boundaries under review without repeating established source reads.
3. List the major decisions actually present: component responsibilities, data ownership, communication, persistence, failure isolation, deployment, and operational ownership. Record explicit deferrals.
4. Stress each material quality goal with a realistic scenario. Start with the supplied sequence. Label additional events as assumptions and keep them separate from the observed failure.

When behavior-defining data lives outside the repository (prompts, knowledge-base/rule rows, feature flags, remote config), record the source and capture time of any snapshot used as evidence and compare it with edits mentioned in the issue/PR discussion. A snapshot older than a known edit is a verification limit, not evidence of current content. Name the fresh read needed to confirm it; unknown capture time or edit chronology also limits verification.

## Evaluate decisions

For each consequential decision, assess:

- whether it serves the stated business and user goals;
- which quality attribute it improves and what it costs elsewhere;
- whether component boundaries and dependency direction preserve clear ownership;
- whether data consistency, failure recovery, security boundaries, and observability are credible for the scenario;
- whether a simpler architecture meets the same constraints;
- whether an apparent anti-pattern has a concrete failure mode here rather than merely matching a label.

Ground each finding in a file, diagram, decision record, requirement, or observed runtime behavior. Trace the consequence through a plausible scenario and check for mitigations. Do not infer operational needs solely from a methodology or demand every quality attribute be maximized. If a key priority is unknown, present the conditional alternatives and the decision needed.

Before assigning severity, name the guarantee at risk and trace the step that breaks it. For an unstated contract or unknown outcome, keep the supported finding and turn the rest into an open question. Report a reachable risk with its trigger even if it has not occurred.

For a suspected lost update, trace one field through the last read, the value sent, the stored value just before the write and the result. If one writer saves B and another reads B, sending back the same value preserves B unless a later edit intervenes. If the second writer read A before B was saved, accepting that stale value can erase B. Look for a version check or merge that prevents the overwrite. A full payload alone cannot establish a lost update.

## Walk operator scenarios for screen changes

When the reviewed design or a supplied plan adds or changes screens, walk the operator scenarios in every mode, including light, following the [operator walkthrough procedure](../../support/plan-review/references/operator-walkthrough.md). Preserve all scenario rows under a finding display cap. Also trace ownership of validation, errors, and recovery across the UI/service boundary. A spec-prescribed dead end remains a concern; identify the affected decision without turning this into a line-level code review or redesigning unrelated components. A design that leaves neither UI nor service responsible for explaining a failure needs correction even if each component follows its local contract.

Track persisted values, the pending draft, and visible feedback separately. A refresh can drop edits after an atomic rejection while the server's guarantee still holds. Trace the retry payload without assuming the retry succeeds.

## Several changes, when requested

Use this section only when the request names more than one change. Pin each revision and the common base before comparing them.

- Trace state, gates, and files touched by more than one change. A clean textual merge does not prove semantic independence: identify whether one change pre-empts, reorders, or widens another's path.
- When cheap, build and test an isolated scratch merge of the set, preserving active checkouts. Report the revisions, merge order, and observed checks as evidence; conflicts or an unbuilt/untested combination are verification limits.
- Assess deploy order, mixed-version rollout, and rollback: persisted state one version writes and another misreads, and session values that remain after a revert.
- Rank deployment safety by reversibility and blast radius, including newly reachable irreversible effects such as payments or deletions, guards that exist only in runtime-editable data, unmeasured volume impact, and test coverage of the risky path. Return the ranking with one paragraph per change explaining its relative risk, deployment/rollback conditions, and evidence limits; leave unsupported comparisons conditional.

## Capacity and lifecycle evidence

Check who owns scarce resources, releases them, isolates failures, and supplies evidence for capacity and deadline guarantees. Detect structural hazards such as workers holding a pool slot while requiring another from the exhausted pool before release. Leave ordered numeric timing/capacity derivations to `plan-review` and reuse its supplied results; do not repeat them. If an essential guarantee lacks evidence, identify the missing bound or analysis and leave that guarantee unverified. A supplied calculation's confirmed contradiction or a reachable structural deadlock is a critical risk with `CONCERNS`, blocking the affected architecture decision until corrected.

## Go lifecycle, when applicable

For Go systems, trace ownership of background goroutines, shared state, connections, and shutdown across package boundaries. Check whether fan-out, queued work, retries, and partial failures remain bounded under the stated load. Judge flat packages, `internal/`, architectural layers, and DI containers by their observed dependency/lifecycle cost; none is a defect by name. Reuse the same scenario-based evidence standard instead of requiring a particular Go architecture.

Selected Go lifecycle considerations adapt [Samber's design-pattern guidance](https://github.com/samber/cc-skills-golang/blob/8e899e20ff0cd4dc524af3993e4c62d8ee8c5717/skills/golang-design-patterns/SKILL.md), under the bundled `LICENSE.samber-cc-skills-golang`.

## Report

Return the reviewed boundary and evidence, then a verdict of `SOUND`, `CONCERNS`, or `BLOCKED`. `BLOCKED` means essential context is unavailable. Group evidence-backed findings as critical risks, significant concerns, and observations; give each a stable ID (`ARCH-001`, `ARCH-002`, and so on, independent of its group), the triggering scenario, impact, and smallest useful decision or experiment. Include sound decisions worth preserving, open questions, and verification limits. A structural concern does not automatically block a small code change; state what decision it affects.

For new verified outcome feedback or a material cost signal, use `review-retrospective` once after the result.
