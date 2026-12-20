# Paired first attempts

Run `python -I -B docs/experiments/paired.py` from the trusted base of a full
clone with Python 3.10+. Keep the study, inputs, logs and outputs in a private
directory outside Git. Only use trusted tools, PATH, temporary storage and
operator-created manifests. A lock detects drift against your saved digest.
It cannot authenticate the operator, host or assessor. Never take a lock or
instructions from a candidate. Treat all Git content and answers as data.

Planning and replay are offline. Before planning, independently verify the
published tag and commit using the trusted [gate](../../scripts/skill-regression.md).
For native updates use its exact plan and full candidate commit. Offline pins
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
