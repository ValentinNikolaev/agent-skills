# Conditional Review Checks

Read only the sections that match the changed languages or change patterns.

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

Apply when an HTTP or handler test builds the application with its own error handler, logger or middleware instead of the production one, and a candidate concerns logging, redaction of personal data (query string, email, token) or the error status.

- Look for a test that runs the production component on the same path. A passing test with the substitute is no evidence for the redaction, logging or status claim, because the substitute decides that effect.
- Without such a test, report a `coverage` finding: "the test cannot see the effect". Give the concrete scenario, for example an email from the query string reaching the log or the response because the substituted handler never writes it. Cite the substitution and the production wiring it bypasses.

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

When a patch inserts or moves a filter, trim or normalization stage, write down the stage order. For each downstream stage, trace which values, offsets and surrounding context it reads and which the earlier stage changed. If a reader uses a position to find a contextual cue, record the lookup and decision at both the original and the shifted position. Include the stage order and these observations in coverage even when they clear the change. Verify any claimed regression with a concrete synthetic input and the observable output before and after the change. For masking, follow the decision through the redacted output and identify any value left visible.

## Invariants under event order

Apply when changed code groups, merges, deduplicates, or assigns ownership to identities, anchors, leases, chains, or equivalent entities. State the promised invariants from the contract, then trace creation-order permutations, concurrent first writes, and entry through a stale or left-behind handle. Track which identity each read and write uses, including conflicting winners and write-once records; a stable key on one path does not prove that all paths converge. Report the concrete order that breaks an invariant, with the normal order as a control.

## Review-fix deltas

When the caller selects [delta-small](delta-small.md), use its eligibility check and procedure first. The following passes apply to ordinary review-fix deltas.

