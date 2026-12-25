# Collect subscription failures offline

When a native attempt stops, preserve the original files and stop dispatch.
Use the trusted checkout that defined the checks. Pass each saved reservation
and its trace together. Add a comparison plan and assessment if available.
Both options can repeat. The command reads the files you name, prints one
JSON report and makes no network requests.

```powershell
python -I -B docs/experiments/subscription_diagnostics.py `
  --attempt ../private/a/reservation.json ../private/a/trace.json `
  --attempt ../private/b/reservation.json ../private/b/trace.json `
  --study ../private/comparison.json ../private/evidence.json
```

Use private regular files. Never commit the inputs or run commands from
a trace. Keep the report with the local checkpoint. Locations count from
one within each option. For example, `study.1.pair.2.candidate` identifies
the second pair in the first assessment. The output omits file paths,
commands, answers, identifiers and exception text.

- `failed` means the recorded values disagree with a check, an input
  could not be read, or the unchanged subscription gate rejected the study.
- `blocked` means missing or malformed prerequisites prevented a check.
  Inspect the input error first. Other records and independent checks still run.
- `manual` means the command timestamps coincide, a single command
  and open cannot be paired, or a verified timing sequence precedes
  the item notification. Inspect the verified native action and origin
  records. A timestamp mismatch alone cannot establish a wrong skill.

For a single matched Codex startup command, `timing` lists the item span
in milliseconds, the interval from exec to open in microseconds and the
signed open offset from the item start in microseconds. A negative offset
can occur because [Codex starts the process before emitting the item](https://github.com/openai/codex/blob/50c90d2e9294930c2a5ee77eb106498f1e2a096e/codex-rs/core/src/unified_exec/process_manager.rs#L574-L692).
The command timer also starts after the process launch. Never add a
grace period or use a zero duration as permission to skip validation.
The native observer must match the pinned executable, literal arguments,
same-thread open, exact output, both watches and complete action order.
The turn, prior user message and completion still bound an early open.
This interpretation applies prospectively to the verified client only.

The command exits with 1 for any reported issue, 2 for incorrect arguments
and 0 when its checks found no issue. All reports are diagnostic only.
It checks native identity, markers, self-test, selected usage counters and
available source records. For an assessment it calls the trusted subscription
decision and separately checks schedule, profiles, candidate floors, first
attempts, channel and context. A partial assessment still fails the full
decision. The first rejection inside a compound gate can hide related defects.
The diagnostic covers independent checks, not all possible failure causes.
`--study` applies the [closed protocols](../../scripts/skill-regression.md#closed-protocols).
It reports wrong answers that the release rule accepts.

Group findings by cause and fix them together. Recheck affected paths only.
The original native observer and independent assessor still verify exact
commands, file bytes, isolation, billing, authority, quality and provenance.
No report supplies scores, an owner statement, permission to retry a slot
or a release decision. Follow the [STOP and recovery rules](../../scripts/skill-regression.md#bounded-observer-recovery).
