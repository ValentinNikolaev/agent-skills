# Test, optimization and design checks

Read matching sections for tests replacing checked components, optimization claims, refactors or changes to architecture/component ownership. Other triggered checks remain mandatory. See the [shared index](conditional-checks.md) and [provenance](conditional-checks.md#provenance).

## Contents

- [Tests that replace the checked component](#tests-that-replace-the-checked-component)
- [Optimization claims](#optimization-claims)
- [Readability and architecture](#readability-and-architecture)

## Tests that replace the checked component

Apply when an HTTP or handler test builds the application with its own error handler, logger or middleware instead of the production one, and a candidate concerns logging, redaction of personal data (query string, email, token) or the error status.

- Look for a test that runs the production component on the same path. A passing test with the substitute is no evidence for the redaction, logging or status claim, because the substitute decides that effect.
- When an individual test bypasses the relevant effect, state why "the test cannot see the effect". Distinguish that limitation from suite coverage. With incomplete evidence about other tests, leave suite coverage `unknown`. When the relevant suite has been checked and lacks the production path, report a `coverage` finding. Give the concrete scenario, such as an email from the query string reaching the log because the substitute never logs it. Cite the substitution and the production wiring it bypasses.

## Optimization claims

- For a matcher optimization, distinguish absent literals, accepted occurrences, boundary rejections on either side, and a lone eligible occurrence near the end. Also trace the last eligible start near the beginning. How far do folding and indexing continue, and what lookahead can still affect the match? Compare work and exact source intervals, including any suffix or case-fold expansion the matcher supports.
- Check that a claimed speedup compares a baseline and candidate under comparable workload, build/runtime configuration, dependencies, hardware, and cache or warm-up conditions. Read the supplied measurements before accepting the claim.
- Relate the measured workload to the changed production path. Inspect relevant large-input, contention, or constrained-resource cases when a best-case result could hide a material regression; do not demand every hardware configuration.
- Trace observable results, error behavior, ordering, and resource bounds through an optimization. A speed gain does not justify a correctness or security regression. Do not infer overhead from a wrapper or function call alone without evidence about the actual path.
- Missing or incomparable measurements leave a performance claim unverified; they do not by themselves establish a code defect. Record the missing evidence and a bounded comparison in `Questions` or verification limits. Report a finding only for a concrete failure or grounded contract violation, without universal percentage thresholds. Benchmarks and profiling retain the main skill's approval gate.

## Readability and architecture

- Check whether a new conditional was bolted onto an unrelated flow or whether repeated conditionals reveal a missing model, state, policy, or dispatcher.
- Check whether a refactor actually removes branches or concepts instead of moving the same complexity behind another layer.
- Keep feature-specific logic in the module that owns the concept; do not normalize leakage into shared utilities.
- Search for an existing canonical helper before accepting a near-duplicate.
- When the change adds a separate service, handler, adapter, client or worker beside an existing one with an overlapping responsibility, read the architecture description in the project instructions (`CLAUDE.md`, `AGENTS.md` or the architecture document they name) at the reviewed revision, then the existing sibling. Compare owner, inputs, outputs and lifecycle. If the description gives that responsibility to the existing component or limits such components, report a finding that quotes it. Recommend merging into the existing component, or recording the reason for the deviation where the project keeps such decisions: the architecture description, an ADR or the PR description. A stated reason that the description or the sibling code supports settles the point; cite it. Without a description, say so and report the duplication only with a concrete behaviour or maintenance consequence.
- Question pass-through wrappers, gratuitous optional types or casts, and abstractions with no demonstrated use.
- When the change creates unreachable or obsolete code, list the exact elements and impact. Do not propose unrelated cleanup.

Regression example: a PR adds a second webhook handler with its own signature check beside the existing one, while the project's architecture description routes all inbound webhooks through a single handler. Quote the description and name the checks the new handler repeats or omits. A handler for a provider the description lists as separate is the control.
