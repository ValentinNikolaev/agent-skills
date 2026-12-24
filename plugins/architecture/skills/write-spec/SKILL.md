---
name: write-spec
description: Draft testable requirements and boundaries for a proposed change. Use to create a specification; not to review one or verify code against it.
---

# Write a Specification

Draft a compact, implementable contract before a significant change. Adapted from Addy Osmani's `spec-driven-development` workflow; see the bundled license and repository third-party notice.

## Route precisely

- Use when the user requests a specification, PRD, or explicit requirements for a proposed feature or substantial change.
- Use `review-spec` to judge an existing draft, `api-and-interface-design` when the primary deliverable is one interface contract, `planning-and-task-breakdown` to order implementation work, and `verify-impl` to compare finished code with authoritative requirements.
- Do not require a specification for a mechanical edit. Do not start implementation merely because the spec is written.

## Establish authority and scope

Read the requested outcome, repository instructions, contracts, current behavior and binding decisions. Distinguish facts, proposals and assumptions. Ask about material product or safety choices. Label other assumptions in the draft.

## Draft the contract

1. State the problem, users, objective and scope. List exclusions where they prevent ambiguity.
2. Split requirements into testable capabilities. Describe inputs, outputs, state changes, defaults, failures and ownership of data or effects.
3. Cover relevant interfaces, compatibility, authorization, trust boundaries, migration, concurrency and recovery. Avoid prescribing an arbitrary stack or layout.
4. Give each material obligation observable acceptance criteria and examples that resolve ambiguity. For overlapping operations name the shared invariant, allowed replies and committed state. If one copy must survive, two deletions targeting different copies cannot both succeed when only two remain.
5. Record open decisions, consequences and the owner or evidence needed to settle them. Keep proposed conflict policies separate from confirmed requirements.

## Deliver and check

Return the draft in the requested format or in chat. Check it for contradictions, unstated dependencies, untestable terms, and unsupported claims about current code. State what is confirmed, proposed, and unknown. A completed spec is ready for `review-spec` or planning; it does not establish implementation correctness.