- New features, proto fields, config keys and added files trigger the [per-rule, test/comment and contract passes](project-review-assets.md#apply-the-checklist) on their delta scope, including additions accompanying otherwise mechanical fixes.

- Trigger a review-fix delta when fixes change the behavior of concurrent code, transactions, storage/cleanup, retries, or UI interactions (button enabled/visible states, validation and error feedback, dialog step order, or selection/list ordering). One delta review covers all fixes of one review round, from the last reviewed head to the new head, not one review per push; intermediate pushes accumulate until the round is ready.
- Pure constant changes (timeout or limit values) without surrounding logic changes, renames, and behavior-preserving moves need no delta review; list them in one line instead.
- Pin the last reviewed head and new head and read only their delta diff plus the functions it touches, not the whole PR again. Map each fix to its finding and decision boundary. If the prior head is unavailable, disclose that the delta cannot be verified and request the missing revision or diff; do not silently substitute a full PR review. Record the new head as reviewed only after completing the round's delta checks.
- Re-review those hunks with the serialized-input matcher and classification-boundary checks above wherever applicable. A small corrective diff still needs both sides checked.
- For each fix, verify the cited scenario and at least one concrete input on the opposite side of every boundary it touched, including different causes that share an error type or message. Record expected and actual branches or classes for both sides, their discriminating signal and any unverified side.
- For each newly handled class or state, name its siblings at that site (e.g. cancellation/deadline, refused/unknown) and trace the same class at neighbouring sites (e.g. both sequential steps). Record each as handled / not handled / not reachable with source or test evidence. Mark insufficient evidence unverified. Report a reachable unhandled sibling that violates the contract. Recommend extending the condition and adding the missing test-table row.
- For UI fixes, trace valid, malformed, and empty input through the changed control state, visible explanation, and recovery/cancel path. Read the accessibility checklist for these touched functions; a parser fix can enable Save while leaving errors silent or later dialog steps unreachable.

Before/after examples:

| Fixes since the last reviewed head | Before | After |
|---|---|---|
| One round pushes a retry guard, a transaction rollback fix, then a cleanup ownership fix | Three reviews, each re-reading the original PR | One delta from reviewed head A to final head D; read changed hunks and touched functions, checking both sides of changed boundaries |
| Only `timeout = 10` becomes `timeout = 12`, a symbol is renamed, and a helper moves unchanged | Another delta review for mechanical fixes | One line: `No delta review required: timeout constant, rename, behavior-preserving helper move.` |
| A timeout edit also changes the retry condition from `remaining >= cap + reserve` to `remaining >= cap` | Treat the small edit as constant-only | Delta review required: retry logic changed; trace the timeout and the reserved follow-up in the touched function |
| A fix accepts other Jira project keys, changes Save's disabled predicate, and reorders confirmation steps | Skip re-review because no storage or concurrency changed | One UI delta review: trace a valid key, a board URL, malformed/empty input, feedback, and cancel/back transitions through the touched functions |

## Persisted shortcuts guarded at write time

Apply when the change writes or trusts a persisted shortcut: a stamped attribute, cached ID, memoized decision, coverage journal, watermark, checkpoint, or "already processed" marker used to skip a fallback, recheck, or scan. Also apply when retention, cleanup, or erasure changes the lifetime of the underlying data while the marker survives.

- Trace the full lifetime: write the value while the condition holds, let that condition change through lapse, cancellation, revocation, migration, retention, cleanup, or erasure, then make a better answer or recoverable history available elsewhere. Inspect every read path for revalidation, re-derivation, or invalidation before trusting the shortcut. Check whether deleting covered data also invalidates the marker that claims it exists; preserve any intentional erasure policy when considering re-reads.
- Distinguish "found something" from "found a currently valid answer". A non-empty set of obsolete or canceled records can suppress the fallback even when none satisfies the current requirement.
- List each path that returns the result, including immediate hits, polling and the response after a successful write. For each, locate the last policy check and the read or return it protects. Trace a revision change between them and an unchanged revision that must still serve the valid result.
- If a diff comment or commit message names the hazard the write guard avoids, verify that the guard's protection lasts as long as the persisted value can be read. A correct write-time check alone does not establish lifetime safety. Cite the write, changed condition, shortcut read, and skipped fallback in a candidate; preserve the normal case where the cached answer remains valid.

For example, a saved lookup key selects eligible record A. A later becomes ineligible while replacement B becomes available. A still has non-empty obsolete child records, so a reader treats A as found and never runs the broader lookup that would discover B. Check the invalidation and read-time validation paths before concluding the stale shortcut is reachable.

Regression example: retention drops an old event partition but leaves its interval in a coverage journal. Retention is later raised while the source still offers that history; the rescan subtracts the journal intervals and never restores the missing events. Trace deletion, surviving coverage, and the skipped read. A control that invalidates the deleted interval makes it eligible for collection again.

## Configuration and bootstrap

- Identify application-wide defaults changed alongside a narrow feature. When they can be rolled back independently, recommend a separate atomic commit consistent with repository policy; commit organization alone is not a runtime defect.
- When a diff changes configuration loading or startup, trace the effective value from its supported sources through the framework loader to every changed consumer or writer. Check source selection and precedence, including environment-specific files, overrides, and cached configuration where reachable. Read the installed loader or existing contract tests instead of assuming a direct dotenv parser matches framework bootstrap.
- Distinguish absent, empty, and explicitly supplied values. Check whether a value captured at container creation, image build, or process start shadows a file changed later; writing a file does not update an existing process environment or cache.
- When startup validation guards a runtime check, compare their exact inequalities and effective inputs, including elapsed time, reserves, units, and rounding. Exercise the accepted boundary at runtime; validating a total duration does not establish that the remaining duration can satisfy the same budget.
- For initialization that writes secrets or other durable state, verify that the existence check and writer use the same effective source and target. Trace a normal first start, preservation of existing state, and the highest-risk supported override or restart path. Do not generate or expose real credentials during review.
- Treat removal of a configuration input as a compatibility change. Check existing callers, Compose/CI declarations, documentation, and tests for users supplying that input. Separate a demonstrated break from a maintainer's preference for how optional settings are presented.
- Do not exclude a supported path solely because the environment is for development or the variant was absent from the happy-path fixture. If support or reachability is uncertain, state the evidence needed rather than inventing a defect or assuming safety. Keep this trace scoped to changed behavior; it does not require a deployment matrix or broad framework audit.

Regression example: startup accepts `budget <= handler_deadline`, but each message requires `budget <= handler_deadline - elapsed`. With both configured to 10 seconds and positive setup time, every message is refused. Compare a boundary input with one that leaves sufficient setup margin; merely changing `<=` to `<` need not reserve enough time.

## CI workflows

Load this section only when `.github/workflows/` or other CI configuration changes.

- **Concurrency and event data:** GitHub Actions' default concurrency queue keeps one pending run and replaces it when another arrives, even with `cancel-in-progress: false`. Trace one running run, a pending run, and its replacement. If each carries event-scoped data such as a push's `before..after` range or a payload, identify what the replaced run loses and whether a surviving run reconstructs it. Evaluate `queue: max`, a per-SHA group, or no group against the required serialization and data retention. Verify the target host's support and queue limits before recommending an option; do not bake project-specific availability into this skill. See [GitHub's concurrency semantics](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency).
- **Branch/ref regexes:** Test against actual names from `git branch -r` in the repository under review, mapping remote names to the branch or full-ref form the workflow receives. Include relevant matching and non-matching names; do not validate solely against the author's naming convention. If refs are missing or stale, disclose that evidence limit.
- **Structured payloads:** Trace free-text inputs into JSON or YAML assembled with interpolation, heredocs, or `echo`. Try quotes, newlines, and field-like text to expose invalid serialization or injected fields. Prefer a structured builder such as `jq --arg` or `gh api -f 'key[sub]=value'`, with proper shell quoting, and check the resulting structure locally without sending the payload.
- **Owner verification:** When a proposed fix can only be verified through external side effects, such as `repository_dispatch` to another repository, flag the finding and required verification for the workflow owner. Do not recommend blind edits or trigger the external action as a review probe. State what can be checked locally and what evidence the owner must supply; do not hard-code project-specific ownership here.

