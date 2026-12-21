# Open changes

1. **A, status rename.** Migration rewrites existing `pending` rows to `ready`. API v2 writes `ready`. Worker v2 reads only `ready`.
2. **B, payment idempotency.** API v2 adds `payment_key` to new orders. Worker v2 passes it to the payment provider. Worker v1 ignores the field. The provider deduplicates only calls carrying the same key.
3. **C, audit stream.** Worker v2 writes an audit event after charging. Event failure is logged and retried asynchronously. The current charge path remains unchanged.

Deployments may run old and new API and worker binaries concurrently for ten minutes. Database migration applies once. A failed deployment rolls back binaries only.
