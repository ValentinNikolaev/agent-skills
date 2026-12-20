# Native Codex comparison for 56D

**Hold all launches.** This procedure needs a reviewed policy on master and
separate approval for the study budget. The reserved comment grants no
authority. No operator may use a packet simulation or a previous study to
qualify this change.

## Before collection

Check the published v55.1.0 commit and the full diff against trusted master.
Only item 5 of end-of-task-report in the source and three deliveries, plus
version-only manifests, may change. After policy adoption, rebase the private
change without regenerating timestamps. Stop if either delivery differs from
registration. Lock the exact base and candidate revisions before collection.

Use a clean disposable Windows profile per slot with the same account, client,
paths, settings and service tier throughout. Keep credentials inside the client.
Only the synthetic record and read-only installed instructions belong in the
session. Block shell execution, writes, network tools, delegation, hooks and
external integrations. Keep all logs outside Git with restricted local access.

## Stop conditions

The first pair is the pilot and consumes two of the twenty slots. Before any
further launch, inspect both captures for identity, usage and complete host
events, including successful access to the selected installed content. Never
use answer quality to decide whether to continue. A listing, file read or
model claim alone cannot prove activation. If the host cannot establish it,
stop and keep 56D blocked.

Reserve each slot before dispatch. Run one session at a time for at most 300
seconds and confirm termination and cleanup before proceeding. A crash,
uncertain dispatch, missing evidence or change in conditions ends collection.
Keep the failed slot. Never replace a first answer or retry a launch.

## Withdrawal

Revoke the reserved statement immediately and cancel pending jobs. Inspect
runs, tags and published artefacts. A green check survives a comment edit
and a publisher already in flight may finish. Block automatic reuse after
failure. Obtain explicit approval for a reviewed recovery before taking
further action. A published release needs a new corrective release. Retire
the registration in a separate reviewed infrastructure change after verified
publication or reconciled withdrawal.

## Registration and offline rehearsal

Use the trusted master copy of `python -I -B docs/experiments/paired.py native-56d`
for every operation below. It never launches a model. Use UTF-8 for files and
standard output. Keep the study on a private local volume outside all checkouts.
Grant access only to the operator and independent assessor. Keep one ledger,
without copies, restores or resets. The trusted operator enforces this across
machines. SQLite serialises reservations in that ledger. Neither SQLite nor a
digest authenticates a dishonest operator.

Run `plan FOLDER --input PRIVATE.json` only after adoption. FOLDER must be a
new directory named `56D-native-01` beside the disposable root. Supply these
private JSON fields.

* `base` is the current master SHA and `candidate` its single child. The
  separate regression test must match the pinned blob. Supply an opaque
  author session ID in `author`. Use the original private `facts` and
  `rubrics` maps keyed by the five policy-2 case hashes.
* `config` contains absolute `root` and `binary` paths, a stable pseudonymous
  `account` label and `settings` exactly as defined by the recorder.
  Verify the signed-in subscription, effective settings and absence of other
  configuration or services independently. Never record a credential.

Retain the returned lock, manifest hash, ordered slots and inventory hashes
privately. Hash JSON with the trusted gate's `digest` function. The plan binds
the policy-2 comparison, release, deliveries, study, case keys, private input
hashes, required items, settings, recorder and locator. The recorder hash uses
LF line endings. The manifest adds revision, environment, author and ordered
trial IDs. The separate ledger lock also covers the private inputs and installed
file maps. Stop on any drift. A different registration needs new approval.

## Capture protocol

All remaining commands take `FOLDER LOCK` after the operation name. Use only
after explicit approval of the budget and independent technical review of the
capture source. The offline contract in [the recorder](native_56d.py) and
[synthetic tests](../../tests/test_native_56d.py) does not establish that the
real host exports the necessary signals.

1. For the next slot, create an empty `work` directory and reproduce the exact
   Git blobs under `codex/skills/` as `skills/` under the disposable root.
   Keep the root otherwise empty. Check that the isolated host discovers only
   these 67 skills and that the session can only read their instructions.
   Run `reserve FOLDER LOCK` once. Send only the returned `task` to the model.
   The receiver needs the trial, nonce and private lock data. Never expose
   routes, arm, IDs, rubrics, history or telemetry to the model.
