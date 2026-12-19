# Combined release publication and recovery

Both release workflows prepare archives and notes in a read-only job. Only the
publisher has `contents: write`. It checks the immutable source SHA, the
version in that source, the workflow run and attempt, the notes, the archive
digests, and every archive member against a clean `git archive` of the source.
It uses publication code pinned to reviewed tooling commit
`ac2235f621515bc651dc63b2732b7acec4f79d93`, distinct from the release
candidate. The privileged job never executes candidate scripts. Keep the
tooling commit reachable when merging PR 53B; a merge commit preserves it.
Later publisher changes require review and updates to both workflow pins. Automatic
publication keeps the incoming combined major/minor decision; manual
publication keeps the historical combined tag and patch-only skip rules.

The manifest in the retained Actions artifact records `target`, `version`,
`workflow`, `run`, `attempt`, note digest and exact asset digests. The release
body records the asset digests actually uploaded. A retry may resume a matching
draft from an earlier run or attempt after checking existing archive members.
It updates the draft manifest before making the release public. A complete
matching release is idempotent. A mismatched tag, release target, note, archive,
asset, or newer release blocks publication. Historical releases without this
provenance marker remain untouched; reconcile them manually before attempting
to republish the same version.

Both workflows use one concurrency group with `cancel-in-progress: false`.
The artifact name and preparation attempt come from the completed preparation
job, so rerunning only publication still selects the original verified input.
GitHub can still replace a pending run in that group. After an interrupted or
skipped run, compare the push history with release tags and Actions artifacts.
For a missing eligible version, dispatch **Manual release** from `master` with
the exact reviewed master commit SHA in `ref`. Inspect its completed preparation
and publication jobs and the resulting tag and assets. Do not retry by moving
or deleting a published tag. A partial draft with conflicting contents requires
manual investigation; the publisher leaves it in place.

The merge of the existing `52.3.0` version changes workflow code only. Its
automatic push range has no combined major/minor version change, so the
automatic workflow validates it and skips publication.
