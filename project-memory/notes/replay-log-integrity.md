---
memory_contract: 1
name: replay-log-integrity
description: Use when verifier replay results look identical but a saved log hash or byte-level binding changed.
type: project
related:
  - independent-transcript-binding.md
provenance:
  - kind: repository
    locator: ValentinNikolaev/agent-skills
    retrieved_at: 2026-12-06
    revision: f809acc10912837d4e9e9c926ef59b0a272febcd
  - kind: other
    locator: local-evidence/sha256/5e23edf56cb7069d747d6e48a187af152f2193a1534ec847755c50a148872eff
    retrieved_at: 2026-12-06
    revision: 5e23edf56cb7069d747d6e48a187af152f2193a1534ec847755c50a148872eff
  - kind: other
    locator: local-evidence/sha256/a409504c123d37d8349bdafdf20f3863249a006ac82c18a767109288f2bde406
    retrieved_at: 2026-12-06
    revision: a409504c123d37d8349bdafdf20f3863249a006ac82c18a767109288f2bde406
last_updated: 2026-12-06
last_reviewed: 2026-12-06
---

# Replay log byte identity

For this validator, a replay record refers to the exact saved log bytes. In the fresh synthetic offline replay at candidate `384551e184dc4b8f49c776218966955a7d261097`, the positive package passed. Replacing only LF with CRLF left the visible test output unchanged but returned `VERIFIER_REPLAY_HASH_MISMATCH`. Restoring the original bytes passed again.

A fresh Orca replay of the completed PR #29 package reproduced this check at `4e2aa30f933fde45b6a9b313f0808bb808a84527`. Changing only line endings in a copy of `verifier-green.log` returned `collect_review_evidence` (exit 1) with `VERIFIER_REPLAY_HASH_MISMATCH` on `verifier_green`. Restoring the exact saved bytes returned `complete` (exit 0). The installed collector and validator used for the replay had identical bytes to the copies in the `v49.1.0` Codex archive.

When redistributing a checked package, preserve the original bytes. If running the tests again, capture a new state-bound record and hash its actual log. The probe verifies byte equality under the evidence checker. The run authority comes from the current workflow and source evidence.
