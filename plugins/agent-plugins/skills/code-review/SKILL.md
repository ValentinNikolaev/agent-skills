---
name: code-review
description: Read-only review of local or PR diffs, test gaps, UI/UX, accessibility and Terraform/OpenTofu. Controllers route reviewers. Excludes standalone plans, specs and feedback triage.
---

# Code Review

Discover failure scenarios, then independently verify them. Report confirmed defects and plausible risks with evidence and verification verdicts.

Approve changes that preserve or improve code health. Personal preference and unrelated debt do not block approval. Follow the mode and report contracts below; a shorter display never reduces the checks.

## Keep execution read-only

Do not change reviewed files or Git/PR state. Outputs are the report, requested host rendering and project integration entry. If the caller forbids builds/tests/runs, use [static-only evidence](references/report-contract.md#static-only-evidence): read source, diffs and supplied evidence; skip executable checks, mutants and memory updates. Narrower restrictions win. Only the controller [selects models](references/model-routing.md) and assigns direct finders/verifiers/sweep; workers never delegate.

Checks must leave the checkout, dependencies, locks, caches and generated files untouched. Do not run checkout-writing `go mod tidy`, `go get` or `-mod=mod`; use supported `go mod tidy -diff` or isolated `-modfile=<scratch>/review.mod` with checksum outside checkout ([Go verification](references/review-go.md#verification)). Compare checkout state before/after. On unexpected writes, stop, disclose and verify original input; preserve concurrent changes and exclude reviewer-created lines.
## Route exclusively

- Use this skill only when code already changed or a diff exists.
- A diff pasted in chat is reviewable input when the user asks for a code review. A pasted diff supplied for another task, such as writing a commit message, does not by itself trigger this skill.
- Use `plan-review` when the primary artifact is an implementation plan, even if related code already exists.
- Use `review-spec` to judge a proposed specification or revision, `review-arch` for system-level structure, and `verify-impl` for requirement-by-requirement spec conformance.
- Use `fix-pr` when the user asks to apply or triage GitHub review comments.
- Use `php-modernization` for a requested PHP version or tooling migration, `go-security-audit` for a bounded Go security audit beyond the diff, and `go-benchmark` for reproducible Go measurements. Ordinary language-specific diff review stays here.
- Use `fastapi-development` for requested FastAPI implementation, `claude-api` for requested Claude API integration, and `uv-project-workflow` for requested uv environment/dependency work. A diff using those technologies remains a read-only review here; do not invoke an implementation workflow to inspect it.
- On a later explicit request to fix a finding, leave this read-only workflow and treat the accepted finding as implementation input.

Trace operator input and state to any dead end or misleading action in the diff. When the spec prescribes a UI/UX failure, report it under `Spec-driven defects` within Findings. Cite the spec section/excerpt and failing code location.

## Choose depth and output

Accept `quick | standard | deep | delta-small` (also `--depth <value>`), defaulting to `standard`:

- `quick`: inspect hunks only, favor precision, and disclose the enclosing-function and cross-file coverage limit. Keep discovery separate from verification; do not silently downgrade a retained plausible risk or claim standard coverage.
- `standard`: use the existing file, caller, test, language, and conditional checks plus the finder angles and independent verifier below.
- `deep`: use standard coverage, then read [deep votes and the gap sweep](references/deep-review.md) and perform them after baseline verification.
- `delta-small`: on request, follow only the [small-delta procedure](references/delta-small.md) through handoff for review-fix rounds of ≤60 changed production logic lines.

Default to a full, uncapped report. Accept `--max-findings N` (nonnegative integer) and `--format compact` for display only. Reject invalid values. All retained findings and material verification limits inform the merge verdict.

For `findings_file=PATH`, save the [complete uncapped report](references/report-contract.md#findings-file). Return only its path, P0–P3 counts and one line per retained ID with priority, category, location and scenario, including P2/P3 UI, UX and accessibility findings. See [handoff examples](references/review-cost-examples.md).

## Establish scope and intent

Capture the [run record](../review-retrospective/references/run-contract.md#capture-records). For a fix round, apply [delta checks](references/conditional-checks.md#review-fix-deltas) once from last reviewed to new head, record sibling closure by class/site, pass [prior decisions](references/review-cost-examples.md#prior-decisions) to both reviewers, and [supervise repeats](references/finder-and-verifier.md#supervise-repeat-rounds).

1. Read the host's `code-review-integration` entry; follow [project review assets](references/project-review-assets.md) to verify/discover rules at the reviewed revision, including path-scoped rules. Stop `INCOMPLETE` on unresolved named rules.
2. Record root, status and starting SHA. Re-resolve the head before reporting. If it moved, review the delta and recheck. For rewritten chains compare old/replacement commit trees; carry findings only across identical trees. Report unavailable objects or live heads.
3. Establish intent from request, current issue/spec/[PR description](references/project-review-assets.md#pr-description-source), tests and dated decisions. Pair external findings with their request-time description; name stale evidence.
4. Verify base in order: caller base, provider PR base, remote default, local `main`/`master`/`develop`. Ask only if none is verifiable.
5. Collect merge-base-to-working-tree scope including committed, staged, unstaged and untracked paths. Filter supplied paths within the root. Prefer `python -I "<skill-dir>/scripts/collect_review_scope.py" --compact` (`--base` for provider base). For remote-only work use provider diff/metadata and disclose excluded working-tree changes.

If scope is empty, stop and report it. For generated bulk or large scope, state the coverage strategy and exclusions without claiming exhaustive coverage. Resolve `<skill-dir>` to this file's directory.
## Complete the baseline review first

Do the bounded review before offering optional extensions. At standard/deep inspect every non-generated changed hunk and test; use tests to establish intent, read whole reasonably sized changed logic/contracts, and trace callers, guards, configuration and callees before claiming a broken or unused path. For large/mechanical files, use targeted context and disclose it. Trace a normal and highest-risk edge path for non-trivial logic. Exclude generated noise unless its source generated it incorrectly. Quick keeps hunk-only scope and its limits.

Apply the [project rules, per-rule test/comment pass, and wire-contract pass](references/project-review-assets.md) at every depth, including quick. Check added fields and files during fix deltas, all changed comment-bearing extensions, and closed sets against independent contract literals. A project-named rule that remains unread makes the round `INCOMPLETE` without a merge verdict.

At standard/deep the coordinator reads [all finder angles and reviewer roles](references/finder-and-verifier.md) before assignment or baseline work, completes every applicable angle, and records the partition ledger. A missing or truncated read is `INCOMPLETE`, including when output is compact or findings are empty. Quick still separates discovery and verification. Record the paths actually read; a summary or truncated output does not establish a reference read.

Apply the [tests and verification](references/conditional-checks.md#tests-and-verification) and other conditional checks when their trigger appears: serialized-input matchers; [readers of external data](references/conditional-checks.md#readers-of-external-data); classification and numeric boundaries; inserted stages; event order; persisted shortcuts; concurrent writers; resumable scans; configuration/bootstrap; external service failures, partial writes, [compensation addressed by identifier](references/conditional-checks.md#compensation-addressed-by-identifier), redelivery and [advice text chosen by code and state](references/conditional-checks.md#advice-text-chosen-by-code-and-state); sibling implementations; dependency and CI changes; and [tests that replace the checked component](references/conditional-checks.md#tests-that-replace-the-checked-component). Use the [review-fix delta](references/conditional-checks.md#review-fix-deltas) once per qualifying round. For moved effects, compound decisions, mock outbound calls or a claim that a test misses a regression or breaks on safe refactor, also read [dispatch and test evidence](references/dispatch-and-test-evidence.md).

Read language guidance according to executed behavior, including inline programs in CI, shell, containers and templates: [Go](references/review-go.md) for Go/tests or `go.mod`/`go.sum` (its read-only Dependabot reconciliation applies even in quick); [TypeScript](references/review-typescript.md) for TS, declarations or module/build config; [Next.js fetch](references/review-nextjs.md) for a new patched server `fetch` call to a service checking framing, body integrity or size; [Python](references/review-python.md); [FastAPI](references/review-fastapi.md) for endpoint/dependency/response/streaming changes after checking installed versions; [PHP](references/review-php.md) including PHP templates; [Terraform/OpenTofu](references/review-terraform.md) for affected stacks/providers/modules or selecting CI, excluding other HCL; and [shell](references/review-shell.md) for Makefiles, scripts, hooks or inline CI commands. Apply cross-language contracts once. These reads do not authorise installation, migration or a broad audit.

Load focused references only on their triggers: [testing patterns](references/testing-patterns.md) for matching Jest, RTL, Supertest or Playwright tools; [security](references/security-checklist.md) for trust/auth/input/dependency/LLM boundaries; [performance](references/performance-checklist.md) for resource, web, DB, API or rendering concerns; [accessibility](references/accessibility-checklist.md) for every UI behavior diff, including adjacent hit areas of new controls; [observability](references/observability-checklist.md) for production telemetry; [definition of done](references/definition-of-done.md) for a repository gate or merge-readiness request. Project rules override vendored snapshots. Commands and measurements remain subject to the high-cost gate.
## Analyze applicable dimensions

Evaluate touched dimensions, marking others `not-applicable`: correctness/requirements/data flow; errors/recovery/partial failure; UI/UX/accessibility (disabled reasons, validation, truthful state, ordering, reachable recovery); auth/validation/secrets/privacy; concurrency/lifecycle; readability and introduced dead code; contracts/migrations/architecture/rules; deletion/movement/rename completeness; dependencies/locks/supply chain; performance/resources; corrupt/empty external data; test validity and independent contract literals; logs/metrics/traces, units, polarity and sensitive content.

For structural findings name the smallest useful move: remove abstraction, clarify types, consolidate branches, separate orchestration/business logic, reuse canonical helpers or move logic to its owner. A refactor should remove concepts or branches, not merely relocate them.
## Generate candidates, then verify

The finder records every nameable failure scenario with a stable CR ID, location, category, summary and `inputs/state -> failure`. Preserve candidates until verification; do not filter by confidence or turn a source-grounded risk into a question during discovery. A bare preference without a failure scenario is not a candidate.

Assign one fresh non-finder verifier when an Agent/subagent tool permits it; send the diff, relevant files/rules, intent and candidate scenarios without finder reasoning or proposed verdicts. This is mandatory baseline verification, including zero-candidate reviews. Without a tool, verify after discovery and disclose `verifier=inline`; that cannot satisfy a gate requiring independence. For Orca use the [two-session route](references/orca-two-session-review.md). Quick verification stays within hunks. Read [claim checks](references/verify-review-claims.md) before retaining any finding.

Use the same input at base and head and test the strongest counterexample. `CONFIRMED` needs a traced trigger, wrong result and quoted code. `PLAUSIBLE` needs a realistic conditional mechanism, quote and confirmation step; races, nil on error/cold-cache/optional-field paths, partial retry, boundaries and regex/allowlist anchor loss stay in Findings unless disproved. `REFUTED` needs contradicting code, invariant/type, diff guard or trace proving no observable effect for the stated trigger. Frequency, a happy-path test or failed reproduction alone cannot refute it. Keep confirmed/plausible findings open. Questions require evidence outside the repository; local unread checks are limits. Severity follows impact, not uncertainty.

Exclude formatter style, generated noise and unrelated debt. Include an unchanged touched-function defect when the patch re-exposes it or promised to fix it, and local duplication of a capability newly supplied by the dependency. For convention findings quote the exact binding rule/path and violating line; unsupported policy stays in the audit record. Sweep confirmed mechanisms across siblings. Quantify only supported impact.
## Coordinator follow-up on an empty review or measured mismatch

Finish ordinary discovery and verification first. Keep the supplemental brief out of the first-pass assignment. If the result is empty and the patch changes an observable operation, its assertions, or an explicit compatibility promise, use the [counterexample pass](references/quick-review.md) once before reporting. Keep the selected depth and existing agent budget. Reuse the assigned verifier for new candidates, or perform the two roles in order when working inline. Skip this pass for a documentation-only change with no behavioral promise.

When a bounded check already provides numeric expectations and actual results, [compare its rows](references/quick-review.md#observed-numbers) and send distinct mismatches through verification even if another finding exists. Keep previously verified findings, deduplicate by mechanism, and apply display limits only after verification.

## Verify the verification story

Carry measured budget risks across deltas until measurement or an owner decision closes them. Attribute every test, build, lint, type, manual, screenshot and before/after result to its source and revision; claim only execution you observed. For behavior-defining external data, capture source/time and compare known edits; stale or undated snapshots limit verification. For changed mocks, trace the real framework selection/parsing/precedence/persistence they replace or mark it unverified. A passing test or mutation of orchestration does not prove a stubbed contract. Coverage percentages require a coverage tool.

For missing-test claims, name the regression and check existing cases first. Prefer the smallest extension. If permitted and proportionate, show a pre-fix failure and fixed pass; otherwise disclose the missing red control. Use cheap read-only checks to verify material candidates. Revisit exclusions and supported configurations before the verdict. A material unverified assumption bars `APPROVE` and needs a concrete next check.
## Learn from external review evidence

When third-party findings are supplied, read [external review learning](references/external-review-learning.md) to verify their claims and distinguish reusable improvements from local policy. This remains a read-only assessment unless skill or memory maintenance is already authorized.

When supplied previous runs or new outcome evidence reveal a material miss, false positive, repeated friction, or cost issue, use `review-retrospective` once after the review result. Keep compact output's shape; put any essential learning signal and capsule reference in its scope/limits line.

## Offer high-cost checks only after the baseline report

Complete the baseline before optional checks. Do not run token-, context-, time-, network-, or compute-intensive extensions without approval after the baseline report (except the [CI-equivalent run](references/conditional-checks.md#tests-and-verification) for a shared predicate). Offer only plausible extensions: broad call-graph/dead-code, full test/build/mutation/coverage, profiling/benchmarks/load, broad security/dependency/accessibility/observability audits, external research, or extra agents/models. Existing authority, required checks and bounded verification of a material candidate need no new approval. For each offered check state bounded scope, context/token and runtime/side-effect cost (`low|medium|high`), evidence gained, the potential impact on findings, confidence, or merge verdict, and `worth running` or `not worth running` with reason. Ask one bundled approval question at the very end only for unauthorised checks worth running.
## Priority, disposition, and verdict

Use stable IDs independent of severity: `CR-001`, `CR-002`, and so on.

- `P0`: immediate security, safety, or irreversible-loss blocker.
- `P1`: material correctness or security issue that should block merge.
- `P2`: meaningful usability, accessibility, reliability, test, or maintainability risk. A disabled save/submit action with no visible reason is P2 even when prescribed by the plan.
- `P3`: optional evidence-backed improvement.

Use one disposition: `open`, `question`, or `retracted`. Both `CONFIRMED` and `PLAUSIBLE` findings are `open`; `question` and `retracted` follow the outcome rules above. Keep refutations in the verification record, not the public findings list. Stable IDs survive sorting, deduplication, truncation, and later fixes.

Return one verdict:

- `APPROVE`: no open blocker and no material unverified risk;
- `COMMENT`: useful non-blocking findings or bounded verification limits remain;
- `REQUEST_CHANGES`: at least one open P0/P1 finding makes the change unsafe to merge.

Only an open P0 or P1 finding blocks merge; a P2 or P3 finding yields `COMMENT`. `INCOMPLETE` (a failed required-reference read or unresolved project rules) is a run status, not a fourth verdict, and carries no merge verdict.

## Report

Start every report, including compact output, with `Scope: base=<base>; sources=<included change sources>; filters=<path filters>; exclusions=<...>; assumptions=<...>; depth=<depth>; verifier=<independent|inline>; references_read: <paths>; finder_passes: <completed>/<required>; partitions: <file/function partitions or ledger link>; limits: <unread checks and verification limits>; cut: <count>`. Use the review-time head, not an earlier branch label. A missing required reference or unresolved project rule makes the run `INCOMPLETE` with no merge verdict.

Give the full report in this order: scope and intent; depth, inspected files/tests and traces; applicable dimensions (`pass`, `concern`, `not-applicable`); verified Findings; significant-path coverage and missing tests; verification evidence and unrun commands; Questions, limits and Spec/contract observations; one or two grounded strengths when present; verdict; applicable external-review learning; and optional high-cost checks. A finding uses stable ID, priority, disposition, changed location, summary, `inputs/state -> failure` scenario, `CONFIRMED` or `PLAUSIBLE` verdict, category, evidence, impact, counterargument and smallest remediation. Add the spec section/excerpt for a spec-driven defect and a confirmation step for `PLAUSIBLE`.

Map every significant changed path to `covered`, `partial`, `uncovered` or `unknown` with evidence. Every `partial` or `uncovered` status must map to at least one missing-test item. Do not report only that coverage is incomplete. Rank gaps by risk and name the path, test level and regression caught. For `unknown`, give the missing evidence and exact check. Write `None` only when grounded coverage is complete.

Deduplicate by mechanism, then sort by P0–P3, category tier (correctness/security/reliability/UI/UX/accessibility before performance/coverage before cleanup/conventions) and CR ID. Before filling a display cap, reserve the highest-ranked finding of each represented category; when the cap is smaller than the category count, keep the highest-ranked representatives. Report cut count, including zero, and further findings by category. The cap never alters verification, coverage or verdict. Validate the [report contract](references/report-contract.md) with `python -I "<skill-dir>/scripts/prepare_review_report.py" --compact`; if Python is unavailable, apply it inline and disclose that limit.

For `--format compact`, emit only the scope line, CR-block Findings, coverage and gaps, and merge verdict. Retain the explicit `Failure scenario` and `Verdict`, essential external questions/learning in scope limits, Spec/contract observations, and any static-only evidence blocks. Compact coverage cannot re-render cut findings. For requested host rendering, use `ReportFindings` only through its actual schema; otherwise report the limit and use text. Say clearly when verification found no findings, distinguishing that from a zero display cap.
