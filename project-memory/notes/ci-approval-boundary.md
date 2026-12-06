---
memory_contract: 1
name: ci-approval-boundary
description: Use when green GitHub CI receipts are available but the reviewer or verifier role record is missing.
type: project
related:
  - independent-transcript-binding.md
  - publication-receipt-recovery.md
provenance:
  - kind: repository
    locator: ValentinNikolaev/agent-skills
    retrieved_at: 2026-12-06
    revision: f809acc10912837d4e9e9c926ef59b0a272febcd
  - kind: other
    locator: local-evidence/sha256/7b5c8b8d9e96e619ae606be933069c23b927e7981465506ea862b6a5e3eafedd
    retrieved_at: 2026-12-06
    revision: 7b5c8b8d9e96e619ae606be933069c23b927e7981465506ea862b6a5e3eafedd
  - kind: other
    locator: local-evidence/sha256/a91e78223f7e52442b4fa671a822b2067757c86fc4c13bd8bcf917dd360668b9
    retrieved_at: 2026-12-06
    revision: a91e78223f7e52442b4fa671a822b2067757c86fc4c13bd8bcf917dd360668b9
  - kind: repository
    locator: ValentinNikolaev/agent-skills
    retrieved_at: 2026-12-06
    revision: bc3e42381d5fac943435004cf6c9d8f6717e5837
last_updated: 2026-12-06
last_reviewed: 2026-12-06
---

# CI and review approval

At v49, the post-publish validator can corroborate an exact PR head, successful CI and applicable steps without role evidence. In the offline replay, the collector refused both approval and the publication handoff on that same roleless package with exit 1, `collect_review_evidence` and `VERIFIER_MISSING`. It wrote neither approval nor started marker. Restoring the independent roles with identical CI receipts reached `complete`.

When changing this boundary, keep the same green CI on both sides and vary the role record. The regression detects accepting CI as approval. A scratch mutation that bypassed the pre-publish gate incorrectly returned exit 0 and wrote approval. The control receipts are synthetic. For a live handoff, recheck separate roles and the operator's explicit approval at the current SHA.