## Build and runtime identity

- For configuration written during a build, installation, or privileged setup, trace the writer's user, home directory, configuration scope, and file ownership through to the actual runtime reader. Check user switches, service accounts, changed UID/GID values, and mounted paths where the diff uses them. A successful command as root does not establish that a later unprivileged process sees the setting.
- Verify the effective value as the intended reader, using the real tool's configuration-origin output or a narrow isolated probe when available. Distinguish configuration visibility from permission to read it; do not treat build success or a setup-user assertion as runtime coverage. If the reader cannot be inspected, retain the material assumption as a verification limit.
- Scope trust and permission exceptions to the resources the changed path needs. For example, Git's global configuration belongs to the executing user, while system configuration can serve multiple users; choose deliberately and constrain `safe.directory` to a verified repository path rather than trusting every mounted repository. Do not prescribe system-wide configuration for tools whose contracts differ, and separate an ineffective setting from an independently demonstrated security failure.

## Recoverable failures and process lifetime

- Trace `panic`, assertions, fatal logging, and process exits reached by external input or expected operational failures. Establish whether the failure stops one operation, a worker, or the whole service, and whether callers can still recover.
- Check the actual runtime and framework recovery boundary before claiming a process crash. A raised exception or panic may be caught and translated into the intended response; a fatal exit may bypass that boundary and cleanup.
- Distinguish a recoverable request or dependency failure from a broken internal invariant that makes continued execution unsafe. An intentional fail-stop policy is not a defect without evidence that the condition should be recoverable or the termination violates a reachable contract.

## Locking and callbacks

- Identify the synchronization primitive and its actual semantics. Trace nested calls and callbacks made while a lock is held for reacquisition of the same non-reentrant lock, including indirect calls through another module.
- For every lock, lease, or advisory lock, list values read before acquisition and consumed afterward. Revalidate each under the lock, or prove an immutable/versioned invariant makes reuse safe; serializing the write alone does not refresh its inputs. Compare comments claiming a lock or transaction is held with actual statement order, including helper calls and the transaction handle used.
- Compare acquisition order on reachable overlapping paths when multiple locks are involved. Demonstrate the wait cycle and execution context before reporting a deadlock; different lock order alone is insufficient if the paths cannot overlap.
- Check blocking I/O, waits, and callbacks inside a critical section against the primitive, callback contract, and execution context. Do not forbid all callbacks, timer locks, or blocking operations under every kind of lock.
- Check release and ownership on success, exceptions, early returns, and cancellation. Consider reentrant locks, calls made after unlocking, and established ordering as possible mitigations; prove that the proposed remedy preserves the protected state.

## Concurrent writers of the same rows

- For each table the diff writes, list every writer of its rows or storage, including background retention, cleanup, erasure, rescans, and retries. Search beyond the changed files to identify writers sharing those rows.
- When deployed versions can overlap on a cache or queue, include the previous binary and its draining workers at the first new revision. Check which version can claim work, remove a current result or serve a superseded one. Compare operation before the revision changes and after the old workers stop. Cite any rollout gate that enforces that order.
- Interleave each pair across read → decide → write. Check that the lock protecting a dependent write also protects its read: for example, read with `FOR UPDATE`, or acquire the shared advisory lock before reading. Verify that all writers participate; a lock acquired only after computing a replacement leaves stale state. An atomic conditional update or version check may instead reject the stale write.
- Trace `SKIP LOCKED` claims against writers that saved an earlier copy. Skipping a currently locked row does not protect a committed claim from a later stale replacement. Include deletion of storage used by in-flight work: identify what happens to pending writes and retries when a partition or equivalent storage disappears.
- Report only with a concrete interleaving: writer identities, the reads and lock boundaries, commit order, and the resulting lost update, resurrected state, or stranded work. Different lock usage alone is insufficient.

