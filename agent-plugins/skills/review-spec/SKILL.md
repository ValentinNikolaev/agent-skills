---
name: review-spec
description: Review proposed specifications for feasibility, gaps, and testability; not plans or code conformance.
---

# Review Specification

Review a proposed design or requirements document before it becomes an implementation contract. Return an evidence-backed readiness verdict without editing the document or creating a report file unless requested.

## Route precisely

- Use this skill when the primary question is whether a proposed specification or design revision is sound. Related code may already exist; inspect it as context without turning this into a code review.
- Use `plan-review` when the primary artifact is an ordered implementation plan.
- Use `verify-impl` when the question is whether existing code satisfies an authoritative specification.
- Use `review-arch` for the structure of an existing system or a system-wide architecture decision.
- Use `code-review` for changed code or a pull-request diff.

## Scope and economical inputs

Own requirement coverage, consistency, explicit obligations, operator walkthroughs for proposed screen changes, and testability. Not my scope: ordered implementation steps, step-by-step worst-case timing/capacity arithmetic (`plan-review`), component-boundary redesign and competing architecture alternatives (`review-arch`), or line-level code defects (`code-review`). Check that ownership and failure requirements are specified without repeating those specialists' analyses; name a needed follow-up without starting another review automatically.

Without shared context, follow the ordinary procedure below. With `shared_context=PATH`, apply the [reuse checks](../plan-review/references/review-cost-examples.md#reuse-shared-evidence) and, for snapshots, the [shared facts contract](../review-retrospective/references/run-contract.md#optional-shared-facts) before reuse in every mode. Keep all required reads. Recheck affected obligations against the current proposal and acceptance cases for consistency and testability.

Accept `light` (also `--mode light`) for a small plan or proposal confined to one repository with no concurrency or storage changes; a primarily ordered plan still routes to `plan-review`. Read the artifact and supplied requirements/context, reuse its research facts without re-deriving them, and inspect only doubtful or missing material evidence. If eligibility cannot be established, use the normal review and state why. Report at most five findings, highest priority first, with the existing fields and verdict; disclose any omitted count and let all discovered issues and evidence limits determine readiness. Do not hide a blocker behind the cap or start a broader review automatically.

This skill never selects or switches models; see [before/after routing and evidence examples](references/review-cost-examples.md) when choosing scope, shared context, light mode, or model tier.

## Establish the review contract

Capture the run record as the [run contract](../review-retrospective/references/run-contract.md#capture-records) describes, retaining the spec revision, report identity, model/mode, scope, and limits in the requested report or inline handoff.

1. Identify the exact spec revision or file and the user's stated goal. If neither a document nor its contents are available, request the missing artifact.
2. Read applicable repository instructions, the requirements or issue that motivated the spec, and directly relevant architecture decisions. Treat missing or conflicting sources as review limits.
3. Reuse supplied shared context and research as described above; inspect only doubtful or missing material claims about code, interfaces, and configuration. Without supplied facts, collect only the evidence needed for this review. Do not turn this into an unrelated repository audit.
4. Separate explicit requirements, design decisions, assumptions, and open questions. An assumed business priority is not a fact. When describing evidence as unversioned, specify whether the file lacks revision history, a schema identifier or a link to the reviewed revision. Verify each claim separately.

For a specification targeting Go, read [references/go-spec-checks.md](references/go-spec-checks.md). Apply its language and CLI checks only where the design uses those boundaries; keep the same readiness verdict and evidence rules.

## Evaluate the spec

Check the dimensions that apply:

- **Goal and scope:** Behavior and exclusions support consistent implementation.
- **Consistency:** Requirements, examples, diagrams, interfaces, acceptance criteria and binding decisions agree.
- **Feasibility:** Named symbols, dependencies, migrations, environments and integrations exist or have credible creation paths.
- **Boundaries:** Check data ownership, authentication, authorization, trust boundaries, failures, retries, concurrency and lifecycle. For overlapping requests sharing an invariant, even on different rows, can a tester judge both replies and the final state? Accept any winner the spec permits. A lower bound on the final state alone does not determine how many operations must succeed. Derive the permitted range from all applicable rules. Label any narrower example as one possible outcome and keep other valid outcomes eligible. Name each missing expectation before proposing a test. Separate the replies from the durable effect and specify what a fresh read must show after both operations finish. Flag missing outcomes without prescribing a lock.
- **Testability:** Each material obligation has an observable pass/fail condition. Check relevant limits, defaults, order and edge cases.
- **Constraints:** Stated cost, performance, and operational priorities have explicit acceptance conditions. Flag unknown priorities as questions, not defects; leave competing architectures to `review-arch`.

For each concern cite the spec section or exact excerpt and the requirement, code or decision at risk. Check for answers elsewhere in the spec. Respect implementation discretion. Never invent requirements to fill a template.

## Compare the user's request with the proposed solution

List **Where the spec narrows the request**, including supplied plan designs. Quote the request and proposed restriction, name the lost behavior (inputs, screens or existing capabilities) and cite actual user agreement. The proposal cannot attest to its own approval. Report no narrowing or missing evidence explicitly.

Unapproved reductions are findings by impact and require `REVISE`. Only where the workflow schedules consent after review, mark a separately listed reduction with an explicit question for the user as a **pending decision**. If otherwise ready, report `READY` for discussion and require consent before implementation. Hidden or rejected reductions, missing questions and unmet pre-review approval requirements still require `REVISE`. Keep independent defects open.

## Walk operator scenarios for screen changes

When the proposal adds or changes screens, walk the operator scenarios in every mode, including light, following the [operator walkthrough procedure](../plan-review/references/operator-walkthrough.md). Preserve all scenario rows under a finding display cap. Missing behavior is a requirements gap, not evidence that the future UI handles it. Missing feedback is a defect even under an intentionally narrow input contract; if the user requested broader input forms such as Jira keys or links, restricting them without explicit agreement is also a narrowing.

## Quantitative requirements

Check that deadlines, retry guarantees, budgets, units, and acceptance cases are explicit and mutually consistent. Reuse supplied calculations; leave ordered worst-case timing and capacity derivation to `plan-review`. If an essential guarantee lacks supporting evidence, identify that exact gap and constrain readiness rather than treating it as verified. Report a supplied calculation's confirmed contradiction as blocking `P1` (or `P0` for its impact) with `REVISE`; do not repeat the calculation in a second specialist pass.

## Classify and report

Use `P0` for an immediate safety or irreversible-loss problem, `P1` for a contradiction or gap likely to make implementation incorrect, `P2` for a material ambiguity or maintainability risk, and `P3` for a small improvement. Put an unresolved high-impact premise in Questions with the evidence needed to settle it.

Before calling a rule uncovered or a term ambiguous, follow each acceptance case through to its resulting state. Judge every request in a case against the state the earlier ones left. When two rules could apply together, list the conditions true at that step and the expected outcome. An example can settle precedence without naming either rule. A repeated operation can exercise a missing target, and a valid outcome above a stated minimum can rule out an exact count. Check a different combination separately and show a reachable input before reporting a conflict. In every such remark, including an optional suggestion, name the closest case and what it leaves open. Drop the remark if nothing is left open. When the spec already decides the replies and the state, a missing acceptance example is `P3` and compatible with `READY`, unless project rules require that example. When conforming implementations could give different replies or states beyond the alternatives the spec explicitly allows, the gap is material and requires `REVISE`.

Return:

1. spec identity, goal, sources inspected, and limits;
2. `READY`, `REVISE`, or `BLOCKED` with a one-sentence reason (`BLOCKED` means the artifact or essential evidence cannot be reviewed, not that the spec is poor);
3. confirmed findings ordered by priority, each with a stable ID (`SPEC-001`, `SPEC-002`, and so on), location, consequence, and smallest spec-level correction;
4. requirements or decisions that are already sound and should survive revision;
5. open questions that materially affect implementation.

For screen changes, include the operator walkthrough table. Always include the request-to-solution narrowing list or its explicit no-narrowing/traceability-limit result, including approval evidence where applicable.

Use `READY` only when no unresolved issue would make implementation unsafe or substantially ambiguous. A review verdict does not verify future code.

For new verified outcome feedback or a material cost signal, use `review-retrospective` once after the result.
