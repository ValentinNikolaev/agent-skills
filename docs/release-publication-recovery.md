# Combined release publication and recovery

Both release workflows prepare archives and notes in a read-only job. The title
and text come from `docs/releases/v<version>.md` in the source commit
([how to write one](../scripts/README.md#release-notes)). Only the
publisher has `contents: write`. It checks the immutable source SHA, the
version in that source, the workflow run and attempt, the title and notes, the
archive digests, and every archive member against a clean `git archive` of the
source. It uses publication code from the reviewed commit that both workflows
pin in **Check out trusted publisher**, distinct from the release candidate. The
privileged job never executes candidate scripts. Automatic
publication keeps the incoming combined major/minor decision; manual
publication keeps the historical combined tag and patch-only skip rules.

A change to `release_publication.py` or a script it imports needs a new pin.
Commit the scripts first, then set both pins to that commit in the same pull
request. Merge it with a merge commit, because a squash or rebase drops the
pinned commit. `tests/test_release_publication.py` fails while the pinned
scripts differ from the current ones.

The manifest in the retained Actions artifact records `target`, `version`, `title`,
`workflow`, `run`, `attempt`, note digest and exact asset digests. The release
body records the asset digests actually uploaded. A retry may resume a matching
draft from an earlier run or attempt after checking existing archive members.
It updates the draft manifest before making the release public. A complete
matching release is idempotent. A mismatched tag, release target, title, note,
archive, asset, or newer release blocks publication. Historical releases without
this provenance marker remain untouched; reconcile them manually before attempting
to republish the same version. The notes of v55.0.0 to v56.7.0 were written after
publication. Their release commits do not contain them, so a new run for one of
these versions stops during preparation.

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
