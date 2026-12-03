# Review Terraform and OpenTofu Diffs

Use the [selected review depth](../SKILL.md#choose-depth-and-output). Keep the
[read-only evidence rules](report-contract.md#static-only-evidence). Read
existing, authorized evidence. A review does not authorize applying a plan,
changing state, accessing a live backend, or using cloud credentials.

## Contents

- [Identify affected roots](#identify-affected-roots)
- [Compare intent, plan, and apply](#compare-intent-plan-and-apply)
- [Partial apply](#partial-apply)
- [Report evidence](#report-evidence)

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
- When a generator adds or changes independently selectable provider features,
  trace each new feature with only its required flags enabled. Check that the
  rendered configuration includes every provider its data sources and bootstrap
  reads use, with the intended source, version and provider configuration.
  Verify that dependencies are selected automatically or unsupported flag
  combinations are rejected before Terraform runs. Exercise supported flag
  shapes separately, such as a boolean and a requirements-only object.
- For an added or changed module call, follow inputs through defaults and
  `count`/`for_each` to all materially affected resources. Include resources
  enabled implicitly and check their scope and provider alias. Compare that
  resource set to the caller's stated intent.
- When a root or reusable module creates a resource with a fixed physical name,
  evaluate two enabled instances within the service's uniqueness boundary.
  Check whether environment, account or region actually changes that boundary
  or the name. Find the owner and check whether other callers can reuse the
  object without attempting a second create. For a new `for_each` key
  expression, test repeated allowed values and keys that combine fields whose
  separators may also occur in data.
  For a collection fed into an existing keyed resource or map comprehension,
  expand the complete input, including unchanged entries and concatenated
  locals. Compare the resulting keys in both revisions and distinguish duplicate
  key validation failures from merge precedence or address replacement.
- In a new root, include unconditional data sources in the plan's required
  service calls. Trace their consumers and selected provider account or region.
  An unreferenced lookup can still fail planning if its credentials or target
  object are unavailable.
- Resolve new literal `file` and `templatefile` paths in the reviewed tree
  using the runner's working directory or the declared module-relative path.
  For a required missing file, verify whether the rollout generates it before
  planning and identify the new call that depends on it.
- For changed network diagrams or peering claims, compare each stated CIDR
  with the pinned VPC associations, routed ranges, and cluster service ranges.
  Check which range belongs in route tables and which is internal to the cluster.

## Compare intent, plan, and apply

- Match each supplied plan to the reviewed SHA, root, environment, engine, and
  known invocation limits. Compare planned creates, updates, moves, imports,
  replacements, and deletes with intent. Check drift separately, including
  already-applied changes absent from the base. Trace unexpected replacement
  to the changed input, deferred data read or unknown value, and the attribute
  requiring replacement. A module-wide `depends_on` can defer an otherwise
  stable lookup. Check provider read/default behavior when a no-op contradicts
  the expected change. For each caller-controlled input under `ignore_changes`,
  compare an initial create with an intentional update to an existing object.
  Check which actor is responsible for making the update when Terraform ignores it.
- When a replacement-sensitive input reads a moving reference such as the
  latest machine image, hold the configuration fixed and change the lookup
  value. Check which existing instances each later plan can replace, which
  clients depend on their identities, and whether replacement is staged.
- If a resource can renew or expire independently of a configuration edit,
  trace an ordinary refresh, plan and apply on both sides of the time threshold.
  For a certificate pinned by a peer, compare automatic replacement and
  publication with the peer's trust update and the documented manual sequence.
- For changed operations that must preserve one invariant, trace the graph on
  first create, update and retry. Apply the [partial apply check](#partial-apply)
  before closing the finding, even if one failure path already proves it.
- When a changed dependency controls teardown, name the operation that has
  to finish first. Then substitute the actual resource addresses into both
  orders. For a stored `A depends_on B` edge, create B then A, and destroy A
  then B. Compare the computed destroy sequence with the required order, even
  when the change itself claims to fix deletion order. Establish the required
  order from an actual lifecycle constraint, provider behavior, or ownership
  dependency. A no-op plan does not exercise a future destroy.
- For a recovery procedure that replaces or drops an object, start from the
  failed operation's possible residue. Check which runtime-created dependents
  can block deletion and which grants or dependents would disappear without
  being recreated by the same plan. Verify the pinned provider's deletion mode.
- For an ordered rollout across roots, track the downstream plan separately
  from its prerequisite. If planning the downstream root failed while the
  prerequisite was absent, verify that the runbook obtains a fresh successful
  plan after the upstream apply and before applying the downstream root.
- For removals, address or key changes, and backend moves, determine whether
  existing objects are preserved, replaced, destroyed, or left unmanaged. Check
  move/import coverage, backend and lock identity, and CI selection of the root
  during migration. Walk the rollback or teardown through that same CI entry
  point. Reverting a declaration or dropping a root from CI can leave live
  objects or state without a runnable cleanup path.
- When a declaration is deleted or commented out, search the loaded root for
  active references in unchanged providers, outputs, locals and module calls.
  For a new reference, verify that the same loaded root declares its target,
  including data sources used inside interpolated strings or copied blocks.
  Check config validation separately from provider availability or teardown.
- For a renamed resource, check that the new label is a valid Terraform
  identifier before evaluating change actions. A remote hostname can contain
  dots while the Terraform resource label cannot.
- For changes to a list passed to a module, trace the resource instance keys
  through the module, including any prefixes and merges. If existing instances
  use `count.index`, compare the old and new values at each occupied address
  and whether changing the value forces replacement. Check known portions of
  failed plans independently when later resource actions were omitted.
- Treat a provider account, project, region or namespace change at an existing
  address as a possible migration even when the Terraform address is unchanged.
  Trace which provider can refresh, delete, or adopt the physical resource in
  each scope. Require explicit evidence for the disposition of the old object.
- For contracts that cross stacks or repositories, follow the value from the
  actual producer to its version-pinned consumer. Check environment overrides
  and include the value or unit that drives the failure. Use the existing
  [numeric limit checks](conditional-checks.md#numeric-limits) for interacting
  budgets such as visibility and redrive versus consumer retry. For a spend
  limit change, find every attached budget action and notification. Compare
  their actual trigger amounts in both revisions, including fixed hard stops
  and percentage-based early warnings.
  For capacity changes, calculate the supported peak across all interacting
  quotas. Include concurrent rollout replicas and sidecar resource limits when
  a workload relies on scaling or deployment headroom.
  When changing a public hostname or an application access path, trace the
  client through DNS, routing, authentication, and authorization. Verify which
  destination policy applies to the newly enrolled identity or client.
  Check browser origin policies on backing endpoints such as direct uploads.
  For a new DNS alias that needs its own certificate, identify the issuer and
  check effective CAA through aliases and inherited parent records. Distinguish
  leaf issuance from wildcard issuance. Validate any newly cited producer path
  that operators need for provisioning or rotation against the pinned tree.
  For a new queue or endpoint, compare independently configured connection and
  autoscaling references against its actual name.
  For a cache change, trace edge and client caching independently. Compare
  their settings on successful and error responses, the headers the client
  receives, and which cached copies a purge actually invalidates.
  For monitoring, trace names and dimensions to metric emission for each
  affected resource type. For an ownership or routing change, use each active
  signal source's generated labels or payload and follow it to the selected
  destination, including alerts produced by unchanged modules. Substitute
  each alert named in the rollout into earlier rules and identify the first
  match before accepting a new rule's coverage claim.
- When a trust configuration pins an issuer or identity produced by another
  stack, trace what happens when the producer is replaced. Check whether the
  consumer observes the new identity automatically or the rollout coordinates
  an update before switching callers to it.
- For changed grants, pair each action with its supported resource type and
  applicable conditions. A discovery action requiring `*` does not mean other
  actions in its statement need the same scope. Compare the newly allowed
  operations with the intended workflow, including changes to a resource's
  configuration or permissions alongside routine reads, writes or retries.
  For a manual API prerequisite, verify the IAM action for the exact endpoint
  the runbook uses. When approval depends on a provider's retention or sharing
  behavior, verify both the configured permission and the effective behavior
  under the documented account, project, region and workload scopes. Check
  which data is retained, who can review it, and which events trigger review.
  When an explicit deny is removed, read the complete relevant statements in
  both revisions and check which surviving allows now apply to the same request.
  Where a grant expands a wildcard, compare the effective identities and
  resources with the intended workload. For shared storage, check whether
  another workload's prefix is writable and whether a condition narrows it.
  For a conditional allow shared by several actions, verify which actions
  supply the condition key and how the operator handles an absent key. Report
  each materially distinct effect, such as enumerating resources without a
  filter or reading a resource by identifier, with an affected action and a
  supported request shape.
- For an alert or audit exclusion, apply the
  [classification boundary checks](conditional-checks.md#classification-boundaries)
  to the effective event predicate. When an allowlist gains its first entries,
  trace the branches they activate, including pre-existing early returns.
  Tie each identity to an attributable event or configuration record for the
  named operation before accepting a new exception. Preserve identity details
  that responders use even when event matching normalizes their values.
- For an exception to firewall or routing rules, follow the caller through
  the module to the rendered phase, ruleset and rule order. Check the match
  scope and the skipped or displaced controls independently. Name which
  later controls stop running and whether the exception needs that scope.
  Compare the intended route coverage with each rule's actual host and path
  pairs. Include root and slash variants shown by application routes, redirects,
  or health checks. When parallel controls protect the same routes, verify
  each control's path list against the stated scope.
- For new remote database clients, compare the effective transport setting
  with the server's TLS requirement. Trace both endpoints of replication.
  If the client disables TLS, identify whether connections are rejected or
  can succeed without encryption under the supported server settings.
- When a change attaches a retention policy to a new target, read the policy
  selected by `file` or `templatefile` even if that file is unchanged. For
  image expiry, record which installed policy and count limit govern each
  repository. Try two image families under one count rule and a tag whose
  component name contains another rule's branch token. For each match, name
  the winning priority, which images can expire at the count boundary, and
  whether deployment or rollback still needs them. Use a supported example
  to explain a policy defect when production inventory is unavailable.
- When an import, restore or raw resource bypasses a standard module, inventory
  the monitoring the module usually provides. For each material failure mode,
  cite the alarm that covers the adopted resource's identity or flag the missing
  alarm. For a new persistent replication slot, evaluate a consumer that never
  starts or stops advancing. Compare retained-log limits, storage capacity and
  slot-lag and free-storage alerts separately. Trace the replication identity's
  effective direct and default read grants independently of publication filters.
  If the runbook relies on manual monitoring, record which alarms are absent.
  Verify who watches, when they check, and how they act for the rollout window.
- For a new environment that expects human operator access, trace the first
  apply from creation of the access group through its initial membership and
  authorization. Identify the initial members and the configuration or rollout
  step that adds them. If the service creates an empty group and the change
  supplies no membership writer or prerequisite, report which operator action
  will be blocked after a successful apply. Where another stack, identity service
  or manual step supplies members, verify that it runs before that action.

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
