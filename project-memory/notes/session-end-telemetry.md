---
memory_contract: 1
name: session-end-telemetry
description: Use when interpreting SessionEnd logging or a hook timeout clamp in the Codex Windows host.
type: reference
related: []
provenance:
  - kind: other
    locator: local-evidence/sha256/eccf2a48bd2966b92ef262625dfaf23a3ea229b4152ab9e34a9b216e7234618d
    retrieved_at: 2026-12-06
    revision: eccf2a48bd2966b92ef262625dfaf23a3ea229b4152ab9e34a9b216e7234618d
last_updated: 2026-12-06
last_reviewed: 2026-12-06
---

# SessionEnd hook telemetry

The isolated Windows Codex CLI 0.172.0 comparison tested base `b28478bcd2ae7d6c8eb7326ca9933fb83bc6cd78` and candidate tree `c681f31b3fcdef88fe3403971060872c290ed16f`. The 15-second registration logged a 3-second clamp warning and a usage row. Configuring 3 seconds suppressed that host warning and retained the usage row in both candidate runs. The candidate was a separate local patch.

Treat the opt-in usage row as telemetry. The reviewed smoke test covers a normal turn in that host version. Use the persisted package and its exact SHA when deciding how to resume review after an interruption.
