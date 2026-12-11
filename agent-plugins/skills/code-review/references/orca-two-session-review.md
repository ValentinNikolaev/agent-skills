# Two-session review in Orca

Use this when the review must end with an independent verifier and the host is Orca. The coordinator is the session that received the request. It starts both workers itself; neither worker starts another. This is the [finder and verifier](finder-and-verifier.md) split with two real sessions instead of one.

## Contents

- [Launch](#launch)
- [Reviewer brief](#reviewer-brief)
- [Verifier brief](#verifier-brief)
- [Record the roles](#record-the-roles)
- [Check the package](#check-the-package)
- [Resume a local package](#resume-a-local-package)

## Launch

1. Resolve `ORCA` as the `orchestration` skill describes and load its guide once. Pin the reviewed head SHA and base SHA first.
2. Write each role brief to a file with the templates below. Start the reviewer, wait for its report, then start the verifier. Keep them in separate sessions:

```text
ORCA orchestration worker-start --environment local --spec-file <reviewer-brief> --worktree <checkout-at-head> --agent <agent> --model <model> --effort <effort>
ORCA orchestration worker-start --environment local --spec-file <verifier-brief> --worktree <checkout-at-head> --agent <agent> --model <model> --effort <effort>
```

3. Read each result with `ORCA orchestration worker-read --dispatch <dispatch_id>`. The coordinator, not a worker, merges them and writes `review-roles.json`.
4. Do not copy the reviewer's reasoning, confidence or proposed verdict into the verifier brief. Send only the candidate IDs, locations and failure scenarios.

If `worker-start` fails or the second session cannot start, record `verifier=inline`. That value means independent verification was **not completed**: the run stays `INCOMPLETE` for any decision that requires it, such as publication, and the report says so. Never relabel an inline pass as independent.

## Reviewer brief

```text
Role: reviewer (read-only). Review base <BASE_SHA> .. head <HEAD_SHA> in this checkout.
Use agent-plugins:code-review at depth <depth>. Do not edit, commit, push or start workers.
Return: a candidate list. Each entry has an ID (CR-001...), file:line, a category and a failure
scenario (inputs/state -> wrong result). Return an empty list when you find none.
Also return: your session ID, model, effort, depth and the head SHA you examined.
```

## Verifier brief

```text
Role: verifier (read-only, fresh session). Base <BASE_SHA>, head <HEAD_SHA>.
Contract: <intended behavior and applicable rules>. Relevant files: <paths>.
Candidates to test (hypotheses, not conclusions): <ID, file:line, scenario for each>.
Reconstruct the evidence yourself; assign CONFIRMED, PLAUSIBLE or REFUTED per the code-review
outcome rules, with quoted file:line. Do not edit the checkout; write only to <output-dir>.
If the final decisions contain no confirmed or plausible findings, rerun the named
tests red on the base and green on the head.
Run the same clean control test separately at both SHAs. Save the logs and exit codes
in <output-dir>. Collect test discovery on both clean SHAs as described below.
Return: your session ID, model, effort, depth and the head SHA you examined.
```

## Record the roles

Record each role separately in `review-roles.json`. Never merge `depth` (the review procedure) with `model` and `effort` (the worker's configuration), and give each role its own session ID and examined SHA:

```json
{"schemaVersion": 2, "candidateSha": "<HEAD_SHA>", "candidates": 0, "roles": {
  "reviewer": {"depth": "standard", "model": "<model>", "effort": "<effort>", "session": "<id>",
               "sha": "<HEAD_SHA>", "report": "review.md", "reportSha256": "<sha256>"},
  "verifier": {"mode": "independent", "depth": "standard", "model": "<model>", "effort": "<effort>",
               "session": "<other id>", "sha": "<HEAD_SHA>", "report": "verification.md",
               "reportSha256": "<sha256>",
               "replay": {
                 "red": {"log": "verifier/red.log", "logSha256": "<sha256>", "runId": "<id1>"},
                 "green": {"log": "verifier/green.log", "logSha256": "<sha256>", "runId": "<id2>"},
                 "control": {"log": "verifier/control.log", "logSha256": "<sha256>",
                             "test": "test_module.TestClass.test_unchanged",
                             "discovery": "verifier/control-discovery.json", "discoverySha256": "<sha256>",
                             "baseRunId": "<id3>", "candidateRunId": "<id4>"}}}}}
```

Save a separate report for each role and record the SHA-256 of its saved bytes.
Each report includes a line in this form, using its own role, session ID and
examined SHA.

```text
Evidence: role=reviewer; session=<id>; sha=<HEAD_SHA>
```

The reviewer report must contain one `Scope:` line with one `depth=` and one
`verifier=` field, matching the role records. Mark each discovered ID in the
reviewer report on a separate line, for example `Candidate: CR-001`. For each
candidate, the verifier report includes one `Decision: CR-001 REFUTED` line using the actual ID and
`CONFIRMED`, `PLAUSIBLE` or `REFUTED`. Record the original discovery count in
`candidates`. Supply `replay` when that count is zero or every candidate is
refuted.

Start each logged run with `HEAD=<SHA>` and record `git_status=` with the
observed status. For example, `HEAD=<SHA> session=<id> run_id=<id1> git_status= > python -m unittest -v ...`
identifies an explicitly clean checkout. Use the verifier's session ID and a
distinct run ID in each verifier run header. Save verifier logs separately from
author logs. Both red runs require an explicit `git_status=` field. For a dirty
red run, include `test_only_patch_sha256=<SHA256>` for the applied test patch
or `tree=<TREE_SHA>` for the exact base with that patch applied.
If a clean red run supplies a tree, it must be the tree of the clean base.
For a dirty green run, record `tree=<TREE_SHA>` for the tested snapshot. It must
match the published commit's tree. Save the runner output and an
`exit=<INTEGER>` line for each run. The verifier's control log must contain two
separate runs at the exact SHAs, each with explicit clean status, its own exit
`0`, and the declared control test marked `ok`.

The verifier also checks that unittest can load the exact control ID on both
revisions. From a repository you trust to import tests from, run the
[discovery collector](../scripts/collect_control_discovery.py) and save its
stdout in the record's `discovery` file. Set `--import-root` to the
checkout-relative directory from which the test module is imported.

```sh
python -I "<skill-dir>/scripts/collect_control_discovery.py" --repo . \
  --base-sha <BASE_SHA> --candidate-sha <HEAD_SHA> \
  --test test_module.TestClass.test_unchanged --import-root tests
```

The collector uses two isolated checkouts and loads the named test without
running it. Exit `0` means both revisions provide the exact ID, `1` means
at least one does not, and `2` means collection failed. Record the SHA-256
of the saved JSON as `discoverySha256`. The package checker reads that file
without importing or running tests.

### Go regression and control evidence

Join the full package import path and exact test name from the Go event fields
with `::`. Keep the complete subtest name, for example
`example.org/project/calc::TestCount/wanted`. Use Go IDs throughout a Go
package, including in the verifier control and discovery records.

Run the selected test with caching disabled and save its stdout bytes between
the SHA header and the exit line. Keep the header on one line. For a dirty
checkout, record the status entries on that line along with the patch or tree
binding described above. Keep the JSON stream intact, including the package
outcome.

```sh
go test -json -count=1 -run '^TestCount$/^wanted$' example.org/project/calc
```

In `run.json`, set `logSha256.red` and `logSha256.green` to the SHA-256 of
each complete author capture, including its header and exit line. Record the
independent captures with their own byte hashes in `replay`. Generate the
control discovery record with the same collector, passing the Go control ID
and its checkout-relative module directory as `--import-root` (default `.`).
For Go, the collector checks that the package's test files are tracked in each
isolated checkout, then runs the exact selection there. This also checks dynamic
subtests. Run the collector in a repository you trust to build and execute. Keep
the verifier's two separately captured clean control runs at the base and
candidate SHAs.

## Check the package

Before publishing, from the repository holding both SHAs:

```sh
python -I "<skill-dir>/scripts/verify_review_evidence.py" pre-publish \
  --package <evidence-dir> --repo . --candidate-sha <SHA-being-published> \
  --tests test_module.TestClass.test_named_regression \
  --expect-red "test_module.TestClass.test_named_regression=expected assertion text"
```

Pass the current publication candidate explicitly. For a historical audit, pass
the historical SHA explicitly. List the exact IDs in `--tests` and supply an
`ID=TEXT` entry for each expected red test. For unittest, the text must appear
in that test's assertion message. For Go, the named test must emit its own
`run` and `fail` events and the expected diagnostic in output attributed to
that test. The named test must emit its own `run` and `pass` on green. For
untagged Go output, the checker requires each diagnostic from the expected
failure to contain the expected text. Untagged output gives `t.Log` and
`t.Error` the same format. Confirm the failure cause against the test source
during independent review.

After publishing and CI, run `post-publish`. Under `publication.ci` in `run.json`,
record `workflowFile` (the filename under `.github/workflows/`), numeric `id`
and `attempt`, `expectedJob` (its YAML key or unique display name), and a
nonempty `steps` list of required steps. Include the run's
`path` from the GitHub Actions API in the saved CI evidence alongside the
head SHA, run ID, attempt and job steps. The workflow display name alone cannot
identify the file.

The checker also draws named step requirements from the resolved job. When a
workflow-derived conditional step is recorded as skipped, save the evidence
needed to decide its condition. For `steps.<id>.outputs.<key>` comparisons, put
the recorded producer values in the saved job's `stepOutputs` mapping keyed by
step ID and output key. For `github.event_name` comparisons, save the run's
`event`. The checker supports literal booleans and equality or inequality against quoted strings.
If it cannot verify that a skipped step was inapplicable, it reports a failure.
An explicitly required step must succeed. When a roles record accompanies
post-publish evidence, its candidate SHA and both roles' examined SHAs must
match the published head.

The checker compares the recorded SHAs, patch, test and role evidence, the
expected generated copies, and the PR and CI results. Inspect each failure's
`code` in the JSON report, such as `VERIFIER_INLINE`, `VERIFIER_MODE_MISMATCH`,
`STALE_SHA`, or `CI_STEP_SKIPPED`. The checker reads saved artifacts and Git
objects. Its [overlay manifest](shared-resource-overlays.json) identifies the
shared resources included in generated copies. Reviewers assess the substance
of the reports separately.

## Resume a local package

Use [the resume collector](../scripts/resume_review_run.py) from a checkout at
the exact candidate commit. The coordinator owns the local package directory
and its publication records. Supply the test-only patch as `test-only.patch`
for a new package. The collector creates `run.json` with the two SHAs and patch
hashes, or reads the existing manifest and preserves its fields. It uses the
same pre-publish validator described above and reads fresh evidence on each call.
For Go, place `red.log` and `green.log` in the package before initialization so
the collector can record their byte hashes in `run.json`. If reusing an existing
manifest, record the original log hashes before approval. To replace a bad
capture before approval, update both the saved log and its matching hash in
`run.json`, then rerun the collector. After approval, use a fresh package and
obtain approval for the new captures.
Saved JSON may include a UTF-8 byte order mark, as produced by Windows PowerShell.
Hash-bound evidence still uses the exact saved bytes.

```sh
python -I "<skill-dir>/scripts/resume_review_run.py" --package "<evidence-dir>" \
  --repo . --base-sha "$BASE" --candidate-sha "$HEAD_SHA" \
  --tests test_module.TestClass.test_named_regression \
  --expect-red "test_module.TestClass.test_named_regression=expected assertion text"
```

Repeat the same command after each step or a restart. Read the JSON `stage`
before deciding what to do.

| Stage | What the coordinator does |
|---|---|
| `prepare_test_patch` | Supply the regression-only patch in the package. |
| `collect_review_evidence` | Supply the Go author logs if initialization is waiting for them. Use any pre-publish diagnostics to correct the evidence. |
| `await_approval` | Check the substantive review verdict and obtain human authorization for this candidate. Then repeat with `--approve-sha <candidate-sha>`. |
| `ready_to_publish` | When ready to start, repeat with `--begin-publication`. |
| `publish_exact_sha` | Use the one-time handoff to publish the JSON `candidateSha`. Check the current head and the destination before sending anything. |
| `reconcile_publication` | Check whether publication occurred before the interruption. If a PR exists, capture its receipt. Before continuing an interrupted publish with the same handoff, confirm which external actions already occurred. |
| `verify_publication` | Supply or correct the saved PR and CI evidence. The collector returns diagnostics from the post-publish validator. |
| `complete` | Both evidence checks passed. The collector returns the saved post-publish result. |
| `stale_snapshot`, `invalid_approval` | Restore the intended checkout and review inputs, or use a new package for a different snapshot or approval scope. |
| `evidence_changed`, `invalid_input` | Wait for the coordinator to finish writing evidence, or correct the input diagnosed by the collector. |

The approval record binds the exact SHA, test scope and independent role
records. For Go it also binds the author log hashes. A new review on the same
SHA can require fresh approval. Two concurrent
`--begin-publication` calls against the same directory produce at most one
`publish_exact_sha` response. Once the handoff is saved, a restart can reconcile
publication from the receipt, even if the response from the original command was lost.
A saved PR receipt for the approved head also records that publication has
started, even while CI is pending. A later run with a missing receipt then
asks the coordinator to reconcile publication.
Use a writable local filesystem that supports renaming without overwrite on
Windows or hard links on other platforms. These operations publish metadata
atomically across processes. Writers should finish updating evidence files
before a collector invocation.

Exit `0` means `publish_exact_sha` or `complete`. Only `publish_exact_sha`
is a request to publish. Exit `1` means a step is pending or blocked, and
exit `2` means input could not be read. The collector runs local Git reads and
the evidence validator. The coordinator handles tests, external publication,
CI capture, and assessment of the review verdict.
