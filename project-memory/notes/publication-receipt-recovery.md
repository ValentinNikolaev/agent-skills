---
memory_contract: 1
name: publication-receipt-recovery
description: Use when resuming publication after a matching PR receipt has been observed and its local file later disappears.
type: project
related:
  - ci-approval-boundary.md
  - publication-receipt-shape.md
provenance:
  - kind: repository
    locator: ValentinNikolaev/agent-skills
    retrieved_at: 2026-12-06
    revision: f809acc10912837d4e9e9c926ef59b0a272febcd
  - kind: other
    locator: local-evidence/sha256/68332da1f570f3a7ac78e5a9b494bbcd580d3a8d28387060cfe05969ba8f1399
    retrieved_at: 2026-12-06
    revision: 68332da1f570f3a7ac78e5a9b494bbcd580d3a8d28387060cfe05969ba8f1399
  - kind: other
    locator: local-evidence/sha256/09557c5c56c6d47f87c1c8ef791fe066368394b3cb53657e43a6f254b1a8c6db
    retrieved_at: 2026-12-06
    revision: 09557c5c56c6d47f87c1c8ef791fe066368394b3cb53657e43a6f254b1a8c6db
last_updated: 2026-12-06
last_reviewed: 2026-12-06
---

# Publication after a lost PR receipt

The resumable collector can import evidence for a PR that already exists. In the first reviewed implementation, that import could return `complete` without persisting publication observation. Removing the saved PR receipt then made a retry issue a second `publish_exact_sha` handoff. The v49 fix records the matching receipt using the atomic claim marker before checking CI. Subsequent receipt recovery returns `reconcile_publication`.

The independent review's stale-head control wrote no marker and allowed one first claim after the stale receipt was removed. Use that control alongside the imported-PR recovery case. These results cover a trusted local package across processes on storage with hardlinks. The coordinator still owns external actions and reconciles missing receipts.