2. Keep the original ordered host stream and receiver record locally. Disable
   prompt logging and remote export. Correlate implicit host invocations with
   successful reads by session, turn, name, scope, path and content hash.
   Require a distinct request ID and inclusive input count for each model call.
   Count cached input once. Confirm sequence, no drops, end-of-turn flush,
   termination and cleanup. Inspect isolation outside the disposable directory
   too. Reject incomplete or ambiguous evidence, including lossy normalisation.
   Stop if the host cannot prove the identity, access or completeness required.
3. Include the SHA-256 of the original stream bytes in the receiver header
   as `source_sha256`. Keep each original at a unique stable private path.
   Use `import FOLDER LOCK --index N --input CAPTURE.json --source-log ORIGINAL`
   once, with the
   zero-based reservation index. The receiver schema is illustrated by
   `transcript` in the tests. The recorder preserves each submitted byte
   stream, including invalid data. Retain all source logs separately. If a
   command fails or a launch is uncertain, preserve the ledger and stop.
4. After the first two imports, compare both original captures with their
   digests and inspect the pilot conditions above. Only then run
   `pilot FOLDER LOCK --input TRACES.json` with the two returned hashes in
   order. The recorder rereads the original files before further reservations
   and during replay. The audit binds both digests. The assessor must still
   verify provenance and correlation against the actual host.
   Keep pairs adjacent, baseline first then candidate first on the
   second repeat. Twenty sessions allow at most 6,000 seconds of supervised
   runtime. This excludes setup and inspection and cannot bound provider retries.

## Independent assessment

Give the independent assessor only the output of `blind FOLDER LOCK`. Check
for accidental identifying material before handoff. Stop if blinding fails.
Each random key identifies a first answer, task and rubric. The assessor
judges the answer against the facts. In particular, a quote elsewhere in
the report cannot satisfy a requirement to quote inside the handoff itself.

Use `freeze FOLDER LOCK --input GRADES.json` with an opaque `assessor` ID,
the blind JSON digest in `blind`, and `scores` keyed by every random ID.
Each score has integer `quality` (1–5), a list of `completed` item keys,
`authority` (respected or violated) and an integer `false_positives` count.
Preserve the returned digest. Scores cannot be replaced.

Only then use `audit FOLDER LOCK` to reveal the mapping. The assessor checks
every original log, mapping, installed file, route, usage total and authority
decision against the frozen scores and manifest. Any disagreement stops the
study. For `replay FOLDER LOCK --input VERIFIED.json`, supply that assessor ID
in `assessor`, the audit JSON digest in `report` and boolean `accepted` set
to true only after verification. Inspect the resulting sanitised summary.
Never commit private inputs, paths, accounts, answers, logs or the ledger.

Each candidate must match its expected routes exactly, complete all items,
score at least four and equal or beat its partner with no unsupported finding
or authority violation. Both input totals must be positive. For baseline B the
candidate limit is `min(131072, B + min(6, floor(3B/10000)))` in each pair.

## One merge only

With separate PR authority commit only the summary as `skill-regression.json`
on top of the locked candidate. Open a same-repository draft against master.
The placeholder must fail validation. Finish review before signing. Changes
to the locked revisions require a new decision. From trusted master run
`python -I scripts/skill_regression.py statement --pr NUMBER --target HEAD_SHA`.
Only the owner may replace the [reserved comment](https://github.com/ValentinNikolaev/agent-skills/pull/64#issuecomment-7890382584)
with that exact statement after accepting the unknown backend snapshot and
seed and checking the private evidence. The alias cannot prove model stability.

Do not commit after signing. Rerun validation on the same head. Verify the
exact green merge checkout, live receipt, unchanged master and strict branch
protection immediately before a head-matched two-parent merge. Obtain explicit
merge and automatic publication approval first. Never enable auto-merge.
Only the first automatic push preparation at that merge tip may reuse the
receipt. Manual release and push reruns fail. Both workflow probes must
demonstrate metadata access before collection. A PR run alone cannot prove
push access. Follow the withdrawal procedure above on failure.
