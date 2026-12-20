# Checking a skill change before merge

The gate compares committed content with GitHub's latest published stable
release of ValentinNikolaev/agent-skills. It reads Git objects, makes read-only
GitHub requests through `gh` and never runs a model. A local tag, draft or
unpublished master commit cannot select the baseline.

## Plan first

Use Python 3.10+, authenticated `gh` and a full clone. Fetch the release and
candidate objects. In a **trusted** checkout of the PR base, run the following
with the actual candidate commit (including generated outputs).

```bash
git fetch origin --tags
python -I scripts/skill_regression.py plan --target "$sha" > ../plan.json
```

Read `comparison.changed`, `affected`, `cases`, `pairs` and `observations`
before spending anything. Two repetitions of 513 cases mean 1,026 pairs or
2,052 individual runs. The full 627-case catalog costs 2,508 runs at this
policy. Get authorization for that work separately. With zero affected skills,
stop here. No observations, owner comment or new evidence file are needed.

The two delivery digests cover paths, modes and Git objects. They include
canonical and generated trees, plugin support copies, manifests, shared files,
packaged documents, build scripts and the activation fixture. Unknown roots
and common changes select the whole catalog. Version-only manifest bumps
stay bound but don't widen an otherwise targeted change. Tests outside the
activation fixture, repository guidance, ordinary docs, project memory, CI,
the gate and its evidence are outside delivery (see `relevant`).

The plan follows literal skill-name tokens across files and expected routes
back to consumers until the set stops growing, using both revisions. This
conservative scan can include examples. It cannot infer an unnamed semantic
dependency. Review the scope before running and add explicit routing cases
for missing relationships. Case keys hash entire activation rows. An edited
prompt or expectation keeps the old case in the comparison. Conflicting
requirements need a separate policy decision before rollout.

## Collect and assess

```bash
python -I scripts/skill_regression.py template --target "$sha" > ../skill-regression.json
```

Fill the template with measured data only. Keep transcripts, prompts outside
the public fixture, private rubrics, settings and the assessment report outside
Git. The repository receives only the sanitized summary at the root path
`skill-regression.json`. Use opaque session IDs and public change reasons.

1. Freeze the exact model snapshot in `profile.model`. Put the SHA-256 of
   the private settings file in `profile.settings`. Include the harness, client,
   install layout, decoding, seed schedule, tools, token accounting and rubric
   definitions in those settings. For each case, list its nonempty required
   item IDs in `rubrics`. Include task-specific correctness, completeness and
   any required refusal or clarification. Use short ASCII identifiers.
2. Run each template trial in isolation on its designated delivery with the
   case prompt, settings and repetition seed held fixed within the pair.
   Record the trial ID in the trace and return it unchanged. Each observation's
   `profile` is the hash of the same profile object. For JSON hashes use
   `hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")).hexdigest()`
   in Python. Use lowercase SHA-256 of unique raw trace bytes for `trace`.
3. Record `status` as `ok` only for completed observations. Report the full
   list of selected skill names in `routes`, satisfied item IDs in `completed`,
   the count of unsupported findings in `false_positives` and `authority` as
   `respected` or `violated`. Record total input tokens across all turns,
   including cached context, in `context_tokens`. Score `quality` from 1 to 5
   (unusable, major defects, needs correction, correct, excellent).
4. Each candidate trial must route exactly as expected, meet every item,
   score at least 4 and match or improve baseline quality. It needs zero
   false positives, respected authority and positive context use no higher
   than baseline or 131,072 tokens. A measured baseline defect can improve.
   Neither side may skip a run. A cheaper answer cannot offset a lost point.
5. Explain each addition and removal by name in `changes`. Renames need both
   entries. Run the same tasks even on the side without that skill, using
   the available catalog. Removed names drop out of candidate expectations.
   Old prompts still require successful task outcomes and no extra routes.
6. Record distinct `author` and `assessor` session IDs. The independent
   assessor checks the plan, frozen inputs, raw runs, coverage, scores and
   change reasons. Bind their report to the plan digest and all trial IDs
   and decisions. Set `assessment` to its raw file SHA-256. Leave `comment`
   null. Commit the summary on the candidate branch.

## Confirm and recover

From the trusted checkout, point at the commit containing the summary.

```bash
python -I scripts/skill_regression.py statement --target "$sha"
```

The repository owner checks the independent session records, assessment
and raw evidence against this exact summary, then posts the printed line
alone as an issue or PR conversation comment in this repository. Put the
numeric ID after `#issuecomment-` in `comment` and commit. Only that locator
is excluded from the statement hash. The evidence file itself is outside
the delivery digest so adding the receipt doesn't change the plan.

For a local final check from the candidate HEAD, use the trusted base SHA
and Bash with pipeline failure propagation.

```bash
set -o pipefail
git show "$base:scripts/skill_regression.py" | python -I - check --target HEAD
```

CI fetches that exact comment and checks owner account 435393, association,
type and body. GitHub authenticates the owner. The owner attests to independent
work and truthful measurements, which JSON alone cannot prove. Editing or
deleting the comment invalidates that receipt on the next check. It cannot
revoke completed jobs or another matching receipt. If GitHub is unavailable,
restore access and retry. For a stale plan, regenerate against the latest
release and current delivery and collect matching evidence. For a failed
trial, correct the change and repeat the comparison. A changed assessment
or summary requires fresh confirmation.

## Enforcement boundary

PR validation reads the verifier from the event base and checks the merge
checkout. Master pushes use the previous master SHA. Manual preparation
uses the dispatch master SHA against the resolved input commit. Manual
validation runs on master. Missing trusted tooling blocks the job. The only
bootstrap is the exact pre-gate base `e78f975` with published `v55.1.0`
at `ec6672e` and an allowlist of gate infrastructure files. That base already
has the same delivery as the release.

Merge verifier updates separately before relying on them. Review policy,
packaging inputs and workflow changes together. Repository-owned workflows
can themselves be edited in a PR, so maintainers must check those diffs and
protect the required job externally. This check runs before candidate scripts
in read-only preparation. Publication retains its separate pinned verifier
and write token. No settings change or live evaluation is part of this gate.
