---
memory_contract: 1
name: independent-transcript-binding
description: Use when a saved pilot supplies inline transcript evidence or mixes role records from a separate verifier rerun.
type: project
related:
  - ci-approval-boundary.md
  - replay-log-integrity.md
provenance:
  - kind: repository
    locator: ValentinNikolaev/agent-skills
    retrieved_at: 2026-12-06
    revision: f809acc10912837d4e9e9c926ef59b0a272febcd
  - kind: other
    locator: local-evidence/sha256/7b5c8b8d9e96e619ae606be933069c23b927e7981465506ea862b6a5e3eafedd
    retrieved_at: 2026-12-06
    revision: 7b5c8b8d9e96e619ae606be933069c23b927e7981465506ea862b6a5e3eafedd
last_updated: 2026-12-06
last_reviewed: 2026-12-06
---

# Independent verifier transcript and roles

The archived pilot at `6f70ae5f42b27b6f2eed3f8aeb99f15e47752dd1` returns `VERIFIER_INLINE`. Combining that package with the rerun roles record returns `VERIFIER_MODE_MISMATCH` and still fails the replay and report bindings. A distinct rerun alone cannot repair a transcript from a different run. Judge independence using the role, session, candidate SHA and artifacts from one bound run. Preserve the earlier incomplete evidence as history.

The separate CI corroboration for run `47554606233`, attempt `1`, passed at this head in the post-publish phase. That historical check supports only the CI receipt. The two pilot results apply to the pinned archived inputs and v49 validator.
