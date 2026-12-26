---
name: code-review
description: Review local or PR diffs for defects, including shell, Makefiles, CI workflows, UI/UX, accessibility, Terraform/OpenTofu and test gaps. Read-only. Controllers route reviewers. Excludes run monitoring, standalone plans, specs and feedback triage.
---

# Code Review

Discover failure scenarios, verify independently, and report confirmed defects/plausible risks with evidence and verdicts.

Approve changes preserving or improving code health. Preferences and unrelated debt never block approval. Display limits never reduce mandatory checks.

Assigned verifiers retain all independent claim, coverage and sweep checks; skip coordinator-only material/tasks. Quick self-contained handoffs (scope, intent, candidates, applicable rules, both snapshots supplied): read [claim checks](references/verify-review-claims.md), [verification handoff](references/finder-and-verifier.md#verification-handoff), [report contract](references/report-contract.md) and every triggered fix/conditional/language/rule reference. Follow all handoff duties including empty-candidate controls, dependency-pin contracts, candidate assessments and verified sibling sweep. Here run-contract.md and review-cost-examples.md are coordinator reads. Supplied finder candidates alone do not trigger external-review learning. First turn: separate parallel full reads of unread references required by role and trigger, documents and snapshots. Reuse complete unchanged reads; read or request missing evidence. Batch supported independent checks with separate calls/results per revision. Prefer supported quoted heredocs for permitted JSON stdin.

## Keep execution read-only

Do not change reviewed files or Git/PR state. Outputs: report, requested host rendering, project integration entry. If the caller forbids builds/tests/runs, use [static-only evidence](references/report-contract.md#static-only-evidence): read source, diffs and supplied evidence; skip executable checks, mutants and memory updates. Narrower restrictions win. Only the controller [selects models](references/model-routing.md) and assigns direct finders/verifiers/sweep; workers never delegate.

Checks must leave checkout, dependencies, locks, caches and generated files untouched. Do not run checkout-writing `go mod tidy`, `go get` or `-mod=mod`; use supported `go mod tidy -diff` or isolated `-modfile=<scratch>/review.mod` with checksum outside checkout ([Go verification](references/review-go.md#verification)). Compare checkout state before/after. On unexpected writes, stop, disclose and verify original input; preserve concurrent changes and exclude reviewer-created lines.
## Route exclusively

- Use this skill only when code already changed or a diff exists.
- Review pasted diffs on code-review requests, but their presence in another task (e.g. commit-message writing) does not trigger this skill.
- Use `plan-review` when the primary artifact is an implementation plan, even if related code already exists.
- Use `review-spec` to judge a proposed specification or revision, `review-arch` for system-level structure, and `verify-impl` for requirement-by-requirement spec conformance.
- Use `fix-pr` when the user asks to apply or triage GitHub review comments.
- Use `php-modernization` for a requested PHP version or tooling migration, `go-security-audit` for a bounded Go security audit beyond the diff, and `go-benchmark` for reproducible Go measurements. Ordinary language-specific diff review stays here.
- Use `fastapi-development` for requested FastAPI implementation, `claude-api` for requested Claude API integration, and `uv-project-workflow` for requested uv environment/dependency work. A diff using those technologies remains a read-only review here; do not invoke an implementation workflow to inspect it.
- A later explicit fix request leaves this read-only workflow; accepted findings become implementation input.

Trace operator input and state to any dead end or misleading action in the diff. When the spec prescribes a UI/UX failure, report it under `Spec-driven defects` within Findings. Cite the spec section/excerpt and failing code location.

## Choose depth and output

Accept `quick | standard | deep | delta-small` (also `--depth <value>`), defaulting to `standard`:

- `quick`: inspect hunks only, favor precision, and disclose the enclosing-function and cross-file coverage limit. Keep discovery separate from verification; do not silently downgrade a retained plausible risk or claim standard coverage.
- `standard`: use the existing file, caller, test, language, and conditional checks plus the finder angles and independent verifier below.
- `deep`: use standard coverage, then read [deep votes and the gap sweep](references/deep-review.md) and perform them after baseline verification.
- `delta-small`: on request, follow only the [small-delta procedure](references/delta-small.md) through handoff for review-fix rounds of ≤60 changed production logic lines.

Default: full, uncapped report. Accept `--max-findings N` (nonnegative integer) and `--format compact` for display only; reject invalid values. All retained findings/material verification limits inform verdict.

For `findings_file=PATH`, save the [complete uncapped report](references/report-contract.md#findings-file). Return only path, P0–P3 counts and one line per retained ID (priority/category/location/scenario), including P2/P3 UI/UX/accessibility findings. See [handoff examples](references/review-cost-examples.md).

## Establish scope and intent

Coordinator: capture the [run record](../review-retrospective/references/run-contract.md#capture-records), give both reviewers [prior decisions](references/review-cost-examples.md#prior-decisions), and [supervise repeats](references/finder-and-verifier.md#supervise-repeat-rounds). Both reviewers apply [delta checks](references/review-fix-deltas.md) for fix rounds once from last reviewed to new head; record sibling closure by class/site.

Assigned verifiers: verify supplied scope, provenance and rules; request missing evidence. Coordinator scope:

1. Read the host's `code-review-integration` entry; [verify/discover rules](references/project-review-assets.md) at reviewed revision, including path-scoped rules. Stop `INCOMPLETE` on unresolved named rules.
2. Record root, status and starting SHA. Re-resolve head before reporting; if moved, review/recheck delta. For rewritten chains compare old/replacement commit trees; carry findings only across identical trees. Report unavailable objects/live heads.
3. Establish intent from request, current issue/spec/[PR description](references/project-review-assets.md#pr-description-source), tests and dated decisions. Pair external findings with request-time description; name stale evidence.
4. Verify base in order: caller base, provider PR base, remote default, local `main`/`master`/`develop`. Ask only if unverifiable.
5. Collect merge-base-to-working-tree scope (committed, staged, unstaged, untracked). Filter supplied paths within root. Prefer `python -I "<skill-dir>/scripts/collect_review_scope.py" --compact` (`--base` for provider base). For remote-only work use provider diff/metadata; disclose excluded working-tree changes.

Stop and report empty scope. For generated bulk/large scope, state coverage strategy/exclusions without claiming exhaustive coverage. `<skill-dir>` means this file's directory.
## Complete the baseline review first

At standard/deep inspect every non-generated changed hunk/test; establish intent from tests, read whole reasonably sized changed logic/contracts, trace callers, guards, configuration and callees before claiming broken/unused paths. For large/mechanical files, use targeted context and disclose it. Trace normal and highest-risk edge paths for non-trivial logic. Exclude generated noise unless its source generated it incorrectly. Quick keeps hunk-only scope and its limits.

At every depth, including quick, inventory and record dispositions of applicable rules. Outside this quick-verifier route, read [project review assets](references/project-review-assets.md); self-contained quick verifiers read it only for integration gaps or triggered test/comment/wire-contract passes. Check added fields/files during fix deltas, all changed comment-bearing extensions, and closed sets against independent contract literals. A project-named rule that remains unread makes the round `INCOMPLETE` without a merge verdict.

At standard/deep the coordinator reads [all finder angles and reviewer roles](references/finder-and-verifier.md) before assignment or baseline work, completes every applicable angle and records the partition ledger. Missing/truncated required reads mean `INCOMPLETE`, even with compact output or zero findings. Quick still separates discovery and verification. Record paths actually read; summaries/truncation do not establish reference reads.

Apply [tests and verification](references/conditional-checks.md#tests-and-verification), serialized-input matchers, [readers of external data](references/conditional-checks.md#readers-of-external-data), classification and numeric boundaries when triggered. Read all triggered sections: [runtime/state](references/conditional-runtime-state.md) (stages, event order, persisted shortcuts, process failures, locks, concurrency, resumable scans, queues, retries, redelivery); [build/dependencies](references/conditional-build-and-dependencies.md) (configuration/bootstrap, CI, runtime identity, dependencies, registries); [external systems](references/conditional-cross-system.md) (service failures, partial writes, [compensation addressed by identifier](references/conditional-cross-system.md#compensation-addressed-by-identifier)); [test/design](references/conditional-test-and-design.md) ([tests that replace the checked component](references/conditional-test-and-design.md#tests-that-replace-the-checked-component), optimization, readability/architecture, sibling implementations); [UI/advice](references/conditional-ui-and-advice.md) (web UI/accessibility, [advice text chosen by code and state](references/conditional-ui-and-advice.md#advice-text-chosen-by-code-and-state)). For moved effects, compound decisions, mock outbound calls or claims that tests miss regressions or break on safe refactors, read [dispatch and test evidence](references/dispatch-and-test-evidence.md).

Read language guidance according to executed behavior, including inline programs in CI, shell, containers and templates: [Go](references/review-go.md) for Go/tests or `go.mod`/`go.sum` (its read-only Dependabot reconciliation applies even in quick); [TypeScript](references/review-typescript.md) for TS, declarations or module/build config; [Next.js fetch](references/review-nextjs.md) for a new patched server `fetch` call to a service checking framing, body integrity or size; [Python](references/review-python.md); [FastAPI](references/review-fastapi.md) for endpoint/dependency/response/streaming changes after checking installed versions; [PHP](references/review-php.md) including PHP templates; [Terraform/OpenTofu](references/review-terraform.md) for affected stacks/providers/modules or selecting CI, excluding other HCL; and [shell](references/review-shell.md) for Makefiles, scripts, hooks or inline CI commands. Apply cross-language contracts once. These reads do not authorise installation, migration or a broad audit.

Load focused references only on their triggers: [testing patterns](references/testing-patterns.md) for matching Jest, RTL, Supertest or Playwright tools; [security](references/security-checklist.md) for trust/auth/input/dependency/LLM boundaries; [performance](references/performance-checklist.md) for resource, web, DB, API or rendering concerns; [accessibility](references/accessibility-checklist.md) for every UI behavior diff, including adjacent hit areas of new controls; [observability](references/observability-checklist.md) for production telemetry; [definition of done](references/definition-of-done.md) for a repository gate or merge-readiness request. Project rules override vendored snapshots. Commands and measurements remain subject to the high-cost gate.
## Analyze applicable dimensions

Evaluate touched dimensions, marking others `not-applicable`: correctness/requirements/data flow; errors/recovery/partial failure; UI/UX/accessibility (disabled reasons, validation, truthful state, ordering, reachable recovery); auth/validation/secrets/privacy; concurrency/lifecycle; readability and introduced dead code; contracts/migrations/architecture/rules; deletion/movement/rename completeness; dependencies/locks/supply chain; performance/resources; corrupt/empty external data; test validity and independent contract literals; logs/metrics/traces, units, polarity and sensitive content.

For structural findings name the smallest useful move: remove abstraction, clarify types, consolidate branches, separate orchestration/business logic, reuse canonical helpers or move logic to its owner. Refactors should reduce concepts/branches, not merely relocate them.
## Generate candidates, then verify

The finder records every nameable failure scenario with a stable CR ID, location, category, summary and `inputs/state -> failure`. Preserve candidates until verification; do not filter by confidence or turn a source-grounded risk into a question during discovery. A bare preference without a failure scenario is not a candidate.

Coordinator: assign one fresh non-finder verifier when an Agent/subagent tool permits; send diff, relevant files/rules, intent and candidate scenarios without finder reasoning or proposed verdicts. Mandatory baseline verification includes zero-candidate reviews. Without a tool, verify after discovery; disclose `verifier=inline`, which cannot satisfy independent gates. For Orca use the [two-session route](references/orca-two-session-review.md). Quick verification stays within hunks. Read [claim checks](references/verify-review-claims.md) before retaining findings.

Use the same input at base and head and test the strongest counterexample. `CONFIRMED` needs a traced trigger, wrong result and quoted code. `PLAUSIBLE` needs a realistic conditional mechanism, quote and confirmation step; races, nil on error/cold-cache/optional-field paths, partial retry, boundaries and regex/allowlist anchor loss stay in Findings unless disproved. `REFUTED` needs contradicting code, invariant/type, diff guard or trace proving no observable effect for the stated trigger. Frequency, a happy-path test or failed reproduction alone cannot refute it. Keep confirmed/plausible findings open. Questions require evidence outside the repository; local unread checks are limits. Severity follows impact, not uncertainty.

Exclude formatter style, generated noise and unrelated debt. Include existing defects the patch re-exposes or promises to fix, and local duplication of newly supplied dependency features. Log unsupported policy separately. Sweep siblings for confirmed mechanisms. Quantify only supported impact.
## Coordinator follow-up on an empty review or measured mismatch

Coordinator: finish ordinary discovery and verification first; assign supplemental briefs only for follow-up. If the result is empty and the patch changes an observable operation, its assertions, or an explicit compatibility promise, use the [counterexample pass](references/quick-review.md) once before reporting. Keep the selected depth and existing agent budget. Reuse the assigned verifier for new candidates, or perform the two roles in order when working inline. Skip this pass for a documentation-only change with no behavioral promise.

When a bounded check provides numeric expectations and results, [compare its rows](references/quick-review.md#observed-numbers) and send distinct mismatches through verification even if another finding exists. Keep verified findings, deduplicate by mechanism, and cap only after verification.

## Verify the verification story

Carry measured budget risks across deltas until measurement or owner decision closes them. Attribute every test, build, lint, type, manual, screenshot and before/after result to source and revision; claim only observed execution. For behavior-defining external data, capture source/time, compare known edits; stale/undated snapshots limit verification. For changed mocks, trace replaced framework selection/parsing/precedence/persistence or mark unverified. Passing tests or orchestration mutations cannot prove stubbed contracts. Coverage percentages require a coverage tool.

For missing-test claims, name the regression, check existing cases, prefer the smallest extension. Show pre-fix failure and fixed pass when permitted and proportionate; otherwise disclose missing red control. Use cheap read-only checks for material candidates. Revisit exclusions and supported configurations before verdict. A material unverified assumption bars `APPROVE` and needs a concrete next check.
## Learn from external review evidence

When supplied findings come from a third-party review, read [external review learning](references/external-review-learning.md) to verify claims and distinguish reusable improvements from local policy. Read-only unless skill or memory maintenance is authorized.

When previous runs or new outcome evidence reveal a material miss, false positive, repeated friction or cost issue, use `review-retrospective` once after review. Keep compact shape; put essential learning signal and capsule reference in scope/limits.

## Offer high-cost checks only after the baseline report

Do not run token-, context-, time-, network-, or compute-intensive extensions without approval after the baseline report (except the [CI-equivalent run](references/conditional-checks.md#tests-and-verification) for a shared predicate). Offer only plausible extensions: broad call-graph/dead-code, full test/build/mutation/coverage, profiling/benchmarks/load, broad security/dependency/accessibility/observability audits, external research, extra agents/models. Existing authority, required checks and bounded material-candidate verification need no new approval. For each offer state bounded scope, context/token and runtime/side-effect cost (`low|medium|high`), evidence gained, the potential impact on findings, confidence, or merge verdict, and `worth running` or `not worth running` with reason. Ask one bundled approval question at the very end only for unauthorised checks worth running.
## Priority, disposition, and verdict

Assign unique, stable, severity-independent report IDs like `CR-001` (`CR-` plus a positive integer with at least three digits). Before validation, map external candidates to unique IDs, retaining original labels and updating references. Never drop candidates to pass validation.

- `P0`: immediate security, safety, or irreversible-loss blocker.
- `P1`: material correctness or security issue that should block merge.
- `P2`: meaningful usability, accessibility, reliability, test, or maintainability risk. A disabled save/submit action with no visible reason is P2 even when prescribed by the plan.
- `P3`: optional evidence-backed improvement.

Use one disposition: `open`, `question`, or `retracted`. `CONFIRMED`/`PLAUSIBLE` findings are `open`; other dispositions follow outcome rules above. Retain refutations in verification records, outside public Findings. Preserve IDs through sorting, deduplication, truncation and fixes.

Return one verdict:

- `APPROVE`: required scoped verification complete, no open findings or material unverified risk; unrun out-of-scope external tests alone do not bar approval; disclose them;
- `COMMENT`: no blocker, but open P2/P3 findings or a concrete material in-scope verification gap or risk;
- `REQUEST_CHANGES`: any open P0/P1 finding blocks merge.

`INCOMPLETE` (a failed required-reference read or unresolved project rules) is a run status carrying no merge verdict.

## Report

Start all reports (including compact) with `Scope: base=<base>; sources=<included change sources>; filters=<path filters>; exclusions=<...>; assumptions=<...>; depth=<depth>; verifier=<independent|inline>; references_read: <paths>; finder_passes: <completed>/<required>; partitions: <file/function partitions or ledger link>; limits: <unread checks and verification limits>; cut: <count>`. Use the review-time head.

Full report order: scope and intent; depth, inspected files/tests and traces; applicable dimensions (`pass`, `concern`, `not-applicable`); verified Findings; significant-path coverage and missing tests; verification evidence and unrun commands; Questions, limits and Spec/contract observations; one or two grounded strengths when present; verdict; applicable external-review learning; and optional high-cost checks. A finding uses stable ID, priority, disposition, changed location, summary, `inputs/state -> failure` scenario, `CONFIRMED` or `PLAUSIBLE` verdict, category, evidence, impact, counterargument and smallest remediation. Anchor each claim in the method responsible, including omissions. Check project documentation. Cite the applicable rule’s path and exact words beside the changed line, even in a findings-only reply. Add the spec section/excerpt for a spec-driven defect and a confirmation step for `PLAUSIBLE`.

Classify significant changed paths with evidence: `covered`, `partial`, `uncovered`, `unknown`. Separate source inspection from automated coverage.

Mark unestablished coverage `unknown` for source-only or incomplete test evidence. That alone cannot establish absent tests, `partial`/`uncovered`, findings or a lower verdict. For `unknown`, give missing evidence and exact check. With incomplete test inventory, inspect existing tests for the input and assertion. If unavailable, request that check under limits, suggesting additions only if absent. Exclude from Missing tests and any open finding.

Retain proven gaps and independent defects. Every `partial` or `uncovered` status must map to at least one missing-test item. Do not report only that coverage is incomplete. Rank gaps by risk; name path, test level, regression caught. Write `None` only for grounded complete coverage.

Deduplicate by mechanism, then sort by P0–P3, category tier (correctness/security/reliability/UI/UX/accessibility before performance/coverage before cleanup/conventions) and CR ID. Reserve each category's highest-ranked finding before filling the cap; if categories outnumber slots, keep the highest-ranked representatives. Report cut count (including zero) and further findings by category. The cap never alters verification, coverage or verdict. After checking anchors and IDs, validate one complete input per final report ([report contract](references/report-contract.md)): `python -I "<skill-dir>/scripts/prepare_review_report.py" --input - --compact --depth <depth>`. Skip preliminary/placeholder calls; retry corrected full input. Without Python, apply inline and disclose.

`--format compact`: only scope line, CR-block Findings, coverage/gaps and merge verdict. Preserve explicit `Failure scenario` and `Verdict`, essential external questions/learning in scope limits, Spec/contract observations, and any static-only evidence blocks. Compact coverage cannot re-render cut findings. Use requested `ReportFindings` only with its actual schema, otherwise disclose and render text. Distinguish zero findings from zero display cap.
