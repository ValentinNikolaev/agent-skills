---
memory_contract: 1
name: publication-receipt-shape
description: Use when diagnosing malformed JSON PR or CI receipts or adding an artifact-specific recovery error.
type: project
related:
  - publication-receipt-recovery.md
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

# Publication receipt diagnostics

A JSON array or explicit null is parsable input with the wrong top-level shape. The first collector blocked these receipts but could lose the filename when the downstream validator crashed while treating a value as an object. In v49, check that each supplied PR and CI receipt is a JSON object at the read boundary and keep the path in the structured error. This also applies to a manifest-defined custom CI filename.

The independent boundary probe confirmed exit 2 with the offending path, exit 0 for valid objects, and a distinct missing-evidence result when no receipt existed. Retain the adjacent valid receipt in each malformed control so the assertion detects lost error attribution.
