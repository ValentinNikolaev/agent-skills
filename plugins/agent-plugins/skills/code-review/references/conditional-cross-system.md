# Cross-system writes and external services

Read matching sections for external service calls, fallbacks, multi-system writes or compensation. Other triggered checks remain mandatory. See the [shared index](conditional-checks.md) and [provenance](conditional-checks.md#provenance).

## Contents

- [Multi-system writes](#multi-system-writes)
- [Compensation addressed by identifier](#compensation-addressed-by-identifier)
- [External services and fallbacks](#external-services-and-fallbacks)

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

## External services and fallbacks

- When a change makes a remote request for each item, trace one item and the largest supported input through the real client. Account for chunk size, retries and concurrency where they affect the call count, quota window or deadline. A worker limit bounds simultaneous calls and can still exhaust a total request allowance. If the input has no established upper bound, use a reachable example. Cite the contract and input that produce the failure.
- Before recommending a batch operation, check what the provider implements and what the target deployment and selected client can use. Check that a batch returns the required items and preserves the caller's partial-failure behavior. An operation found only in a newer release is a rollout dependency. A bounded per-item path that meets the contract is a valid control. Identify unavailable version or limit evidence explicitly.
- Separate expected absence from timeouts, authentication failures, malformed responses, and service outages.
- When a fallback decision survives pagination, retries, or a capability refresh, follow the evidence for its cause from the deciding branch through any retained state or response metadata to the caller-visible explanation. Test the same continuation after a capability change with and without an actual refusal. A narrower scope can persist for both. Each explanation needs evidence from its own path.
- If a transport adapter parses a bounded response, inspect the resolved decoder for independent limits on count and size. Follow each rejection through exception translation to the caller-visible status. Compare a normal response carrying the same application metadata.
- When a fallback returns the caller's own input (return the resolved value if present, otherwise the input), follow later equality and ownership checks against that input. On the fallback branch they are vacuous unless provenance is preserved and checked: fallback equality proves no resolution or ownership. Trace an unresolved input and a genuinely resolved equal value as separate cases.
- Require unexpected fallback paths to remain observable according to repository logging policy.
- Check empty successful responses as well as empty and non-JSON error bodies. For a new or upgraded client, inspect the [installed failure paths](conditional-build-and-dependencies.md#dependencies-and-lockfiles): establish whether failure is signaled by a thrown exception, a returned error value, or HTTP status. A falsey error value does not establish a successful status; trace decoding exceptions and cancellation/cleanup through the caller's fallback and deadline handling.
- Verify that logs and metrics contain operation and entity metadata without raw user content, credentials, prompts, payment data, or response bodies.
- Confirm metric names match their expressions, units, cardinality, and boolean polarity.
- Treat model or tool output as untrusted input; check permission enforcement, output validation, and token, rate, and loop bounds.

Regression example: an installed client returns a non-2xx response with an absent or empty-string error for an empty body; `if error` falls through to success. A non-JSON proxy error can instead throw during decoding and bypass the intended error branch. Trace both responses alongside a valid 2xx control, checking status and the installed decoder's actual result rather than assuming all failures carry a truthy structured error.
