# Build, configuration and dependency checks

Read matching sections for changed configuration/bootstrap, CI workflows, build/runtime identity, dependencies or registries. Other triggered checks remain mandatory. See the [shared index](conditional-checks.md) and [provenance](conditional-checks.md#provenance).

## Contents

- [Configuration and bootstrap](#configuration-and-bootstrap)
- [CI workflows](#ci-workflows)
- [Build and runtime identity](#build-and-runtime-identity)
- [Dependencies and lockfiles](#dependencies-and-lockfiles)
- [Dependency injection and registries](#dependency-injection-and-registries)

## Configuration and bootstrap

- Identify application-wide defaults changed alongside a narrow feature. When they can be rolled back independently, recommend a separate atomic commit consistent with repository policy; commit organization alone is not a runtime defect.
- When a diff changes configuration loading or startup, trace the effective value from its supported sources through the framework loader to every changed consumer or writer. Check source selection and precedence, including environment-specific files, overrides, and cached configuration where reachable. Read the installed loader or existing contract tests instead of assuming a direct dotenv parser matches framework bootstrap.
- Distinguish absent, empty, and explicitly supplied values. Check whether a value captured at container creation, image build, or process start shadows a file changed later; writing a file does not update an existing process environment or cache.
- When startup validation guards a runtime check, compare their exact inequalities and effective inputs, including elapsed time, reserves, units, and rounding. Exercise the accepted boundary at runtime; validating a total duration does not establish that the remaining duration can satisfy the same budget.
- For initialization that writes secrets or other durable state, verify that the existence check and writer use the same effective source and target. Trace a normal first start, preservation of existing state, and the highest-risk supported override or restart path. Do not generate or expose real credentials during review.
- Treat removal of a configuration input as a compatibility change. Check existing callers, Compose/CI declarations, documentation, and tests for users supplying that input. Separate a demonstrated break from a maintainer's preference for how optional settings are presented.
- Do not exclude a supported path solely because the environment is for development or the variant was absent from the happy-path fixture. If support or reachability is uncertain, state the evidence needed rather than inventing a defect or assuming safety. Keep this trace scoped to changed behavior; it does not require a deployment matrix or broad framework audit.

Regression example: startup accepts `budget <= handler_deadline`, but each message requires `budget <= handler_deadline - elapsed`. With both configured to 10 seconds and positive setup time, every message is refused. Compare a boundary input with one that leaves sufficient setup margin; merely changing `<=` to `<` need not reserve enough time.

## CI workflows

Load this section only when `.github/workflows/` or other CI configuration changes.

- **Concurrency and event data:** GitHub Actions' default concurrency queue keeps one pending run and replaces it when another arrives, even with `cancel-in-progress: false`. Trace one running run, a pending run, and its replacement. If each carries event-scoped data such as a push's `before..after` range or a payload, identify what the replaced run loses and whether a surviving run reconstructs it. Evaluate `queue: max`, a per-SHA group, or no group against the required serialization and data retention. Verify the target host's support and queue limits before recommending an option; do not bake project-specific availability into this skill. See [GitHub's concurrency semantics](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency).
- **Branch/ref regexes:** Test against actual names from `git branch -r` in the repository under review, mapping remote names to the branch or full-ref form the workflow receives. Include relevant matching and non-matching names; do not validate solely against the author's naming convention. Inspect supplied branch listings and exported refs alongside local remote-tracking refs before concluding that names are unavailable. Cite the source of each observed name and distinguish synthetic examples. If refs are missing or stale, disclose that evidence limit.
- **Structured payloads:** Trace free-text inputs into JSON or YAML assembled with interpolation, heredocs, or `echo`. Try quotes, newlines, and field-like text to expose invalid serialization or injected fields. Compare the decoded value with the original input as well. In a JSON string, a literal backslash followed by n can become a newline, whereas `\q` is invalid. State which inputs fail to parse and which silently change value. Prefer a structured builder such as `jq --arg` or `gh api -f 'key[sub]=value'`, with proper shell quoting, and check the resulting structure locally without sending the payload.
- **Owner verification:** When a proposed fix can only be verified through external side effects, such as `repository_dispatch` to another repository, flag the finding and required verification for the workflow owner. Do not recommend blind edits or trigger the external action as a review probe. State what can be checked locally and what evidence the owner must supply; do not hard-code project-specific ownership here.

## Build and runtime identity

- For configuration written during a build, installation, or privileged setup, trace the writer's user, home directory, configuration scope, and file ownership through to the actual runtime reader. Check user switches, service accounts, changed UID/GID values, and mounted paths where the diff uses them. A successful command as root does not establish that a later unprivileged process sees the setting.
- Verify the effective value as the intended reader, using the real tool's configuration-origin output or a narrow isolated probe when available. Distinguish configuration visibility from permission to read it; do not treat build success or a setup-user assertion as runtime coverage. If the reader cannot be inspected, retain the material assumption as a verification limit.
- Scope trust and permission exceptions to the resources the changed path needs. For example, Git's global configuration belongs to the executing user, while system configuration can serve multiple users; choose deliberately and constrain `safe.directory` to a verified repository path rather than trusting every mounted repository. Do not prescribe system-wide configuration for tools whose contracts differ, and separate an ineffective setting from an independently demonstrated security failure.

## Dependencies and lockfiles

- Confirm a new dependency is needed instead of an existing project or standard-library facility.
- When this work item adds or upgrades a dependency, in this diff or in a sibling PR or shared-library change the task names, read what it exports at the resolved version. Search the repository for local helpers with the same purpose, including unchanged ones. A local duplicate of a capability the dependency now provides is a finding in this review. For example, a local URL-redaction helper stays in use while the shared library added for the task exports one. Do not set it aside as inherited or pre-existing debt: this work made the duplicate removable, and the two implementations can drift. Compare behaviour before recommending the replacement. When the copies differ in masked fields, error handling or edge inputs, name the difference and set the priority by its impact. Equivalent copies are `cleanup`, P3 by default. A dependency this work item does not touch keeps the ordinary unrelated-debt exclusion.
- Review manifest and lockfile changes together. Check unexpected transitive additions, source or registry changes, install scripts, and hand-edited lockfile patterns.
- For a new or upgraded client on a changed path, read the installed library implementation at the resolved version (module cache, `node_modules`, or equivalent), including the failure paths the caller relies on. Follow deadline cancellation and cleanup, empty or non-JSON error decoding, and error-value truthiness versus HTTP status through to the caller; use the [external-service checks](conditional-cross-system.md#external-services-and-fallbacks). Record the version and source locations. If the installed source is unavailable, disclose the unverified contract instead of inferring it from an API name or type.
- When a pin changes (bump, repin, or a branch pin replaced by a release), compare the previous and resolved versions of each dependency function or DTO field that a caller in the diff or repository still uses: doc comments, field comments, constants, limits and enums. Look for a changed default, a changed meaning of a zero, nil or omitted argument, and a new cap or refusal. Check every caller that passes such a value against its own contract (endpoint name, README, comment) at the new default. A contract-visible change is a finding, P2 when behavior or data scope shrinks silently, not an open question for the author. A test that fakes the dependency cannot show it.
- For an upgrade, identify behavior and migration risk from repository evidence first. Offer external changelog or advisory research as a high-cost follow-up when it could change the verdict.
- Do not run installs, audits, or lifecycle scripts merely to inspect the diff. Require the normal authorization and cost gate.
- Treat a green install as insufficient evidence; relevant behavior still needs tests.

Regression example: a client deadline expires, then its installed cleanup path interprets a zero cleanup timeout as an unbounded background context. A slow cancellation request holds the caller past its deadline. Trace that branch and configuration; a separately bounded cleanup path is the control. Do not assume zero means disabled or immediate without reading the resolved implementation.

Regression example: a repin changes the documented default of a backfill call from “since the account was created” to “180 days when no window, from or period is given”. An admin endpoint named “all history” still sends a nil `From`, and its tests use a fake client. Compare both doc comments with the caller’s arguments; sending the period that means all history is the control.

## Dependency injection and registries

- Compare new bindings with the repository's established container or registry pattern.
- Search all implementations and consumers before claiming a missing or duplicate binding.
- Verify interface-to-concrete registration, lifecycle ownership, and test replacement behavior.
- Treat framework-specific constructs as evidence only after reading nearby working registrations.
