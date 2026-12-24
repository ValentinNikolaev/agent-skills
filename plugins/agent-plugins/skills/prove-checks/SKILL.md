---
name: prove-checks
description: Verify that a passing test or CI check exercised its target and could detect the claimed failure.
---

# Prove a Check Can Fail

Assess the claim behind a green test, build, CI job, smoke check or rehearsal. Limit conclusions to the check. Never change production or external systems to manufacture evidence.

## Route precisely

- Use for disputed passes, possible skips or regression tests offered as proof of a fix.
- A diff-wide `code-review` can run one bounded negative control independently.
- Use `monitor-ci` for running GitHub Actions jobs. Assess the completed check here only on request.
- Exclude empty-search interpretation and writing new tests from scratch.

## Identify the claim and signal

1. Name the defect, target case and expected failure signal. Without a specific claim detection is unverified.
2. Record command, revision, configuration, selection, fixture and environment. Independently read back setup changes. Exit status alone cannot confirm them.
3. Check execution. Count named cases or result events when filters or gates might select nothing. Separate skips, cache hits and no-ops from executed passes.
4. Inspect `continue-on-error`, warnings, shell suppression, retries and log parsing. Follow the assertion or artifact through to the job result. Report test detection and CI enforcement separately.

## Run a proportionate negative control

When justified and safe, reproduce the smallest claimed defect in scratch space or disposable input. Preserve the checkout, user changes and other sessions. Establish the fixed pass, run against the defect, then restore and confirm the pass. Keep the same fixture, selection, assertion and environment apart from the one controlled change. Independently confirm the wrong behavior reached the case. A changed source line alone proves little.

Attribute failure to the predicted assertion. For a runtime claim a compile error, setup failure or another test turning red cannot establish detection.

For example, replay the same transfer key after a debit from 10 to 7. A second debit to 4 can return an identical receipt. If both cases reproduce the debit but only the balance test fails, the receipt test missed that defect. Changing the key can trigger the same assertion on a legitimate second transfer. Check the key before crediting the failure.

- Weaken a reached guard's decision. Deleting it can cause unrelated failures.
- Force the losing order for races.
- For remote or irreversible effects use simulation, existing evidence or disclose the missing control.
- Broad mutation campaigns, full suites and costly loops require task authorization.

## Report the evidence boundary

Report the claim, run identity, preconditions, execution evidence, suppressors, control outcome and limits. Classify each named check for this defect and input.

- `PROVEN_DETECTION` — the intended defect triggered the predicted failure and the fixed subject passed.
- `MISSED_DETECTION` — the check executed and passed despite the independently observed defect.
- `BOUNDED_EVIDENCE` — execution confirmed but no safe negative control ran.
- `UNVERIFIED` — setup, execution or signal unclear, including a control that never triggered the defect, an unrelated failure or an unstable baseline.

For a confirmed miss, name the smallest missing observation. If only the suite result is available, leave individual attribution unverified.

For checks that explore inputs or model states, report coverage alongside the detection status. Use `exhaustive` when the run demonstrably visited the entire stated domain or reachable model, `bounded` when exploration stopped at a depth, time, or state cap with work outstanding, and `sampled` for selected or random cases. Give the domain and the observed count or cutoff. If the run record cannot establish coverage, say so. For example, a payment check that catches a lost cent and passes 5,000 random splits supports `PROVEN_DETECTION` with `sampled` coverage.

Separate observations from explanations. For an optional test skipped because a configured dependency path was absent, name the checked condition and any documented way to supply it. Report the skip for this configuration. Machine-wide availability remains unknown without independent verification.
