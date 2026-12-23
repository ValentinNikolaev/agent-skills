---
name: verify-impl
description: Trace authoritative spec requirements to existing code evidence; not general diff or design review.
---

# Verify Implementation Against Specification

Compare a named implementation scope with an authoritative specification. Produce a traceable conformance verdict without editing code, tests, or the specification. Respond in chat unless a report file is explicitly requested.

## Route precisely

- Use this skill only when a specification and an implementation are both in scope and the user asks whether the code fulfills the spec.
- Use `review-spec` to assess a spec before implementation.
- Use `review-arch` to assess system structure without a requirement-by-requirement contract.
- Use `code-review` to find defects introduced by a diff; that review may cite a spec but does not imply exhaustive conformance.
- Use `plan-review` for a proposed implementation plan.

## Fix the authority and scope

Without shared context, follow the ordinary procedure below. With `shared_context=PATH`, apply the [reuse checks](../plan-review/references/review-cost-examples.md#reuse-shared-evidence) and, for snapshots, the [shared facts contract](../review-retrospective/references/run-contract.md#optional-shared-facts) before reuse in every mode. Keep all required reads. Use current facts to locate evidence and avoid duplicate background research. Trace each obligation to current implementation evidence yourself. Reopen affected conformance checks when the specification or any implementation dependency changes. Mark unsettled obligations `UNVERIFIED`. Keep `verify-impl` outside v1 retrospective runs and upstream invocations.

1. Identify the exact spec file or revision and the implementation paths, module, commit, or PR being checked. If either side is unavailable, report what is missing before assigning a verdict.
2. Read applicable repository instructions, binding architecture decisions, and the spec in full. Note conflicts between sources rather than silently choosing one. Treat an explicitly superseded spec as historical, not authoritative.
3. Extract each independently verifiable obligation into a stable ID. Preserve a short exact quote and source location; distinguish `must`, `should`, explanatory notes, and examples. Do not turn every sentence into a requirement or infer a target count from document length.
4. Find the implementation through named paths and symbols, then search relevant alternate paths before claiming absence. Inspect callers, configuration, migrations, and tests when a requirement depends on them.

After a merge or rebase onto the base branch, compare the working branch before and after the sync when selecting tests. If a shared module gained or changed a dependency (including a transitive one), or its import now runs different initialization code, follow its importers to the entry points that load the affected code. Before final review, run those entry points' existing suites alongside the usual focused tests, even when the suite files are absent from the diff. Keep the scope tied to the affected import paths. A local wording change with the same dependencies and import behavior needs only the usual focused check.

## Compare each obligation

Record one status per requirement:

| Status | Meaning |
| --- | --- |
| `PASS` | Evidence shows the required behavior or contract. |
| `PARTIAL` | Some required aspects are present; others are not. |
| `DRIFT` | The behavior differs from what the spec describes, in a way the quoted wording does not forbid: a different default, scope, ordering, or mechanism with observable effect. |
| `MISSING` | A bounded search found no implementation of a required behavior. |
| `CONFLICT` | The behavior violates the quoted wording itself; a test written from the quote would fail. |
| `UNVERIFIED` | Available code, runtime access, or evidence cannot settle the question. |

For each non-`PASS` result, cite the spec quote, the current code or test evidence, the scenario affected, and the smallest correction or verification step. Use `MISSING` only after a documented search of plausible implementation paths. A passing test supports `PASS` only when its assertions cover the actual obligation. Do not invent a confidence percentage.

For uniqueness, grouping, or per-unit limits, compare the units in the spec and code. Where they differ, trace a reachable input that holds one unit fixed and varies the other. Check the final result, including any downstream reconciliation, and whether the test would catch a mismatch. A weak test alone leaves an evidence gap. Code evidence may still establish conformance.

After the first pass, re-read every non-`PASS` requirement and its candidate code path. Check whether another mechanism satisfies it and whether the spec is outdated or internally inconsistent. Record a spec defect separately; do not silently excuse code divergence or treat an invalid spec as immutable truth.

Check cross-cutting contracts only when the spec imposes them: dependency direction, authorization, data safety, lifecycle, concurrency, recovery, and public interfaces. Mark inapplicable dimensions rather than filling them with generic concerns.

## Report

Return the spec identity, implementation scope, evidence limits, and a compact requirement matrix: ID, short requirement, spec location, implementation evidence, status, and impact. Group actionable discrepancies by priority: `P0` immediate safety, security, or irreversible-loss gap; `P1` gap in a `must` that makes the feature incorrect or unsafe; `P2` gap in a `should` or a limited-impact deviation; `P3` minor mismatch. Give one verdict: `CONFORMS` (all applicable obligations supported), `DEVIATES` (confirmed material gap), or `INDETERMINATE` (essential evidence or authority is unresolved). A limited audit must say which requirements were not checked; never imply exhaustive coverage from a sampled matrix.