Regression examples: a cleanup job reads a pending row without a lock; a worker claims it with `FOR UPDATE SKIP LOCKED` and commits; cleanup then acquires a lock and saves its old copy, undoing the claim. Reading under the shared lock or rejecting a stale version prevents that overwrite. Separately, a worker reads a task targeting partition P; retention drops P; each insert retry targets missing P until attempts run out. Verify coordination with in-flight work or an explicit terminal outcome before claiming the task is stranded.

## Resumable scans and pagination

- Prove each nonterminal iteration advances the cursor without skipping eligible rows. Use the smallest permitted page/work cap and the maximum number of equal sort keys; if ties are unbounded, use more tied rows than fit in one page. Trace the last emitted key, next predicate, and checkpoint after interruption.
- Pin pages to a snapshot or an insertion-monotonic key with a stable tie-breaker. Business timestamps can be preceded by late or backfilled rows. Verify actual insertion/visibility ordering and the scan contract; a generated ID or captured timestamp maximum alone does not prove that later-visible rows cannot fall behind the cursor.

Regression examples: with cap 1, rows A and B share timestamp T; resuming with `timestamp >= T` repeats A forever, while `timestamp > T` loses B. A `(timestamp, unique_key)` cursor handles ties but still misses a later insertion dated before T. A snapshot can cover the initial population; an insertion-ordered continuation must pick up later eligible rows under the supported contract.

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

## Dependencies and lockfiles

