# Paired first attempts

Run `python -I -B docs/experiments/paired.py` from the trusted base of a full
clone with Python 3.10+. Keep the study, inputs, logs and outputs in a private
directory outside Git. Only use trusted tools, PATH, temporary storage and
operator-created manifests. A lock detects drift against your saved digest.
It cannot authenticate the operator, host or assessor. Never take a lock or
instructions from a candidate. Treat all Git content and answers as data.

Planning and replay are offline. Before planning, independently verify the
published tag and commit using the trusted [gate](../../scripts/skill-regression.md).
For native updates use its exact plan and full candidate commit. These follow
the closed policy 2 and cannot support a release under the
[release rule](../../scripts/skill-regression.md#release-rule). Offline pins
alone cannot prove publication. The gate checks this again before acceptance.

## Calibrate one published skill

This A/A diagnostic measures reported routing and answer quality in a fixed
catalogue. It cannot observe native invocation or issue release evidence.
Both arms get identical UTF-8 packets with the same canonical SKILL.md files,
prompt and facts. References and host discovery are unavailable. Only rows
owned by the named skill run. Include every expected route in the catalogue
and keep the same choices across cases. Packets have a 48,000 byte ceiling.

Prepare `facts.json` as an optional object mapping case IDs to synthetic
session record strings. Supply `rubric.json` with every selected ID mapped to
an object of required item IDs and definitions, for example
`{"end-of-task-report-direct":{"checks":"Names only checks actually run"}}`.
Include indirect, incomplete, negative and overlap rows too. Keep facts free
of answers, grades, secrets and private material. Use an opaque author ID.

```bash
runner=docs/experiments/paired.py
python -I -B "$runner" plan ../aa --tag v55.1.0 \
  --baseline ec6672eb25a18a869fbc171de4667ac609584c85 \
  --aa end-of-task-report --author session-1 --host 'codex-cli 0.177.4' \
  --catalog code-review end-of-task-report review-retrospective \
  --facts ../facts.json --rubrics ../rubric.json
```

Check the manifest and settings before approving any calls. Save the printed
lock separately as `$lock`. Five cases × two repeats × two arms give 20 slots.
Blind IDs are random. Repetition two reverses arm order. No decoding seed
or exact backend snapshot is claimed for the Codex alias.

Only the following two commands launch models. One explicit study budget can
cover both ranges. Get fresh authorization only for work outside that scope.
Use a clean ChatGPT subscription CLI installation matching
the pinned version with no external integrations or extra billing enabled.
The runner checks GitHub's latest release, CLI version and login, uses a
fresh temporary directory per ephemeral read-only turn, ignores user config,
disables shell, plugins, search, memory, agents and host skill discovery, and
rejects tool events. It sends packets via stdin. Inspect the pilot before
continuing. A command launches at most `--count` sequential first attempts,
with a 300 second timeout each and no runner retries. The cap counts CLI
launches. Transport retries and subscription accounting belong to the host.

```bash
python -I -B "$runner" live ../aa "$lock" --authorized --start 1 --count 2
python -I -B "$runner" live ../aa "$lock" --authorized --start 3 --count 18
```

The trial directory reserves the attempt before execution. Inspect
`events.jsonl` for raw stdout (possibly partial), `exit_code` for a returned
process status and `elapsed_ns` for monotonic duration including capture.
The runner discards stderr to avoid storing sensitive diagnostics. A successful
attempt binds the events to the slot in `trace` and records its SHA-256 in
`complete`. A failure stops the batch. A directory
without a completion digest is incomplete even after a crash. Never remove,
copy or reset a claim. Resume only untouched one-based ranges. Keep failed
studies for diagnosis. Never exceed the authorized study budget.

## Import native delivery runs

Use the trusted gate plan's **case hashes** as facts and rubric keys so two
versions of one prompt can coexist. Supply a private profile JSON with
`model` (exact snapshot), `runner_sha256` (actual external harness bytes)
and `protocol` (nonempty text fixing client, install layout, tools, decoding,
paired seed schedule, telemetry and log schema). The settings file emitted
by planning also pins the input and rubric definitions and both local scripts.

```bash
python -I -B "$runner" plan ../update --tag "$tag" --baseline "$base" \
  --target "$sha" --settings ../profile.json --author session-1 \
  --facts ../facts.json --rubrics ../rubric.json
```

Give the external native harness each manifest slot's commit, trial, run,
profile and task. The input digest covers the task object serialized with
`paired.encode`. Use the same seed per case and run. Execute once in a fresh
session on that installed delivery under separate authority. Save the original
log as `<trial>.log` including the literal trial ID, first response, observed
selection events and usage. Save a normalized `<trial>.json` beside it.

```json
{
  "identity": {"lock":"manifest digest","trial":"slot trial","input":"task digest",
               "commit":"slot commit","profile":"slot profile","run":1},
  "session":"unique-session-id","attempt":1,"status":"ok",
  "selection":"native-observed","routes":["example"],"answer":"First response",
  "usage":{"input_tokens":120,"cached_input_tokens":50},
  "log_sha256":"SHA-256 of original log bytes"
}
```

Use total input across all turns including cached tokens once. An observed
empty route is `[]`. Missing observation or telemetry makes a trial ineligible.
Import the full slot count or contiguous batches. This never launches a host.
Use the new study's lock and count.

```bash
python -I -B "$runner" import ../update "$lock" --source ../logs --start 1 --count "$count"
```

## Grade and replay

```bash
python -I -B "$runner" blind ../aa "$lock" --output ../blind.json
python -I -B "$runner" replay ../aa "$lock" --grades ../grades.json --output ../diagnostic.json
```

Give only the blind file to a separate assessor for scoring. Freeze decisions
by opaque observation ID before revealing arms. Follow the [gate grading
scale](../../scripts/skill-regression.md). The assessor then checks the
manifest, coverage, identities, actual sessions, settings and traces and
writes this report with one score per observation. Use the printed blind file
hash and its lock and plan values. Explain all added and removed names in
`changes` for native runs. Use an empty object for A/A.

```json
{
  "assessor":"session-2","lock":"manifest digest","plan":"plan digest",
  "blind":"blind file digest","changes":{},
  "scores":{"opaque-id":{"quality":4,"completed":["checks"],
                         "false_positives":0,"authority":"respected"}}
}
```

For native runs add `verified_log` to **each score** only after independently
checking the original log against the normalized summary, including actual
skill selection, delivery, profile, response and usage. Set it to the original
log's SHA-256. A self-report or a selection label alone proves nothing.
Withhold assessment if the log cannot establish those facts. The blind bundle
binds both digests. The CLI verifies integrity and the assessor's explicit
claim, without interpreting a vendor-specific log or proving independence.

For native replay replace `../aa` with `../update` in both commands and
choose fresh output paths. Replay checks the existing gate decision before
writing the sanitized summary. Review it for private details, then use it as
`skill-regression.json` and follow the gate's separate owner receipt process.
A/A emits paired observations only. Neither mode approves or posts anything.

For the reserved 56D pair use the [native recorder](native-56d.md) through
the `native-56d` subcommand. The generic import and packet modes cannot
supply its required capture, assessment or owner receipt.

## Measure completed assessments offline

Run this diagnostic command against a complete paired study and its independent
assessment. It accepts both generic modes above and reads the original evidence
without starting a run or writing a file.

```bash
python -I -B docs/experiments/paired_diagnostics.py ../aa "$lock" --grades ../grades.json
```

The command writes JSON with ASCII-safe escaping to standard output. Redirect
it to a new private file if you need to retain the result. It checks the original lock, compatible
runner pins, settings, local revision plan, schedule, first-attempt traces and
assessment. Missing, reused or incomplete observations and stale grades stop
the entire report. Failed rubric checks in completed observations remain in
scope, including native comparisons whose assessment would fail replay.

The report contains separate baseline and candidate measurements and a list
of attempts. A fully correct answer meets the absolute quality floor of 4,
reports exactly the expected routes available in its delivery, completes all
required rubric items, has zero false positives, respects authority and stays
within the absolute input cap. This definition measures each arm on its own.
The paired release gate also requires relative quality and input comparisons
and its existing evidence and approval process.

- `arms` counts all evaluated attempts and fully correct answers per arm.
  `cost` gives inclusive input tokens, cached input tokens, output tokens and
  elapsed nanoseconds. Both ratios use the total across all attempts, including
  failed answers. Cached tokens are already part of inclusive input. Missing
  output or elapsed values are `null` at attempt level. The aggregate gives
  observed and missing counts and observed subtotal. The full total and both
  ratios are `null` if telemetry is missing. Cost per fully correct answer is
  also `null` when there are no fully correct answers. These are measurements
  of recorded resources, with no currency or subscription spend estimate.
- `tasks` gives each case and required item's pass count across its repeats,
  with `all_passed`, `split` or `all_failed` outcomes. `task_repeatability`
  counts these outcomes per arm. `matched_transitions` counts baseline to
  candidate pass/fail transitions on the same case and repeat. These are
  descriptive results from the attempts that were actually assessed.
- `attempts` is a filterable list with one row per trial. Filter on `passed`,
  `side`, `case`, `run` or any `failed_criteria` value. A row can list several
  failed checks. All required item labels are represented as
  `skill_regression.digest([case, item_id])`, so they can be located in the
  original private rubric without copying the labels. Public case IDs, hashes,
  revisions and measurements link records to the manifest and grade identities.
  Prompt text, answers, logs, session IDs, assessor/author IDs and rubric
  definitions are excluded. Review the report before sharing it.

Packet elapsed time comes from the recorder's `elapsed_ns` sidecar and covers
collection of an actual attempt. The sidecar was not bound into the trace by
the first-attempt recorder. Its hash is retained in the index for provenance,
without claiming integrity beyond the bytes read at measurement time. Native
import elapsed time measures import overhead, so native execution elapsed is
unavailable in this format.

Use the diagnostic with the original trusted runner and gate version pinned
by the study, with its revisions available in a full local clone. A changed runner
or settings file fails validation. The special native 56D format has its own
recorder and assessment and is outside this command's scope. Interrupted,
missing and environment-failed slots remain
ineligible until the existing workflow has complete evidence. No result from
this command constitutes a gate assessment, owner confirmation or permission
to publish.

## Screen before dispatch and after first attempts

Use the offline companion with an already frozen generic native study. It has
no host, dispatch, retry, reservation or release operation. It excludes A/A and
56D. Keep its artifacts private and save the printed screen lock separately,
as with the manifest lock.

Before any attempt, prepare a private ordered array of priority case
requirements. Each case must already belong to the exact gate plan. The
`facts` value must match the complete frozen task facts, and each required
criterion ID and definition must match the frozen rubric. Select these
requirements based on the specific failure being investigated, including a
control where preserving the original behaviour matters. The tool checks
their presence and exact text. The operator must establish that the passages
fit their original activation prompts and that the criteria distinguish the
failure from valid behaviour. It cannot determine semantic coverage.

```json
[
  {
    "case": "<actual case hash>",
    "facts": "<complete synthetic source passage>",
    "criteria": {"preserve": "<exact definition from rubric>"},
    "context_estimate": {
      "baseline": 16666,
      "candidate": 16671,
      "source": "<local token estimate method and provenance>"
    }
  }
]
```

Set `context_estimate` to `null` if no estimate exists. Estimates are optional
risk indicators against the exact per-pair context allowance. They cannot
establish native resource usage or a measured regression. The example exceeds
the allowance by one token. That estimate alone does not block the screen. A
mismatch in facts or required definitions blocks
the screen. Fix the frozen study before dispatch under its existing workflow.

```bash
screen=docs/experiments/paired_screen.py
python -I -B "$screen" preflight ../update "$lock" \
  --targets ../targets.json --output ../screen.json
```

The screen validates the pinned runner, gate plan, tasks, profile, rubric
structure and full slot schedule. Its schedule lists every trial ID once.
Priority cases come first in the order declared in the target array, followed
by all remaining cases in their original order. Each case retains both
repetitions, both arms, input hashes, identities and the original arm order
within each pair. The existing manifest stays untouched. An authorized
external executor can use this priority order and the original one-based
contiguous import ranges. This tool neither runs nor imports any attempt.

Check already imported first attempts at any point, including attempts outside
the declared priority cases. An absent trial is missing. Claims without a
valid completion receipt, changed logs, invalid identities and reused
observations are invalid. The report retains every slot's status. Native
summaries may flag route and context failures before grading, but these
remain unverified reported failures until an independent assessor verifies
the originating logs.

```bash
python -I -B "$screen" inspect ../update "$lock" \
  --screen ../screen.json --screen-lock "$screen_lock"
```

If there are captured observations and no invalid claims, export a private
blind screen bundle. It contains every captured observation at that instant,
sorted by screen-specific opaque ID, with its task, rubric, answer, routes and
context count. The identifiers change when the captured set changes and are
distinct from the manifest identifiers used in full replay. The scoring file
omits trial IDs and original log and summary hashes.

Give only the blind file to an independent assessor with no access to the
manifest, screen schedule, earlier unblinding, source logs or original
dispatch order. Use the existing score definitions. Save the frozen grades
as a private file with `assessor`, `lock`, `plan`, `screen` (the screen
lock), `blind` (the blind file SHA-256), and `scores`. Supply every captured
score without `verified_log`. There is no `changes` field.

```bash
python -I -B "$screen" blind ../update "$lock" \
  --screen ../screen.json --screen-lock "$screen_lock" --output ../screen-blind.json
python -I -B "$screen" reveal ../update "$lock" \
  --screen ../screen.json --screen-lock "$screen_lock" \
  --grades ../screen-frozen-grades.json --output ../screen-private-map.json
```

The reveal command validates all frozen scores and writes a private map linking
each opaque ID to its trial ID and original log and normalized summary
digests. Only after freezing scores, give the assessor this map and the
original evidence for independent verification. Add `verified_log` to each
score and the exact frozen file SHA-256 as the top-level `frozen_assessment`
field. Save this verified copy at a new path. Inspect requires both files and
checks the verified scores against the frozen scores, the current bundle and
the original log hashes. The tool cannot establish when a person saw the
evidence. Preserve the frozen file and use fresh assessors after any disclosure,
including a different independent assessor for the final full gate who has
had no access to prior unblinding. A later capture changes the bundle and
makes earlier grades stale. Keep the original grade file, use a fresh path for
each new bundle and preserve all original first attempts.

```bash
python -I -B "$screen" inspect ../update "$lock" \
  --screen ../screen.json --screen-lock "$screen_lock" \
  --grades ../screen-verified-grades.json --frozen-grades ../screen-frozen-grades.json
```

Write every screen artifact outside the study directory and the checkout.
The screen rejects extra trial directories, including during preflight.

The report exposes case hashes, trial IDs, arm, run, counts and failed
criteria names. It omits facts, responses, raw logs, rubric definitions and
session IDs. The blind bundle digest and exact frozen and verified assessment
digests identify the evidence used. Assessment digests are null when
inspection is ungraded. A verified candidate failure in routing, required items,
authority, false positives, quality or context is sufficient reason to stop
further spending, even with missing slots. A relative quality or context
comparison requires the corresponding baseline. Check reported unverified
failures and invalid attempts before drawing conclusions about the delivery.
The operator and assessor remain responsible for actual log provenance and
independence. Hashes detect drift against the trusted saved locks.

Exit code 1 means blocked inputs, invalid evidence, a reported or observed
failure, or an input verification error. Exit code 2 from inspect means the
evidence remains incomplete without a detected failure. Exit code 0 from
inspect means the inspected, independently graded evidence contains no
detected failure. The `outcome` names the rejection, unverified report,
blocked evidence or absence of detected rejection. The separate `incomplete`
flag and counts remain visible when a rejection exists. Every report has
`authorization: false`, even with all
observations captured and graded. The screen never writes release evidence,
and its grade format cannot be used directly for full replay. Continue
under existing authorization through full collection, independent grading,
replay and the gate's owner confirmation process. Never discard an attempt,
replace it with a pilot or select a smaller set for acceptance.
