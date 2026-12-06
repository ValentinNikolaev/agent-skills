---
memory_contract: 1
name: review-package-portability
description: Use when moving a saved review package to WSL with its exact Git revision and evidence files.
type: project
related:
  - publication-receipt-recovery.md
provenance:
  - kind: other
    locator: local-evidence/sha256/03cc5c0691e179656f8c68e4a43d6e178e03a8346c214b83e4a09d834689675c
    retrieved_at: 2026-12-07
    revision: 03cc5c0691e179656f8c68e4a43d6e178e03a8346c214b83e4a09d834689675c
last_updated: 2026-12-07
last_reviewed: 2026-12-07
---

# Review package portability to WSL

The completed PR #29 package at `4e2aa30f933fde45b6a9b313f0808bb808a84527` replayed on Ubuntu 22.04 in WSL2 with Python 3.10.12 and ext4. The `v49.1.0` collector and validator used a clean checkout at that SHA from a self-contained Git bundle with no remotes or alternate object stores. Both direct execution and a fresh Orca session returned `complete` (exit 0). Removing only the verifier role from a separate copy returned `collect_review_evidence` (exit 1) with `VERIFIER_MISSING`.

Copy the package byte for byte and provide Git objects for the exact base and candidate. The replay used saved PR and CI evidence and preserved the SHA-256 of all 15 original files.