- Confirm a new dependency is needed instead of an existing project or standard-library facility.
- When this work item adds or upgrades a dependency, in this diff or in a sibling PR or shared-library change the task names, read what it exports at the resolved version. Search the repository for local helpers with the same purpose, including unchanged ones. A local duplicate of a capability the dependency now provides is a finding in this review. For example, a local URL-redaction helper stays in use while the shared library added for the task exports one. Do not set it aside as inherited or pre-existing debt: this work made the duplicate removable, and the two implementations can drift. Compare behaviour before recommending the replacement. When the copies differ in masked fields, error handling or edge inputs, name the difference and set the priority by its impact. Equivalent copies are `cleanup`, P3 by default. A dependency this work item does not touch keeps the ordinary unrelated-debt exclusion.
- Review manifest and lockfile changes together. Check unexpected transitive additions, source or registry changes, install scripts, and hand-edited lockfile patterns.
- For a new or upgraded client on a changed path, read the installed library implementation at the resolved version (module cache, `node_modules`, or equivalent), including the failure paths the caller relies on. Follow deadline cancellation and cleanup, empty or non-JSON error decoding, and error-value truthiness versus HTTP status through to the caller; use the [external-service checks](#external-services-and-fallbacks). Record the version and source locations. If the installed source is unavailable, disclose the unverified contract instead of inferring it from an API name or type.
- When a pin changes (bump, repin, or a branch pin replaced by a release), compare the previous and resolved versions of each dependency function or DTO field that a caller in the diff or repository still uses: doc comments, field comments, constants, limits and enums. Look for a changed default, a changed meaning of a zero, nil or omitted argument, and a new cap or refusal. Check every caller that passes such a value against its own contract (endpoint name, README, comment) at the new default. A contract-visible change is a finding, P2 when behavior or data scope shrinks silently, not an open question for the author. A test that fakes the dependency cannot show it.
- For an upgrade, identify behavior and migration risk from repository evidence first. Offer external changelog or advisory research as a high-cost follow-up when it could change the verdict.
- Do not run installs, audits, or lifecycle scripts merely to inspect the diff. Require the normal authorization and cost gate.
- Treat a green install as insufficient evidence; relevant behavior still needs tests.

Regression example: a client deadline expires, then its installed cleanup path interprets a zero cleanup timeout as an unbounded background context. A slow cancellation request holds the caller past its deadline. Trace that branch and configuration; a separately bounded cleanup path is the control. Do not assume zero means disabled or immediate without reading the resolved implementation.

Regression example: a repin changes the documented default of a backfill call from “since the account was created” to “180 days when no window, from or period is given”. An admin endpoint named “all history” still sends a nil `From`, and its tests use a fake client. Compare both doc comments with the caller’s arguments; sending the period that means all history is the control.

## Web UI and accessibility

- Check native semantics, keyboard reachability, visible focus, form labels and errors, heading order, image alternatives, and focus behavior for dialogs or dynamic content touched by the change.
- For modals with variable content, verify that content and actions remain reachable on short viewports and at zoom: inspect maximum height and scrolling, including long errors, summaries, and narrow-screen wrapping. Compare sibling dialogs in the repository and identify the concrete clipping or unreachable action; a desktop screenshot alone is insufficient.
- Check authorization and validation on the server even when the UI hides or disables an action.
- Treat automated accessibility tools, browser audits, screen-reader passes, screenshots, and visual regression suites as high-cost follow-ups unless the user already requested them.

## Advice text chosen by code and state

Apply to UI screens and reports that show a status or state next to advice, a banner or a hint selected by an error code.

- Enumerate the reachable (code, state) pairs, not the codes alone. For each pair, check that the text does not promise a retry on a terminal state ("will be retried" beside a final failure), does not contradict the label next to it, and does not instruct the reader to act on a page that is only a log.
- Verify every promise the text makes (what the step will close as, what will be retried, when) against the service code that performs it, not against the name of the code or a comment.
- Evidence for a finding: a (code × state → text) table for the changed mapping with the contradictory row marked, and the service location that decides the actual outcome.

## Queues and retrying workers

- Derive acknowledgement and retry semantics from the actual queue framework and repository policy.
- Distinguish malformed messages that should be discarded or dead-lettered from transient processing failures that should retry.
- Check whether a swallowed error can acknowledge incomplete work.
- Verify idempotency under redelivery and concurrent delivery for the same entity. When a changed decision can run again for the same attempt, carry the first delivery's persisted state into the second. Vary any relevant input that can change between deliveries, such as a recovered dependency. Check for repeated decisions or effects on the same attempt and preserve the behavior of a genuinely new attempt.
- Check retry limits, poison-message handling, visibility or lease renewal, and partial side effects.

Do not assume one platform's convention, such as returning `nil` or an error, applies to another worker runtime.

## Multi-system writes

- Trace database, queue, cache, and external API effects in execution order.
- At every failure boundary, determine whether state rolls back, remains intentionally partial, or converges through an idempotent retry. After a committed effect, step through each subsequent failure separately. Record the surviving local and external state, skipped effects, caller result, and the actual worker or process that can recover the original operation. Verify that its next read or claim selects that state and that recovery preserves already completed effects. Treat the hand-off, compensation, or escalation itself as fallible: trace its error branch through the caller and verify that failure reaches a retrying or alerting path.
- Trace every refusal or early return, including a disabled feature flag, validation failure, conflict, or 503/409 response, and list side effects already committed before it. Irreversible request effects, including identity pins, external calls, and durable inserts, must follow every refusal decision for that request. A refusal after committing such an effect is a defect; identify both, distinguishing unrelated audit records from the requested effect.
- On resume/retry paths, trace every operation argument sent to an external call to the persisted record. New request values must not replace the recorded subject, owner, destination, or other operation input; a stale entry handle can now identify a different entity. If an argument is derived, prove the derivation uses the persisted record.
- An optional or side path placed before the primary call on a request path must preserve the caller's deadline for the primary operation. Trace its maximum wait, retries, and cancellation/cleanup; a best-effort label or swallowed error does not bound how much of the caller's budget it consumes.
- Look for orphaned records, published events for rolled-back data, dangling references, and retries that duplicate completed steps.
- Verify that readers cannot observe an invalid intermediate state when operations overlap.

Regression examples: an endpoint commits a new record, then checks a disabled feature flag and returns 503; the caller sees refusal although the write survives. Move the refusal ahead of the mutation or prove rollback before returning it. Separately, optional enrichment waits out the shared deadline before invoking the primary operation, so that operation always starts canceled on the slow path. Check that skipping or bounding enrichment actually preserves the primary operation's required budget.

Regression example: response composition moves after a handler has changed an account and buffered its reply. Composition fails, then the escalation call fails too; its helper only logs and returns a handled sentinel. The caller discards the buffered reply and skips its processing-error fallback, leaving neither a reply nor an escalation. Force both failures and trace the returned status into the caller; the clean control propagates the escalation error to recovery and reserves the handled result for successful escalation.

## Compensation addressed by identifier

Apply when the change adds a rollback, restore, revocation, cancellation or compensation addressed by an identifier (user, request, registration) rather than by the exact record or version it undoes.

- Check that the action applies only while its target is still the same and current: no newer request for the same identifier has started or finished since, whose state the compensation would overwrite. Trace the guard (version, request ID, owner column, conditional update) from the read to the write; a matching identifier alone does not prove ownership.
- Trace a repeated compensation (a retry after a crash or timeout) and two overlapping compensations for the same identifier. Each must be idempotent or refused, never applied twice or over the newer request's state.
- For a failure part-way through the compensation, apply the [multi-system write checks](#multi-system-writes) and record the surviving state.
- Evidence for a finding: two requests on one identifier, the execution order that lets the older request's compensation overwrite the newer one, and the resulting state. The same order with no newer request is the control.

Regression example: deletion request A for user U fails and schedules a restore of U. Request B for U starts before the restore runs; the restore, keyed only by U's ID, undoes B's changes. A restore conditioned on A still being U's latest request leaves B intact.

## Dependency injection and registries

- Compare new bindings with the repository's established container or registry pattern.
- Search all implementations and consumers before claiming a missing or duplicate binding.
- Verify interface-to-concrete registration, lifecycle ownership, and test replacement behavior.
- Treat framework-specific constructs as evidence only after reading nearby working registrations.

## External services and fallbacks

- When a change makes a remote request for each item, trace one item and the largest supported input through the real client. Account for chunk size, retries and concurrency where they affect the call count, quota window or deadline. A worker limit bounds simultaneous calls and can still exhaust a total request allowance. If the input has no established upper bound, use a reachable example. Cite the contract and input that produce the failure.
- Before recommending a batch operation, check what the provider implements and what the target deployment and selected client can use. Check that a batch returns the required items and preserves the caller's partial-failure behavior. An operation found only in a newer release is a rollout dependency. A bounded per-item path that meets the contract is a valid control. Identify unavailable version or limit evidence explicitly.
- Separate expected absence from timeouts, authentication failures, malformed responses, and service outages.
- When a fallback decision survives pagination, retries, or a capability refresh, follow the evidence for its cause from the deciding branch through any retained state or response metadata to the caller-visible explanation. Test the same continuation after a capability change with and without an actual refusal. A narrower scope can persist for both. Each explanation needs evidence from its own path.
- If a transport adapter parses a bounded response, inspect the resolved decoder for independent limits on count and size. Follow each rejection through exception translation to the caller-visible status. Compare a normal response carrying the same application metadata.
- When a fallback returns the caller's own input (return the resolved value if present, otherwise the input), follow later equality and ownership checks against that input. On the fallback branch they are vacuous unless provenance is preserved and checked: fallback equality proves no resolution or ownership. Trace an unresolved input and a genuinely resolved equal value as separate cases.
- Require unexpected fallback paths to remain observable according to repository logging policy.
- Check empty successful responses as well as empty and non-JSON error bodies. For a new or upgraded client, inspect the [installed failure paths](#dependencies-and-lockfiles): establish whether failure is signaled by a thrown exception, a returned error value, or HTTP status. A falsey error value does not establish a successful status; trace decoding exceptions and cancellation/cleanup through the caller's fallback and deadline handling.
- Verify that logs and metrics contain operation and entity metadata without raw user content, credentials, prompts, payment data, or response bodies.
- Confirm metric names match their expressions, units, cardinality, and boolean polarity.
- Treat model or tool output as untrusted input; check permission enforcement, output validation, and token, rate, and loop bounds.

Regression example: an installed client returns a non-2xx response with an absent or empty-string error for an empty body; `if error` falls through to success. A non-JSON proxy error can instead throw during decoding and bypass the intended error branch. Trace both responses alongside a valid 2xx control, checking status and the installed decoder's actual result rather than assuming all failures carry a truthy structured error.

## Provenance

Selected recoverable-failure, locking, and comparative-measurement topics are
adapted and rewritten from [Mte90/linus-torvalds-skill at commit
`97625cb16eaa6061e02832a33ccf56440252d41f`](https://github.com/Mte90/linus-torvalds-skill/blob/97625cb16eaa6061e02832a33ccf56440252d41f/linus-torvalds-skill/SKILL.md),
published under [CC0-1.0](https://github.com/Mte90/linus-torvalds-skill/blob/97625cb16eaa6061e02832a33ccf56440252d41f/LICENSE).
The repository's evidence, severity, scope, and approval rules govern these checks.
