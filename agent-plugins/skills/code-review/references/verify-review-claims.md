# Verify a review claim

First turn: separate parallel full reads of needed unread references, rules, snapshots. Reuse complete unchanged reads. Map exact quotes to physical lines before parallel snapshot checks next turn. Read missing, truncated or unpinned source.

Start with the author-facing sentence. For identical input, trace the whole base caller, prior failures, changed operation, old/new results and head violation of a quoted PR promise, supported use, safety invariant or new test obligation. Identify inaccurate descriptions. Preference or representation difference alone proves no broken use. Independently support extra result properties after a base failure. Inspect exact documentation edits; include old defects only if newly reachable or promised. Correct or withdraw contradicted claims.

**Witness and quote fidelity:** Evaluate actual types, arguments, returns and full diagnostics; narrow mixed outcomes. For each finding or coverage claim, choose a short verbatim single-line anchor in supplied text for the observed fact from the correct artifact and revision. Review instructions supply only criteria unless themselves under review. Preserve diff prefixes and whitespace. Before verifier output including fix rechecks, check each cited line and exact substring via `scripts/check_review_anchors.py`. Disclose missing numbered source or anchor. Give the trace separately. Never quote reconstructed code or borrow nearby bugs.

Send a nonempty JSON array on stdin per pinned UTF-8 snapshot (1-based physical lines):

```json
[{"line":1,"quote":"return value"}]
```

Run `python -I "<skill-dir>/scripts/check_review_anchors.py" --source <trusted-snapshot> --sha256 <independent-SHA256>` (or available isolated Python 3). Check base/head separately with separate 64-hex-digit byte pins. For trusted complete numbered evidence, run independent revision/pin and anchor checks in the same round. Recheck mismatches against pinned source or disclose; never relocate by search. Always inspect actual source; verify findings, coverage, meaning, source identity, diff mapping and fixes.

**Tests:** Substitute realistic behavior at the changed operation; trace every visible test. Name the surviving violation and distinguishing input. If another row catches it, a weaker row matters only on a distinct path. Do not invent fixture-specific branches to evade stronger rows; focused tests may share coverage.

Retain source-grounded conditional mechanisms and trace actual receivers, including user-defined dispatch. Correct production can still have a test gap. A missing requirement or contradicting example needs a corrected or withdrawn claim. Unread local code is a limit. Keep independently supported witnesses.
