---
name: code-review
description: Read-only review of local or PR diffs, test gaps, UI/UX, accessibility and Terraform/OpenTofu. Controllers route reviewers. Excludes standalone plans, specs and feedback triage.
---

# Code Review

Discover failure scenarios, then independently verify them. Report confirmed defects and plausible risks with evidence and verification verdicts.

Approve changes that preserve or improve code health. Personal preference and unrelated debt do not block approval.

## Keep execution read-only

Keep reviewed files and Git/PR state untouched. Permitted outputs are a requested report, host rendering and the project integration entry below. When the caller says “do not build, test or run anything”, use [static-only evidence](references/report-contract.md#static-only-evidence) at any depth. Read source, diffs and supplied evidence only. Skip builds, tests, mutants, linters, write-producing scripts and memory updates. Apply helper checks by reading. Narrower caller restrictions keep their stated scope.

Only the controlling session [selects reviewer models](references/model-routing.md) from user preferences or measured defaults and assigns direct finders, verifiers and sweep agents. Workers inherit the assignment and return evidence for sibling verification. Never delegate recursively.

Apart from a requested report, checks must leave the checkout untouched, including dependencies, lockfiles, caches, generated files and test artifacts. Never run plain `go mod tidy`, `go get` or `-mod=mod` against checkout module files. Use `go mod tidy -diff` when supported, or isolate both module and checksum files with `-modfile=<scratch>/review.mod` outside the checkout. See [Go verification](references/review-go.md#verification). Report checks requiring checkout writes as unrun.

Compare checkout state before and after checks. On unexpected writes, stop the check, disclose it and verify against the original revision or captured input. Preserve concurrent changes and exclude reviewer-created lines from PR evidence.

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
- `deep`: use standard coverage, then perform the post-verification gap sweep and apply the vote-retention rule, both in [finder angles and reviewer roles](references/finder-and-verifier.md).
- `delta-small`: on request, follow only the [small-delta procedure](references/delta-small.md) through handoff for review-fix rounds of ≤60 changed production logic lines.

Default to a full, uncapped report. Accept `--max-findings N` (nonnegative integer) and `--format compact` for display only. Reject invalid values. All retained findings and material verification limits inform the merge verdict.

For `findings_file=PATH`, save the [complete uncapped report](references/report-contract.md#findings-file). Return only its path, P0–P3 counts and one line per retained ID with priority, category, location and scenario, including P2/P3 UI, UX and accessibility findings. See [handoff examples](references/review-cost-examples.md).

## Establish scope and intent

Capture the run record as the [run contract](../review-retrospective/references/run-contract.md#capture-records) describes, keeping it in the requested report or existing scope/handoff.

For a fix round, apply the [delta checks](references/conditional-checks.md#review-fix-deltas) once from last reviewed head to new head. Review just the delta and touched functions at the chosen depth. Record sibling outcomes by class and site with the closure evidence, including in compact reports.

Pass [prior decisions](references/review-cost-examples.md#prior-decisions) to both reviewers before a repeat review and [supervise repeat rounds](references/finder-and-verifier.md#supervise-repeat-rounds).

1. Read the project's host-memory entry `code-review-integration` first. Follow [project review assets](references/project-review-assets.md) to verify or discover the project's review material, resolve pointers at the reviewed revision, and record provenance and applicable IDs. Read repository instructions and path-scoped rules. If rules the project names stay unresolved, [stop the round](references/project-review-assets.md#stop-when-rules-cannot-be-read) as `INCOMPLETE` and report it. Do not review without them.
2. Record the root, `git status --short` and starting head SHA. Re-resolve the reviewed branch or PR head immediately before reporting. If it moved, review `<reviewed>..<new>` as a delta in this pass, check the head again and report both SHAs. For a rewritten or re-signed chain, compare the corresponding old and replacement commits with `git rev-parse <sha>^{tree}` for each. State whether the trees match. Carry findings across identical trees, recheck changed paths otherwise. If an object or live head is unavailable, report that limit.
3. Derive intent from the request, issue, spec, [PR description](references/project-review-assets.md#pr-description-source) and tests. Check saved criteria against this work item's latest decision. Pair an external review's head with its request-time description. Resolve conflicts against the dated decision and code. Name the stale artifact or missing evidence.
4. Choose the first verified base in order: caller-supplied base, provider-reported PR base, remote default branch, existing local `main`, `master` or `develop`. Ask if none can be verified.
5. Collect one current-state diff from the merge base to the working tree so committed, staged, and unstaged tracked changes are represented together. Treat every line of an untracked file as added.
6. If the user supplied paths, filter the unified scope to those paths after resolving them inside the repository.

Resolve `<skill-dir>` to this file’s directory. For local Git scope, prefer `python -I "<skill-dir>/scripts/collect_review_scope.py" --compact` with `--base` for a provider-reported base. Its JSON identifies the base, merge base, sources, changed files, hunks and untracked files.

For a remote-only PR, read the provider or CLI diff and its base/head metadata. State whether working-tree changes were excluded.

If the scope is empty, report that and stop. If it is unusually large or contains generated bulk, state the baseline coverage strategy and exclusions; do not imply exhaustive coverage.

## Complete the baseline review first

Perform the useful bounded review before asking about optional, token-intensive work. Standard and deep follow the steps below; quick inspects the hunks and supplied evidence without the broader context expansion. Record coverage limits.

1. Inspect every changed hunk and every non-generated changed path.
2. Review changed and nearby tests before implementation when they reveal intended behavior.
3. Read the complete current file for non-trivial changed logic and public contracts when reasonably sized. For very large or mechanical files, read targeted context, definitions, and callers and disclose the limit.
4. Search callers, implementations, guards, configuration, and nearby tests before claiming missing use, broken contracts, or absent coverage.
5. Exclude generated artifacts as findings targets unless the source change generated them incorrectly.
6. Trace one normal scenario and the highest-risk edge scenario through non-trivial logic. Skip traces for mechanical changes and say why.
7. Apply the [matcher](references/conditional-checks.md#matchers-on-serialized-input) and [classification-boundary](references/conditional-checks.md#classification-boundaries) checks to each new or changed serialized-input matcher or behavior-driving classification, and the [review-fix delta checks](references/conditional-checks.md#review-fix-deltas) once per round for review fixes meeting the risk trigger. Apply the [external-data reader checks](references/conditional-checks.md#readers-of-external-data) to changed decoders and mappers. Trace [numeric limits](references/conditional-checks.md#numeric-limits) and [inserted processing stages](references/conditional-checks.md#inserted-processing-stages) in scope.

At every depth, complete the [per-rule and test/comment passes](references/project-review-assets.md#apply-the-checklist) and the [contract pass](references/project-review-assets.md#contract-and-wire-changes). Quick includes their consumer and rule evidence. Apply them to features, fields, config keys and files added in a delta. A comment budget covers every changed file type that carries comments, such as `.proto`, not only the main language. List the extensions checked.

At standard and deep depth, the coordinator must read [finder angles and reviewer roles](references/finder-and-verifier.md) in full before assigning or performing baseline passes. Apply every finder angle and the specified verification and sweep procedures. A missing or truncated read makes the run `INCOMPLETE` until corrected, even for compact output or zero findings. Never downgrade depth or issue a merge verdict to bypass it.

For effects moved across a mode dispatch, changed compound decisions, or a claim that a test misses a regression or breaks on a safe refactor, apply the [dispatch and test evidence checks](references/dispatch-and-test-evidence.md). Also use them when a changed mock assertion represents a contractual outbound call.

Record paths actually read. Credit a check only after reading its owning reference. A summary does not count. Truncated output establishes only the visible portion. Disclose unread applicable guidance.

Start every report, compact output included, with one scope line: `Scope: base=<base>; sources=<included change sources>; filters=<path filters>; exclusions=<...>; assumptions=<...>; depth=<depth>; verifier=<independent|inline>; references_read: <paths>; finder_passes: <completed>/<required>; partitions: <file/function partitions or ledger link>; limits: <unread checks, reduced coverage, verification limits>; cut: <count>`.

Read applicable [conditional checks](references/conditional-checks.md) for event order, persisted shortcuts, retention, concurrent writers, resumable scans, [service failures](references/conditional-checks.md#external-services-and-fallbacks), [partial writes](references/conditional-checks.md#multi-system-writes), [rollbacks](references/conditional-checks.md#compensation-addressed-by-identifier), [redelivery](references/conditional-checks.md#queues-and-retrying-workers), configuration/bootstrap, [framework test doubles](references/conditional-checks.md#tests-that-replace-the-checked-component) and [status advice](references/conditional-checks.md#advice-text-chosen-by-code-and-state). Include [parallel implementations](references/conditional-checks.md#readability-and-architecture) for added sibling services, handlers or adapters and [dependencies](references/conditional-checks.md#dependencies-and-lockfiles) for additions or upgrades. Read [CI workflow checks](references/conditional-checks.md#ci-workflows) only for changed CI configuration.

Load only the language references needed by changed behavior and its tests:

- Go behavior/tests, or any changed `go.mod` or `go.sum` (including nested modules): [references/review-go.md](references/review-go.md). For manifest/checksum changes, its read-only Dependabot reconciliation is part of the baseline at every depth, including quick; include its outstanding-alert inventory and access limits in verification evidence. This bounded check does not require approval for an optional broad audit.
- TypeScript (`.ts`, `.tsx`, `.mts`, `.cts`), declarations, or related module/build configuration: [references/review-typescript.md](references/review-typescript.md).
- For a new call through Next.js's patched server-side `fetch` to a service that checks request framing, body integrity, or body size, apply the [Next.js fetch checks](references/review-nextjs.md).
- Python: [references/review-python.md](references/review-python.md).
- FastAPI endpoints, dependencies, response models, or streaming changes: also read [references/review-fastapi.md](references/review-fastapi.md) after establishing the installed FastAPI/Pydantic versions.
- PHP or PHP-backed templates: [references/review-php.md](references/review-php.md).
- Terraform/OpenTofu configuration, provider locks, module sources, or CI that selects, plans or applies affected stacks: [references/review-terraform.md](references/review-terraform.md). HCL for another tool does not trigger this guidance.
- Makefiles (`Makefile`, `makefile`, `GNUmakefile`, `*.mk`), shell scripts, hook commands, or CI steps: [references/review-shell.md](references/review-shell.md), including inline commands in configuration files. For CI configuration changes, also apply the conditional CI checks above.

Select references by executed behavior, including inline programs in shell, CI, containers, and templates. Apply each reference to its code and trace cross-language contracts once. Use shared evidence and severity rules and one verdict. Language presence alone does not authorize an audit, dependency installation, formatting fixes, or migration.

Load detailed references only when the changed paths make them relevant and local repository guidance does not already answer the question:

- [testing-patterns.md](references/testing-patterns.md) for JavaScript or TypeScript tests when its Jest, React Testing Library, Supertest, or Playwright examples match the repository's actual tools; otherwise use the local runner and the TypeScript review reference;
- [security-checklist.md](references/security-checklist.md) for web trust boundaries, authentication, authorization, input handling, dependency security, or LLM features;
- [performance-checklist.md](references/performance-checklist.md) for web, database, API, rendering or resource concerns. Apply [optimization checks](references/conditional-checks.md#optimization-claims) to changed matchers and performance claims;
- [accessibility-checklist.md](references/accessibility-checklist.md) for UI behavior diffs at every depth. For each new interactive control, follow shared component styles and record the [adjacent hit-area check](references/accessibility-checklist.md#adjacent-hit-areas) in coverage;
- [observability-checklist.md](references/observability-checklist.md) for production logs, metrics, traces, alerts, and telemetry verification;
- [definition-of-done.md](references/definition-of-done.md) only when the repository defines a completion gate or the user asks for merge readiness.

Repository rules override these vendored snapshots, and any commands or measurements they suggest remain subject to the high-cost approval gate.

## Analyze applicable dimensions

Evaluate only dimensions touched by the change. Mark the rest `not-applicable`.

- correctness, requirements, and data flow;
- error handling, recovery, and partial failure;
- UI/UX and accessibility: visible reasons for disabled actions, surfaced validation failures, truthful control states, explicit list ordering, and reachable recovery paths;
- authentication, authorization, validation, secrets, and privacy;
- concurrency and lifecycle management;
- readability, control-flow simplicity, and dead code introduced by the change;
- public contracts, migrations, architecture, and repository rules;
- deletion, movement, and rename completeness;
- dependencies, lockfiles, and supply-chain boundaries;
- performance and resource bounds;
- edge cases and corrupt or empty external data;
- test coverage and test validity, including contract literals independent of production constants;
- logs, metrics, traces, units, polarity, and sensitive content.

For structural concerns, name the smallest useful move: remove an unnecessary abstraction, make a type boundary explicit, consolidate duplicate branches, separate orchestration from business logic, reuse the canonical helper, or move feature logic to its owning module. A refactor should remove concepts or branches, not merely relocate them.

## Generate candidates, then verify

The finder records every candidate with a nameable failure scenario (stable CR ID, location, category, a concise summary, and `inputs/state -> wrong result or crash`) and preserves it until verification: do not filter, rank by confidence, retract, or replace a candidate with a question during discovery. Grounding is a later pass; a bare preference without a scenario is not a candidate.

When an Agent/subagent tool is available, the top-level coordinator assigns one fresh verifier who did not find the candidates. Give it the diff, relevant files, applicable instructions, intended behavior, and candidate list, without the finder's reasoning or proposed verdicts. This verifier is part of the baseline, not an optional high-cost extension. Without that tool, verify inline after discovery and disclose the lack of an independent reviewer. `verifier=inline` blocks any gate needing independent verification. On Orca: [two-session review](references/orca-two-session-review.md). Quick keeps the verifier within the same hunk-only scope.

Before retaining a finding, apply [the claim check](references/verify-review-claims.md) to its exact public wording, including at quick depth. Establish what this patch makes wrong for a supported caller, or which promised outcome a changed test can lose. Use the same input at base and head. Check the strongest counterexample before assigning an outcome:

- `CONFIRMED`: name the trigger and wrong result and quote the supporting line. Execution is useful but not required when the source trace establishes both.
- `PLAUSIBLE`: name the real mechanism and conditional trigger (timing, environment, configuration, or state), quote the relevant line, and state what would confirm it. Realistic races, nil on error/cold-cache/optional-field paths, partial failure plus retry, boundary off-by-one errors, and regex/allowlist anchor loss remain findings when not disproved.
- `REFUTED`: cite and quote contradicting code, an invariant or type making the scenario impossible, a guard in this diff, or a source trace proving no observable effect, and show that it covers the proposed trigger, not just the normal path. A stronger-sounding counterargument, low frequency, a happy-path test, or lack of reproduction is not refutation.

Keep `CONFIRMED` and `PLAUSIBLE` in Findings with the verdict shown. Questions are only for hypotheses requiring evidence outside the repository, such as production data, database or prompt contents, or undocumented provider behavior. A source-grounded plausible mechanism stays in Findings even if a production sample would help confirm occurrence. Missing local inspection or unrun checks are verification limits, not a reason to park a candidate in Questions. Severity follows the demonstrated impact; uncertainty alone does not raise priority.

Exclude formatter-owned style, generated-file noise, and unrelated debt. An unchanged line inside a touched function is in scope when this change re-exposes its defect or the stated fix should have addressed it; explain that causal connection. Local code that duplicates a capability of a dependency this work item adds is a finding too, not inherited debt. Conventions require the exact quoted rule, its file path, and the violating line; without the quote the finding is rejected as unsupported policy and kept in the audit record, which does not prove a runtime path safe. Quantify impact only when evidence supports the estimate. References retain their technical checks; candidate disposition follows this three-outcome contract.

## Coordinator follow-up on an empty review or measured mismatch

Finish ordinary discovery and verification first. Keep the supplemental brief out of the first-pass assignment. If the result is empty and the patch changes an observable operation, its assertions, or an explicit compatibility promise, use the [counterexample pass](references/quick-review.md) once before reporting. Keep the selected depth and existing agent budget. Reuse the assigned verifier for new candidates, or perform the two roles in order when working inline. Skip this pass for a documentation-only change with no behavioral promise.

When a bounded check already provides numeric expectations and actual results, [compare its rows](references/quick-review.md#observed-numbers) and send distinct mismatches through verification even if another finding exists. Keep previously verified findings, deduplicate by mechanism, and apply display limits only after verification.

## Verify the verification story

- Carry measured budget risks across deltas with their revision, conditions and pending acceptance check until the agreed measurement or owner decision settles them.
- Attribute tests, builds, lint, types, manual checks, screenshots and before/after evidence to their source. Claim execution only for results you observed yourself.
- When behavior-defining data lives outside the repository (prompts, knowledge-base/rule rows, feature flags, remote config), record the source and capture time of any snapshot used as evidence and compare it with edits mentioned in the issue/PR discussion. A snapshot older than a known edit is a verification limit, not evidence of current content. Name the fresh read needed to confirm it; unknown capture time or edit chronology also limits verification.
- Passing tests alone do not establish coverage. Before requesting another test, name the concrete regression it should catch and check whether an existing case already covers it. Prefer the smallest useful extension over a parallel suite. Review added tests for brittle copy assertions and unrelated framework or global behavior using [the conditional test checks](references/conditional-checks.md#tests-and-verification); test counts and new public methods alone do not establish a coverage gap.
- For mocks or stubs on the changed path, identify the real selection, parsing, precedence, or persistence behavior they replace. Cite separate source or execution evidence for that behavior, or mark it unverified; mutation controls on orchestration do not validate a stubbed framework contract.
- Treat a coverage percentage as measured only when a coverage tool produced it for the relevant code.
- Identify the pre-fix behaviour a regression test should reject. When permitted and proportionate to an important claim, run it in scratch against the pre-fix and fixed code. Verify the intended assertion fails before and passes after. Otherwise disclose the unobserved failure.

When execution is permitted, use cheap, targeted read-only checks or isolated scratch controls customary for the repository to verify a material candidate.

Before the verdict, revisit exclusions and assumptions, including supported development configurations. A material unverified assumption precludes `APPROVE`. Name the missing evidence and a concrete check.

## Learn from external review evidence

When third-party findings are supplied, read [external review learning](references/external-review-learning.md) to verify their claims and distinguish reusable improvements from local policy. This remains a read-only assessment unless skill or memory maintenance is already authorized.

When supplied previous runs or new outcome evidence reveal a material miss, false positive, repeated friction, or cost issue, use `review-retrospective` once after the review result. Keep compact output's shape; put any essential learning signal and capsule reference in its scope/limits line.

## Offer high-cost checks only after the baseline report

Do not run token-, context-, time-, network-, or compute-intensive extensions outside the authorized review scope without approval after the baseline report. Existing authorization, repository-required checks, and bounded verification needed to resolve a material finding do not require another permission question. Judge actual scope, cost, and side effects rather than treating a command name as inherently expensive. Optional extensions can include:

- exhaustive repository-wide call-graph or dead-code analysis beyond affected contracts;
- full test suites (except the [CI-equivalent run](references/conditional-checks.md#tests-and-verification) a shared-predicate change needs), full builds, broad mutation-testing campaigns, or coverage generation;
- profiling, benchmarks, load tests, or bundle analysis;
- broad security, dependency-advisory, supply-chain, accessibility, or observability audits;
- external changelog, migration-guide, maintenance, license, or vulnerability research;
- additional sub-agent, model, or council review beyond the baseline finder/verifier and requested deep sweep.

After completing every other report section, list only plausible extensions and give each:

- the proposed check and bounded scope;
- context/token cost and runtime or side-effect cost as `low`, `medium`, or `high`;
- the evidence it could add;
- the potential impact on findings, confidence, or merge verdict;
- a `worth running` or `not worth running` recommendation with one-sentence rationale.

Ask one bundled approval question at the very end only for checks marked `worth running` that lack existing authorization. If none is worth running, say so without asking a question.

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

For the full report, return in this order:

1. scope and intent: the scope line;
2. review depth: files and tests inspected, traces performed, and baseline limits;
3. applicable-dimension summary with `pass`, `concern`, or `not-applicable`;
4. confirmed and plausible findings ordered by priority, each with its verification verdict;
5. actionable changed-path test coverage and a source-qualified disposition per applicable rule ID;
6. verification evidence and commands not run;
7. questions, verification limits and any Spec/contract observations;
8. one or two grounded strengths when present;
9. verdict;
10. when external review evidence was considered, the skill-improvement assessment, distinguishing reusable changes from scoped project or organization memory;
11. optional high-cost checks and, only when warranted, the final approval question.

Use this finding shape:

```text
ID: CR-001
Priority: P1
Disposition: open
Location: path/to/file:line
Summary: <one sentence>
Failure scenario: <inputs/state -> wrong result or crash>
Verdict: CONFIRMED | PLAUSIBLE
Category: correctness | security | reliability | ui | ux | accessibility | performance | coverage | cleanup | conventions
Origin: <for a spec-driven defect: spec section/excerpt prescribing the failing behavior>
Evidence: <quoted relevant line and traced call/data path; rule path and quote for conventions>
Impact: <concrete failure and affected users or systems>
Counterargument: <strongest plausible intentional rationale>
Confirmation: <for PLAUSIBLE: the observation or check that would confirm it>
Remediation: <smallest safe approach>
```

Use this test-coverage shape:

```text
Significant changed paths:
- <behavior or path> — covered | partial | uncovered | unknown — <test file:test name or evidence>

Missing tests, ordered by risk:
1. <P1/P2/P3> <scenario or topic> — path: <changed behavior>; level: <unit/integration/e2e/etc.>; catches: <specific regression>
```

Every `partial` or `uncovered` status must map to at least one missing-test item. Do not report only that coverage is incomplete. If evidence is unavailable, use `unknown`, explain what is missing, and give the exact verification step. Write `None` only when all significant changed paths have grounded coverage evidence.

Deduplicate by failure mechanism, then rank by P0 through P3, category tier and numeric CR ID. At equal priority, correctness/security/reliability/UI/UX/accessibility precede performance/coverage, then cleanup/conventions. Reserve the highest-ranked finding of each represented category before filling spare slots in rank order. If the cap is smaller than the category count, select the highest-ranked representatives. Display selected findings in rank order. Report the number cut, even zero, and a counted “Further findings by category” line. Use [the report contract](references/report-contract.md) and `python -I "<skill-dir>/scripts/prepare_review_report.py" --compact` to validate evidence, rule coverage and the cap. Apply the same checks inline if Python is unavailable and disclose the limit.

For `--format compact`, emit only: the scope line, Findings using the CR block, coverage mapping and gaps, and the merge verdict. Keep the explicit `Failure scenario` and `Verdict` labels in each finding; shorten their values, not the evidence fields. Keep any Spec/contract observations and [static-only evidence blocks](references/report-contract.md#static-only-evidence) with coverage. Put essential external questions or learning assessments in scope/limits. Omit the dimension table, strengths, and high-cost offers or approval questions. Coverage still covers every significant path, but must not re-render cut findings to bypass the display cap. Compact changes presentation, not verification.

If the caller asks for host rendering and a `ReportFindings` tool is exposed, render through its actual schema as [the report contract](references/report-contract.md#host-rendering) describes; if the tool is absent or lacks a field or outcome, report the limit and use the text report.

When no findings remain after verification, say so clearly and retain any coverage or verification limits; distinguish no findings from all findings cut by a display cap.
