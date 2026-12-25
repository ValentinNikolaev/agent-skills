# Recheck a changed candidate offline

Run this checklist from a trusted checkout when a PR candidate changes. Use
Python 3.10+ and local Git objects. Pin the release tag and commit, and the base
and head commits for both candidates. All five commit IDs must be full lowercase
SHA-1 IDs. The local stable release tag must resolve to the pinned release SHA.
The tag, committed objects and complete ancestry must already exist locally.
The caller is responsible for identifying the published release.

```bash
python -I -B docs/experiments/recheck.py \
  --release-tag "$release_tag" --release-sha "$release_sha" \
  --old-base "$old_base" --old-head "$old_head" \
  --new-base "$new_base" --new-head "$new_head"
```

The command returns deterministic JSON. No candidate files are checked out or
executed. Git reads committed objects with replace objects and lazy fetching
disabled, and the command never calls GitHub. Missing commits, mismatched pins,
missing delivery objects, shallow or unavailable common ancestry, or invalid
delivery fixtures cause a nonzero exit.

## Read the checklist

- `old` and `new` bind the review scope to both base and head. Their plan digests,
  affected skills and case, pair and observation counts describe the current
  trusted delivery planner's comparison with the same pinned release.
- `changes` describes the change between candidates, including differences in
  their base trees, outstanding base delivery, policy and evidence changes
  absent from the new head, delivered paths, ordinary non-delivery paths and whether the
  committed `skill-regression.json` record changed. Its affected skills and case
  count come from comparing the two head deliveries directly. In a revert these
  can be nonempty even when the new release-relative plan requires zero runs.
- `checks` gives a status and reason for each review and verification scope.
  `recheck` means the previous scope is insufficient or needs inspection.
  `retain` means existing evidence is eligible for reuse only after verifying
  its exact binding and applicable requirements. `no_required_observations`
  means the current head delivery plan has no affected skills and the
  checklist found no outstanding base delivery or policy drift.

| Change | Checklist consequence |
|---|---|
| Same base and head, with no outstanding base delivery, policy or evidence drift | Look up existing evidence for the same scopes. |
| New head with the same tree | Verify CI and review for the new base/head and rerun applicable local checks. |
| Ordinary test change | Refresh local checks, CI and review. A matching delivery plan may retain previously verified paired observations. |
| Delivered body or activation fixture change | Refresh the checks and review. Propose a fresh paired comparison, independent assessment and owner confirmation for the new plan. |
| Revert to released delivery | Refresh revision-bound checks and review. The planner requires no observations or evaluation owner confirmation. |
| New PR base | Refresh CI, review and PR approval for the new binding. A matching ordinary delivery plan may retain observations if base delivery drift is already reflected in the head. |
| Base delivery drift absent from head | Recheck all evaluation scopes using the actual merged candidate, even on a later edit with an unchanged base ref. The head plan may have zero observations while the merged plan requires them. |
| Evidence metadata change | Inspect the changed assessment and owner record, including changed base evidence absent from the head. A matching plan may retain verified paired observations. |
| Policy file change | If there is an affected delivery, recheck its evaluation scopes against the applicable trusted policy, even when both head plan digests match. Outstanding base policy drift requires checking the actual merged candidate even when its head plan has zero affected skills. |

Outstanding base changes come from comparing the current base with each of its
merge bases with the current head, then checking which changed entries differ
from the head. This also covers repeated edits after a PR falls behind. If the
current base is an ancestor of the head, subsequent intentional reverts in the
head are part of its own plan. With multiple merge bases the checklist keeps a
conservative union of possible outstanding paths. It requires complete local
history and a common ancestor, and does not determine conflict resolution or
construct the merged tree.

Generation, validation and full-test advice refers to the repository's applicable
checks. The CI item requires verification against the actual event revision,
including the merge revision where applicable. Review binding is a digest of the
two pinned commit IDs, which fix both sides of the comparison. The command does
not simulate a merge or authenticate a review report.

The checklist uses policy 2 from the trusted local `scripts/skill_regression.py` and
shows its policy number and source hash. For a comparison under the
[release rule](../../scripts/skill-regression.md#release-rule) run `plan` on the new
candidate instead. The plan digest is the ordinary digest
of the comparison, including for the reserved native delivery. That reservation
has additional exact registration and candidate requirements, so a change to its
base/head triggers manual gate verification. Follow the
[official gate procedure](../../scripts/skill-regression.md) for all evidence
collection and confirmation. If the selected release reference or trusted policy
changes, regenerate the plans with the actual current inputs.

The presence of the evidence file is reported separately from the review scope.
Its contents, external transcripts, CI results, independent assessments and live
owner records are unverified. When existing evidence is missing or cannot be
verified, obtain the appropriate evidence before relying on it. The checklist
contains no pass verdict or authorization to begin model runs, merge or publish.
