# Conditional Review Checks

Read matching core checks and follow guide links for other matching change patterns. Apply every triggered section, including across guides.

## Contents

- [Tests and verification](#tests-and-verification)
- [Tests that replace the checked component](#tests-that-replace-the-checked-component)
- [Matchers on serialized input](#matchers-on-serialized-input)
- [Readers of external data](#readers-of-external-data)
- [Classification boundaries](#classification-boundaries)
- [Numeric limits](#numeric-limits)
- [Inserted processing stages](#inserted-processing-stages)
- [Invariants under event order](#invariants-under-event-order)
- [Review-fix deltas](#review-fix-deltas)
- [Persisted shortcuts guarded at write time](#persisted-shortcuts-guarded-at-write-time)
- [Configuration and bootstrap](#configuration-and-bootstrap)
- [CI workflows](#ci-workflows)
- [Build and runtime identity](#build-and-runtime-identity)
- [Recoverable failures and process lifetime](#recoverable-failures-and-process-lifetime)
- [Locking and callbacks](#locking-and-callbacks)
- [Concurrent writers of the same rows](#concurrent-writers-of-the-same-rows)
- [Resumable scans and pagination](#resumable-scans-and-pagination)
- [Optimization claims](#optimization-claims)
- [Readability and architecture](#readability-and-architecture)
- [Dependencies and lockfiles](#dependencies-and-lockfiles)
- [Web UI and accessibility](#web-ui-and-accessibility)
- [Advice text chosen by code and state](#advice-text-chosen-by-code-and-state)
- [Queues and retrying workers](#queues-and-retrying-workers)
- [Multi-system writes](#multi-system-writes)
- [Compensation addressed by identifier](#compensation-addressed-by-identifier)
- [Dependency injection and registries](#dependency-injection-and-registries)
- [External services and fallbacks](#external-services-and-fallbacks)

## Tests and verification

- Prefer behavior assertions over implementation-detail assertions that break during safe refactors.
- Identify the change-owned regression each added or requested test distinguishes. Search nearby coverage first; prefer extending an existing case or parameterizing equivalent inputs over duplicate suites. Keep separate cases when they exercise different failure paths. Similar setup alone does not establish redundant coverage.
- Follow repository policy for human-facing messages and translations. Unless exact wording is an explicit contract, prefer dynamic values, links, conditional content, formats, and escaping over literal greetings, subjects, footers, or translated sentences. Preserve exact checks for contractual bytes, stable error codes, and security-sensitive transformations.
- Keep tests scoped to behavior owned or changed here. Do not request tests of unrelated application-wide defaults or established framework guarantees unless the changed integration can break them. Flag brittle or redundant assertions only with a concrete maintenance cost or coverage weakness, not a target test count.
- In locale, configuration, or platform matrices, distinguish exercising each variant from proving variant-specific behavior. Shared data assertions can pass while a fallback masks a missing variant; record that limit unless the missing distinction violates the accepted contract. Any proposed discriminating check must respect repository test policy rather than automatically adding exact human-facing strings.
- For a bug fix, identify the regression test that fails without the fix and passes with it; if absent, name the exact missing scenario.
- Check happy path, the highest-risk edge case, and meaningful error or partial-failure behavior introduced by the change.
- Mock system boundaries such as databases, clocks, filesystems, and remote services; do not mock the business logic under test without a repository-specific reason.
- Check that asynchronous failures are awaited and asserted rather than silently swallowed.
- For timeout or deadline assertions, require a forced slow path; use the language-neutral [deadline test guidance](testing-patterns.md#test-anti-patterns) with the repository's runner.
- Distinguish `not run`, `unknown`, and `not covered`; they are different claims.
- When a change alters a shared predicate, safety rule or default that tests may pin (an address or URL filter, an error mapping), the author runs the project's full CI test command, not only the touched packages, and `git grep`s the tests, wire expectations and golden files for the literals that fix the old behavior. The reviewer repeats the full run once before the verdict, in a scratch copy outside the checkout, when execution is permitted and the project defines the command; static-only and caller restrictions win. A subset run cannot show that a test elsewhere does not pin the old behavior: report an unrun full suite as a verification limit, never as a pass. This repository-required check needs no extra approval.
- Compare the change's size and reach with the assignment. Name each extension beyond it and each cut to test data (fixtures, golden files, expected-difference lists, table rows) with its reason; an unexplained cut to oracle data is a `coverage` candidate.

## Tests that replace the checked component

See [Tests that replace the checked component](conditional-test-and-design.md#tests-that-replace-the-checked-component).

## Matchers on serialized input

- For each new or changed substring, prefix, or regex matcher on a serialized form (DSN, URL, query string, JSON, header, error text, or log line), identify the key or structural position it is intended to detect.
- Construct at least two concrete inputs: one adversarial input with the pattern inside a value instead of the intended key or position, and one with the pattern in the expected position. For example, a query-key matcher for `mode=` must distinguish `note=mode=admin` from `mode=admin`. Use inputs accepted by the actual format and reachable caller, accounting for decoding or normalization before matching.
- Trace or execute both inputs through the changed matcher and its consumers. Record each input, expected branch, actual branch, and supporting source trace or execution evidence. Report the matcher if either input takes the wrong branch, with the resulting behavior and affected path.
- Never mark a matcher verified from the happy path alone. If either case cannot be verified, retain that limit in the report and name the missing check.

## Readers of external data

For each changed decoder, mapper or reader of data another system produces (API response, webhook, event, stored snapshot), list the fields it reads. For every field, trace these inputs to the result the consumer gets: the key in another letter case; absent; `null`; empty string; `{}` or `[]`; a string where a number is expected and the reverse; a value outside the range or closed set. Name the intended outcome per input (zero value, rejection, skip, error) and compare it with the old reader: a value the old code rejected and the new code reads as a zero value turns a fail-closed path into a silent default. A path or key built from the incoming key as received and tested with `==`, `HasPrefix` or a map lookup misses the same key in another case; normalize before matching or exercise both. A fixture of well-formed documents covers none of these states; require one test row per state the contract admits.

## Classification boundaries

For changed error/status tables, apply the [contract pass](project-review-assets.md#contract-and-wire-changes). Trace who supplied each refused value before choosing a status for the caller.

- For each new or changed classification that drives different behavior (such as retryable versus final, decode versus transport error, or 4xx versus 5xx), list concrete inputs on both sides of each boundary and their expected classes under the repository's contract. Trace the resulting behavior, not just the assigned label.
- Include cases where the same error type or message can arise from different causes. For example, `unexpected end of JSON input` can describe a truncated transfer or a complete but malformed body; the shared message alone does not establish the cause.
- Identify the discriminating signal available to the classifier, such as declared length versus bytes received, completion status, HTTP status, or a typed transport error. Where the contract distinguishes transport from decode failures, a body shorter than its applicable declared length belongs on the transport side, while a complete malformed JSON body belongs on the decode side. Derive retryable versus final behavior separately from repository policy. If no reliable signal is available, state the ambiguity and missing evidence instead of assuming the message distinguishes the causes.
- A boundary finding must name the discriminating signal, concrete inputs and expected class on each side, and the actual misclassification. Keep this evidence in the finding so remediation preserves the opposite case instead of simply flipping the classification.
- For an alert or audit exclusion, compare the effective event predicate with the routine operations named in the change. Verify that administrative and destructive events outside that scope still reach the detector.

## Numeric limits

For each numeric limit in a comment, PR description or UI text about the changed behavior, find the enforcing code. Identify the measured value, unit (bytes, code units or code points for text) and inclusive or exclusive endpoint. In a regex, identify the atom governed by `{n,m}` and count any literal prefix or suffix outside it. Trace the full input at N and N+1, adding N-1 for an exclusive maximum. Request the missing boundary pair if existing tests do not distinguish acceptance from rejection.

When a provider or downstream API requires a bounded integer, check integrality and both range endpoints independently. Trace an unsupported value past any module or serialization defaults to the point where it is rejected or changes behavior.

## Inserted processing stages

See [Inserted processing stages](conditional-runtime-state.md#inserted-processing-stages).

## Invariants under event order

See [Invariants under event order](conditional-runtime-state.md#invariants-under-event-order).

## Review-fix deltas

See [review-fix deltas](review-fix-deltas.md) for triggers, scope, checks and examples.

## Persisted shortcuts guarded at write time

See [Persisted shortcuts guarded at write time](conditional-runtime-state.md#persisted-shortcuts-guarded-at-write-time).

## Configuration and bootstrap

See [Configuration and bootstrap](conditional-build-and-dependencies.md#configuration-and-bootstrap).

## CI workflows

See [CI workflows](conditional-build-and-dependencies.md#ci-workflows).

## Build and runtime identity

See [Build and runtime identity](conditional-build-and-dependencies.md#build-and-runtime-identity).

## Recoverable failures and process lifetime

See [Recoverable failures and process lifetime](conditional-runtime-state.md#recoverable-failures-and-process-lifetime).

## Locking and callbacks

See [Locking and callbacks](conditional-runtime-state.md#locking-and-callbacks).

## Concurrent writers of the same rows

See [Concurrent writers of the same rows](conditional-runtime-state.md#concurrent-writers-of-the-same-rows).

## Resumable scans and pagination

See [Resumable scans and pagination](conditional-runtime-state.md#resumable-scans-and-pagination).

## Optimization claims

See [Optimization claims](conditional-test-and-design.md#optimization-claims).

## Readability and architecture

See [Readability and architecture](conditional-test-and-design.md#readability-and-architecture).

## Dependencies and lockfiles

See [Dependencies and lockfiles](conditional-build-and-dependencies.md#dependencies-and-lockfiles).

## Web UI and accessibility

See [Web UI and accessibility](conditional-ui-and-advice.md#web-ui-and-accessibility).

## Advice text chosen by code and state

See [Advice text chosen by code and state](conditional-ui-and-advice.md#advice-text-chosen-by-code-and-state).

## Queues and retrying workers

See [Queues and retrying workers](conditional-runtime-state.md#queues-and-retrying-workers).

## Multi-system writes

See [Multi-system writes](conditional-cross-system.md#multi-system-writes).

## Compensation addressed by identifier

See [Compensation addressed by identifier](conditional-cross-system.md#compensation-addressed-by-identifier).

## Dependency injection and registries

See [Dependency injection and registries](conditional-build-and-dependencies.md#dependency-injection-and-registries).

## External services and fallbacks

See [External services and fallbacks](conditional-cross-system.md#external-services-and-fallbacks).

## Provenance

Selected recoverable-failure, locking, and comparative-measurement topics are
adapted and rewritten from [Mte90/linus-torvalds-skill at commit
`97625cb16eaa6061e02832a33ccf56440252d41f`](https://github.com/Mte90/linus-torvalds-skill/blob/97625cb16eaa6061e02832a33ccf56440252d41f/linus-torvalds-skill/SKILL.md),
published under [CC0-1.0](https://github.com/Mte90/linus-torvalds-skill/blob/97625cb16eaa6061e02832a33ccf56440252d41f/LICENSE).
The repository's evidence, severity, scope, and approval rules govern these checks.
