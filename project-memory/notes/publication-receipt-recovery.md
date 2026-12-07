---
memory_contract: 1
name: publication-receipt-recovery
description: Use when resuming publication after a matching PR receipt has been observed and its local file later disappears.
type: project
related:
  - ci-approval-boundary.md
  - publication-receipt-shape.md
  - review-package-portability.md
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
  - kind: other
    locator: local-evidence/sha256/a409504c123d37d8349bdafdf20f3863249a006ac82c18a767109288f2bde406
    retrieved_at: 2026-12-06
    revision: a409504c123d37d8349bdafdf20f3863249a006ac82c18a767109288f2bde406
last_updated: 2026-12-07
last_reviewed: 2026-12-07
---

# Publication after a lost PR receipt

The v49 collector records a matching imported PR receipt with an atomic marker before checking CI. Use a writable local filesystem with hard links. A missing receipt with that marker returns `reconcile_publication`. Reconcile the existing PR before taking external action. A stale receipt writes no marker, and removing it allows the first handoff.

A fresh Orca replay of the completed PR #29 package at `4e2aa30f933fde45b6a9b313f0808bb808a84527` returned `complete` (exit 0) with the intact and restored receipt. Removing `pr.json` with the marker present returned `reconcile_publication` (exit 1). Running from the base checkout returned `stale_snapshot` (exit 1). All 15 original files stayed byte-identical.
