---
name: deprecation-and-migration
description: Plan or implement a safe API, feature, data, or schema migration. Use when retiring a live contract; not for ordinary code cleanup.
---

# Deprecation and Migration

Move consumers from an existing contract to a replacement without assuming removal is safe. Adapted from Addy Osmani's `deprecation-and-migration` workflow; see the bundled license and repository third-party notice.

## Route precisely

- Use for replacing or retiring live APIs, features, dependencies, stored formats or schemas with potential consumers.
- Route local refactors to `code-simplification`, diff reviews to `code-review` and replacement package evaluation to `vet-dependency`.
- Planning is read-only. Follow user authorization and repository rules for destructive or external steps.

## Inventory the contract

1. Inspect repository instructions, current state, migration history, deployment topology and compatibility promises.
2. Inventory producers, consumers, persisted data, public routes or symbols, jobs and usage. Search alternate paths before claiming absence. Mark inaccessible consumers unknown.
3. State what changes, survives or retires. Identify versions that can coexist or return during rollback.

## Design the transition

1. Map reachable reader and writer versions per phase. Adapt expansion, backfill, reader and writer switches and contraction to the datastore and deployment model.
2. Define data migration, validation, restartable idempotent backfills and recovery. Test rollback with new data intact. Where old writes remain possible, write a non-default value with the new build, have an old writer edit another field, then reread with the new version. Compare stored fields and meaning. An old writer can read a document yet silently drop unknown fields on save.
3. Gate incompatible writes until exposed versions are safe or excluded. Verify a down migration preserves required data. Identify the point of no return and forward recovery when reverting cannot restore the contract. Disabling writes leaves existing data in place.
4. Notify consumers and define measurable removal criteria. Local search cannot rule out external use. Delay destructive removal through required coexistence and rollback windows. Verify target and ownership before deletion or moves.

## Published Go modules, when applicable

For published Go modules, inventory exported symbols, interface implementations, import paths, required Go versions, and observable error/serialization behavior. Adding a method to an exported interface can break downstream implementations; a local green build is insufficient. Account for semantic import versioning and path-specific exceptions when planning a new major module. Check the published artifact without relying on local `replace` directives or workspace state. An existing version-pinned API compatibility tool can supplement consumer evidence but does not prove behavioral compatibility. Published tags must remain immutable; a retraction advises module tooling about a bad version rather than deleting cached copies or migrating users automatically. Keep tagging, pushing, and GoReleaser publication outside a planning or inspection request.

These Go compatibility checks adapt [spf13's release guidance](https://github.com/spf13/go-skills/blob/9ac6eca43161163bb21621a520a57df50d5ad464/go-release/SKILL.md), under the bundled `LICENSE.spf13-go-skills`.

## Verify and report

Test or inspect reachable combinations. Report consumers, phases, data and rollback evidence, tests, removal gate and unresolved external dependencies. Claim completion only when observed usage and data meet the gate.
