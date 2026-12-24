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

Choose the scope before listing risks. This choice is independent of normal or light depth.

- **Focused review** when the user asks whether one decision meets a goal. Identify the decision and success criterion. Build the trace below first. Evaluate only the decisions and checks that bear on that guarantee, including any demonstrated critical risk at its boundary.
- **Whole system review** for a broader assessment. Map the major decisions, known priorities and explicit deferrals. Repeat the trace for each material quality goal and compare alternatives.

Capture the run record as the [run contract](../../support/review-retrospective/references/run-contract.md#capture-records)
describes, retaining the original design/input revision, report identity,
model/mode, scope, and limits in the requested report or inline handoff.

1. Name the system boundary, users, purpose, scale, deployment environment, and known quality priorities. Source these from the request and directly relevant documents; mark unknowns instead of assuming enterprise-scale needs.
2. Read applicable repository instructions and relevant architecture decisions. Reuse supplied shared context and research as above; inspect representative implementation paths only for missing or doubtful boundary facts. Follow data and control across the boundaries under review without repeating established source reads.

When behavior-defining data lives outside the repository (prompts, knowledge-base/rule rows, feature flags, remote config), record the source and capture time of any snapshot used as evidence and compare it with edits mentioned in the issue/PR discussion. A snapshot older than a known edit is a verification limit, not evidence of current content. Name the fresh read needed to confirm it; unknown capture time or edit chronology also limits verification.

## Trace the decision

Start from the supplied sequence. For screens, use one row per transition in the operator walkthrough below. For other decisions use a short inline sequence. Cite the source, show what changed and check whether the guarantee holds, breaks or remains unknown.

Separate request sent, response received, state committed and feedback shown. Each needs independent evidence from the contract or observation. If only the request is known, end the branch with the submitted values and mark the result unknown. If the contract supplies further effects, follow them in their stated order.

Locate the first broken guarantee. Test whether removing that transition would prevent the failure. Keep later consequences attached to that cause. An unknown downstream outcome cannot erase an earlier demonstrated failure. Add a hypothetical branch only to test a relevant requirement, label its premise and keep it separate from observed events.

## Walk operator scenarios for screen changes

When the reviewed design or a supplied plan adds or changes screens, walk the operator scenarios in every mode, including light, following the [operator walkthrough procedure](../../support/plan-review/references/operator-walkthrough.md). Preserve all scenario rows under a finding display cap. Also trace ownership of validation, errors, and recovery across the UI/service boundary. A spec-prescribed dead end remains a concern; identify the affected decision without turning this into a line-level code review or redesigning unrelated components. A design that leaves neither UI nor service responsible for explaining a failure needs correction even if each component follows its local contract.

Use only the shared walkthrough table, `Step → Plan/design/spec section → Verdict`. Put the action, state change, visible feedback and next action in Step. Cite the source in the middle column. Use the shared verdict labels and link each defect to its finding ID. Keep the architecture verdict separate.

1. Track persisted values, the pending draft and visible feedback separately. After an atomic rejection, carry the stored values forward. Apply the client's recovery steps before tracing retries.
2. For a shared save, start two separate branches from the same post-recovery draft. In one row, retry immediately. In another, correct only the bad field and leave every sibling as it stands. For this row, apply the edit before deriving the retry payload. If an action is blocked, show the barrier and available recovery instead of inventing a submission.
3. For each branch, put **Sent** (actual payload or blocked) and **Outcome** (supported result or `unknown`) in the Step cell. Stop at submission unless the contract or evidence shows whether the retry succeeds. Justify response, commit and visible confirmation per branch. Use `unknown` in both retry rows when input validity is the only evidence. Keep proposed fixes and manual reconstruction outside these rows.
4. An error shown against a different value can be a consequence of draft loss. A separate ownership defect requires evidence of a separate broken responsibility.

## Evaluate decisions

Use the trace to check the relevant responsibilities and tradeoffs. For a whole system review, assess each consequential decision against all applicable questions.

- whether it serves the stated business and user goals;
- which quality attribute it improves and what it costs elsewhere;
- whether component boundaries and dependency direction preserve clear ownership;
- whether data consistency, failure recovery, security boundaries, and observability are credible for the scenario;
- whether a simpler architecture meets the same constraints;
- whether an apparent anti-pattern has a concrete failure mode here rather than merely matching a label.

Ground each finding in a file, diagram, decision record, requirement, or observed runtime behavior. Trace the consequence through a plausible scenario and check for mitigations. Do not infer operational needs solely from a methodology or demand every quality attribute be maximized. If a key priority is unknown, present the conditional alternatives and the decision needed.

For each candidate finding, name the guarantee at risk and the step that breaks it. For an unstated contract or unknown outcome, keep the supported finding. Raise an open question only when the missing fact matters to the decision.

For a suspected lost update, show the field and its last read, value sent, stored value just before the write and result. Identify which stored value would be lost and whether a version check or merge protects it. Compare two orders, even for observations. A write before the read is already reflected if that read returns the new value. Without an intervening change, sending back the same value preserves that field. A conflicting write after the read can be lost if the service accepts the stale value. If the sequence preserves the field, discard the overwrite claim. Require conflict handling only for a supported risk or explicit requirement.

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

In every mode, replay each claim before assigning IDs or severity, including observations and walkthrough rows. Try to disprove it using the same events in the same order. If contradicted, drop the claim everywhere. Keep required walkthrough rows. Stop each at the last evidenced state and mark gaps there.

Use `SOUND`, `CONCERNS` or `BLOCKED` (essential context unavailable). Give each finding a stable ID such as `ARCH-001`, severity, trigger, impact and smallest useful correction or experiment. Combine consequences with the same cause and correction. Preserve demonstrated critical risks.

### Focused answer

1. Give the verdict, boundary and deciding guarantee. Identify what works and the first step that breaks the guarantee, if any.
2. Show the evidence once. Use the walkthrough as the trace for screens. For other decisions show **before → event → after** with its source. Derive every claim from those steps.
3. Give the smallest correction and verification limits. Include another finding or open question only if its evidence could change the answer or the correction. A new actor or failure needs support from the design or explicit scope in the request. Omit unrelated hypotheses.

End the focused answer here. Do not append the general review below.

### Whole system review

Return the boundary, evidence and verdict. Group findings into critical risks, significant concerns and observations. Show each trace once, referring to walkthrough rows where available. Include sound decisions worth preserving, material open questions, verification limits and the decision each structural concern affects. A concern does not automatically block a small code change.

## Follow-up

For new verified outcome feedback or a material cost signal, use `review-retrospective` once after the result.
