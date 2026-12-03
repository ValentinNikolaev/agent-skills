# Review Terraform and OpenTofu Diffs

Use the [selected review depth](../SKILL.md#choose-depth-and-output). Keep the
[read-only evidence rules](report-contract.md#static-only-evidence). Read
existing, authorized evidence. A review does not authorize applying a plan,
changing state, accessing a live backend, or using cloud credentials.

## Identify affected roots

- Follow the changed module, generator, input, or workflow through the ordinary
  CI entry point to each affected root and environment. Check working directory,
  backend or workspace identity, filters, and environment overrides, including
  generated project lists. Group identical paths only after checking variants.
- Identify the runner and engine version, selected provider versions and aliases,
  and resolved module revisions. Check the CI pin and lockfile rather than
  assuming the latest release or that a version constraint is the installed
  version. When the result depends on provider or module behavior, read the
  pinned schema, source, or documentation.
- For an added or changed module call, follow inputs through defaults and
  `count`/`for_each` to all materially affected resources. Include resources
  enabled implicitly and check their scope and provider alias. Compare that
  resource set to the caller's stated intent.

## Compare intent, plan, and apply

- Match each supplied plan to the reviewed SHA, root, environment, engine, and
  known invocation limits. Compare planned creates, updates, moves, imports,
  replacements, and deletes with intent. Check drift separately, including
  already-applied changes absent from the base. Trace unexpected replacement
  to the changed input, deferred data read or unknown value, and the attribute
  requiring replacement. A module-wide `depends_on` can defer an otherwise
  stable lookup. Check provider read/default behavior when a no-op contradicts
  the expected change.
- For changed operations that must preserve one invariant, trace the graph on
  first create, update and retry. Apply the [partial apply check](#partial-apply)
  before closing the finding, even if one failure path already proves it.
- For removals, address or key changes, and backend moves, determine whether
  existing objects are preserved, replaced, destroyed, or left unmanaged. Check
  move/import coverage, backend and lock identity, and CI selection of the root
  during migration. Walk the rollback or teardown through that same CI entry
  point. Reverting a declaration or dropping a root from CI can leave live
  objects or state without a runnable cleanup path.
- For contracts that cross stacks or repositories, follow the value from the
  actual producer to its version-pinned consumer. Check environment overrides
  and include the value or unit that drives the failure. Use the existing
  [numeric limit checks](conditional-checks.md#numeric-limits) for interacting
  budgets such as visibility and redrive versus consumer retry. For monitoring,
  trace names and dimensions to metric emission for each affected resource type.

## Partial apply

Start from the same before-state for each applicable provider outcome.

- **Error:** Walk the order in which an independent operation completes before
  another operation returns an error. Name the completed write, the rejected or
  blocked operation, and what remains live after the failed apply. Check what a
  retry sees and whether it restores the invariant. An error stops the dependent
  path but does not roll back completed writes.
- **Warning or unverified success:** Determine whether the provider actually
  changed the remote value and whether the graph can continue. Check whether
  dependents use a verified remote value or only rely on ordering.

Record the trigger and surviving state for each materially different outcome,
under one finding when they share an invariant. If pinned behavior or ordering
rules exclude an outcome, cite that evidence. Use the existing
[service failure checks](conditional-checks.md#external-services-and-fallbacks).

## Report evidence

Identify the affected root, environment, and resource address. Distinguish a
failure proven by pinned source, an action observed in a matching plan, and an
outcome observed during apply. A partial, stale, or missing plan limits claims
about actual operations and does not erase defects proven by code. Name the
specific state, plan, consumer revision, or provider behavior needed to test a
remaining hypothesis. Keep sensitive plan values and state out of the report.

Primary references for semantics include [Terraform plan JSON](https://developer.hashicorp.com/terraform/internals/json-format),
[Terraform module refactoring](https://developer.hashicorp.com/terraform/language/modules/develop/refactoring),
and [OpenTofu dependency ordering](https://opentofu.org/docs/language/meta-arguments/depends_on/).
