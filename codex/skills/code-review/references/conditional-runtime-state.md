# Runtime state and concurrent operations

Read matching sections for inserted stages, event order, persisted state, process failures, locking, concurrent writes, resumable scans, queues, retries or redelivery. Other triggered checks remain mandatory. See the [shared index](conditional-checks.md) and [provenance](conditional-checks.md#provenance).

## Contents

- [Inserted processing stages](#inserted-processing-stages)
- [Invariants under event order](#invariants-under-event-order)
- [Persisted shortcuts guarded at write time](#persisted-shortcuts-guarded-at-write-time)
- [Recoverable failures and process lifetime](#recoverable-failures-and-process-lifetime)
- [Locking and callbacks](#locking-and-callbacks)
- [Concurrent writers of the same rows](#concurrent-writers-of-the-same-rows)
- [Resumable scans and pagination](#resumable-scans-and-pagination)
- [Queues and retrying workers](#queues-and-retrying-workers)

## Inserted processing stages

When a patch inserts or moves a filter, trim or normalization stage, write down the stage order. For each downstream stage, trace which values, offsets and surrounding context it reads and which the earlier stage changed. If a reader uses a position to find a contextual cue, record the lookup and decision at both the original and the shifted position. Include the stage order and these observations in coverage even when they clear the change. Verify any claimed regression with a concrete synthetic input and the observable output before and after the change. For masking, follow the decision through the redacted output and identify any value left visible.

## Invariants under event order

Apply when changed code groups, merges, deduplicates, or assigns ownership to identities, anchors, leases, chains, or equivalent entities. State the promised invariants from the contract, then trace creation-order permutations, concurrent first writes, and entry through a stale or left-behind handle. Track which identity each read and write uses, including conflicting winners and write-once records; a stable key on one path does not prove that all paths converge. Report the concrete order that breaks an invariant, with the normal order as a control.

## Persisted shortcuts guarded at write time

Apply when the change writes or trusts a persisted shortcut: a stamped attribute, cached ID, memoized decision, coverage journal, watermark, checkpoint, or "already processed" marker used to skip a fallback, recheck, or scan. Also apply when retention, cleanup, or erasure changes the lifetime of the underlying data while the marker survives.

- Trace the full lifetime: write the value while the condition holds, let that condition change through lapse, cancellation, revocation, migration, retention, cleanup, or erasure, then make a better answer or recoverable history available elsewhere. Inspect every read path for revalidation, re-derivation, or invalidation before trusting the shortcut. Check whether deleting covered data also invalidates the marker that claims it exists; preserve any intentional erasure policy when considering re-reads.
- Distinguish "found something" from "found a currently valid answer". A non-empty set of obsolete or canceled records can suppress the fallback even when none satisfies the current requirement.
- List each path that returns the result, including immediate hits, polling and the response after a successful write. For each, locate the last policy check and the read or return it protects. Trace a revision change between them and an unchanged revision that must still serve the valid result.
- If a diff comment or commit message names the hazard the write guard avoids, verify that the guard's protection lasts as long as the persisted value can be read. A correct write-time check alone does not establish lifetime safety. Cite the write, changed condition, shortcut read, and skipped fallback in a candidate; preserve the normal case where the cached answer remains valid.

For example, a saved lookup key selects eligible record A. A later becomes ineligible while replacement B becomes available. A still has non-empty obsolete child records, so a reader treats A as found and never runs the broader lookup that would discover B. Check the invalidation and read-time validation paths before concluding the stale shortcut is reachable.

Regression example: retention drops an old event partition but leaves its interval in a coverage journal. Retention is later raised while the source still offers that history; the rescan subtracts the journal intervals and never restores the missing events. Trace deletion, surviving coverage, and the skipped read. A control that invalidates the deleted interval makes it eligible for collection again.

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

## Queues and retrying workers

- Derive acknowledgement and retry semantics from the actual queue framework and repository policy.
- Distinguish malformed messages that should be discarded or dead-lettered from transient processing failures that should retry.
- Check whether a swallowed error can acknowledge incomplete work.
- Verify idempotency under redelivery and concurrent delivery for the same entity. When a changed decision can run again for the same attempt, carry the first delivery's persisted state into the second. Vary any relevant input that can change between deliveries, such as a recovered dependency. Check for repeated decisions or effects on the same attempt and preserve the behavior of a genuinely new attempt.
- Check retry limits, poison-message handling, visibility or lease renewal, and partial side effects.

Do not assume one platform's convention, such as returning `nil` or an error, applies to another worker runtime.
