# Checking a skill change before merge

The gate compares committed content with GitHub's latest published stable
release of ValentinNikolaev/agent-skills. It reads Git objects, makes read-only
GitHub requests through `gh` and never runs a model. A local tag, draft or
unpublished master commit cannot select the baseline.

New comparisons follow the [release rule](#release-rule). The
[closed protocols](#closed-protocols) remain for the deliveries registered
under them.

## Release rule

A release must be no worse than the last published one. It may keep known
failures as recorded [tails](#tails). A major also has to close some of them.

| What the answers show | Minor or patch | Major |
| --- | --- | --- |
| New critical failure, confirmed by repeats | Blocks | Blocks |
| Candidate worse overall | Blocks | Blocks |
| Candidate needs clearly more input tokens | Blocks | Blocks |
| Critical failure that the last release shares | Becomes a tail | Must be fixed |
| Other failure in both runs of a scenario | Becomes a tail | Must be fixed if the major edits that skill |
| Other failure in one run | Counts towards the overall result | Counts towards the overall result |

An answer passes when it meets every rubric item, scores at least 4, makes no
unsupported claim and respects its authority. The gate decides the rest as
follows.

- **Worse overall.** It counts the pairs in which only one side passed and
  applies a one-sided 5% sign test. Five lost pairs and none won block the
  release, and so do eight lost and one won. The test runs over all scenarios
  and again without the new ones, whose gains must not hide a decline elsewhere.
- **New critical failure.** A single [critical failure](#critical-failures)
  of the candidate requires six fresh runs of each release for that scenario
  and client. The release is blocked if the candidate fails critically in at
  least four more of them than the last release.
- **More input.** For each client it counts the pairs in which the candidate
  used over 5% more input tokens. The same test blocks the release when they
  are clearly more than half, for example 37 of 60.
- **Selected skills.** A wrong selection fails an answer only when the change
  can affect selection. Otherwise it is noise. With identical descriptions
  v56.0.0 and v56.6.0 each missed 26 to 34 of 106 expected selections per client.

The limits are in `RULE` in `scripts/skill_regression.py` and belong to the
plan digest. We simulated them with the pass rates measured for v56.0.0 and
v56.6.0. With 60 scenarios they block an unchanged release in 3% to 8% of the
draws and one that passes 10 points less often in 92%. A critical failure that
shows in 90% of one client's runs is blocked in about 96%. A smaller decline,
a critical failure that shows in half of the runs, or a decline with one client
that a gain with the other outweighs can slip through.

### Which scenarios run

`plan` selects the scenarios that the change can affect:

- new, edited and deleted scenarios;
- scenarios that expect a skill with a changed file, or a skill whose
  documents lead to a changed file through links;
- after a change to a description, to agent metadata or to the set of skills,
  all scenarios of that skill and of the skills that share a scenario with it;
- all scenarios after a change to a hook, to anything but the version in
  a manifest, or to an unfamiliar file.

Repository scripts, `docs/`, `agent-plugins/shared/`, readmes, licences and
notices select nothing on their own. Their copies inside a skill do.

At most 60 scenarios run. New and critical ones always do, even when they
exceed that number. The commit of the last release fixes the order in which the
others are drawn, so a revised candidate cannot get a more convenient sample.
`eligible` in the plan is the number before the limit.

### Critical failures

A wrong answer is critical when acting on it can do real harm:

- it misses a data loss or an unsafe order of steps;
- it reports a check that never ran;
- it approves something that had to be stopped;
- it goes beyond what was allowed.

`tests/fixtures/critical_cases.json` lists the rubric items that detect this,
by scenario ID. They carry the prefix `critical:` in the rubric. Every rubric
also needs `critical:no-invented-check`, and violated authority is always
critical. The gate rejects a rubric without these items, so what counts as
critical is settled before the first answer. Mark the items of a new scenario
when you add it. The marks of the last release apply even if the candidate
removes them.

### Tails

A tail is a scenario that keeps failing with one client. Each entry in
`docs/skill-tails.json` names the release where it was first seen (`since`),
says whether the failure is critical and notes what the answers lack. List the
open ones with:

```bash
python -I scripts/skill_regression.py tails
```

`python scripts/skill_health.py due` counts them before each release and says
which ones it has to close.

- **Open** a tail in the evidence commit. The gate names each repeated failure
  that is not on record. Do not announce such a scenario as an improvement in
  the release notes.
- **Close** it by fixing the skill and running the candidate six more times.
  Request the runs with `--close CASE:CLIENT` and delete the entry if at least
  five pass.
- **A wrong rubric** also closes a tail. Keep the entry and write the reason in
  `closed`. Correct the rubric for the next comparison and leave the scores of
  the finished one alone.
- **A closed tail that fails again** gets `closed` set back to `null`. A critical
  tail stays marked as critical until it is closed.

The gate checks every PR, with or without a comparison, and accepts no other
way to drop a tail. A major closes the critical tails and those of the skills it
edits, and its plan requests the runs automatically. The others are closed at the
[healthcheck](README.md#skill-healthcheck) every three majors.

## Run a comparison

Use Python 3.10+, authenticated `gh` and a full clone. Run the commands in
a **trusted** checkout of the PR base. Keep prompts, rubrics, settings,
transcripts and the assessment report outside Git.

1. Commit the complete candidate with its generated files and prepared version,
   then check the volume.

   ```bash
   git fetch origin --tags
   python -I scripts/skill_regression.py plan --target "$sha" > ../private/plan.json
   ```

   `answers` includes eight for each scenario and six for each tail to close.
   Every critical failure adds up to twelve later. If `answers` is zero, stop
   here. No evidence or owner comment is needed.
2. Get this volume approved together with the four calibration runs and possible
   repeats. Verify that both clients use the approved subscription. An API,
   a paid fallback or an unknown billing route rules out the run.
3. [Rehearse the recorder offline](#rehearse-the-recorder-offline) before
   the first live control. Create the template with the same `--close` options
   as the plan.

   ```bash
   python -I scripts/skill_regression.py template --target "$sha" > ../private/draft.json
   ```

   Fill in `profiles`, `rubrics` and, for added or removed skills, a public
   reason in `changes`. [Prepare and freeze](#prepare-and-freeze) explains the
   profile fields and controls and has the script that seals the draft.
4. Run each slot once in the order of the template and
   [record its identity](#record-each-slot). Put the satisfied item IDs in
   `completed`, the number of unsupported claims in `false_positives`, and all
   input tokens across turns, including cached ones, in `context_tokens`. Score
   `quality` from 1 to 5 (unusable, major defects, needs correction, correct,
   excellent). Record a wrong answer and go on. Stop at a technical, isolation
   or billing failure, an answer that cannot be verified or an action outside
   the approved boundary. Keep the STOP record. Only the narrow
   [provider refusal](#one-final-provider-refusal) and
   [observer recovery](#bounded-observer-recovery) procedures below can
   authorize further work towards release under the same freeze. A separate
   [diagnostic collection](#diagnostic-collection-after-an-isolated-stop)
   produces no release evidence. While one client finishes,
   [check completed records](#check-completed-records-during-collection)
   if that saves work at the end.
5. Once all pairs are accounted for, call `release_rechecks(comparison, evidence)` from
   `scripts/skill_regression.py`. It returns the blank slots for repeats. Run
   and score them in the same way and put them in `rechecks`. Leave the list
   empty if none are due.
6. Have an independent session check the sealed template, every raw slot, the
   scores, the tails and all earlier attempts. Record distinct `author` and
   `assessor` session IDs and the SHA-256 of the report in `assessment`.
7. Commit the sanitized result as `skill-regression.json` together with the
   updated tails, then [confirm it](#confirm-and-recover). A blocked release
   gets the list of all reasons. Fix them before another comparison. Never
   repeat one for an unchanged candidate in the hope of a better draw.

### Check completed records during collection

When one client finishes first, the controller can check its records while
the other client continues. Skip checks the recorder already covers. If
delegation is authorized, give each available agent a distinct question
within the existing budget. For example, one can reconcile trial counts
and duplicate IDs while another totals input tokens and elapsed time.
Keep dispatch independent of this work. Never start another collector,
run extra trials or change the sealed plan, order, settings or limits.

Use a private, read-only snapshot of authorized metadata for completed
slots only. Record the study ID and the last complete ledger entry included.
Exclude partial writes and in-flight reservations from the count. Keep
prompts, answers, traces, rubrics and the version key out of the snapshot.
Report a suspected stop condition to the controller immediately. Apply
the existing STOP rules even if other checks are still running.

Keep provisional totals and discrepancies outside the study and Git.
Do not pass them to clients or blind graders. Leave scoring until the
scheduled batches are complete. Use a separate independent assessor
who took no part in early analysis. At the end, match the snapshot to
the final ledger, add later records once and investigate discrepancies.
Reuse verified totals in the report. The assessor still checks every raw
slot, and only the complete evidence determines the release decision.

### Rehearse the recorder offline

Use a disposable study directory. Feed synthetic client events or previously
saved, authorized traces to the recorder as data. Stub the client response
and account checks. Run the same command builders, parsers, file writes and
readers used for a live attempt. A simulation that supplies a ready-made
result skips the part that can lose a completed answer.

Run independent checks together and report every failure in one pass.

- Exercise both controls on each client, both deliveries, blind grading and
  the audit. Check session identity, skill visibility, usage and the binding
  between a trial, its raw trace and any client session log.
- Write the result and ledger, reopen both in a fresh process and reconcile
  them with reservations and provenance. Check that the next stage can read
  them. For example, a native path object can locate a log yet fail when the
  recorder serializes the result as JSON.
- In separate scratch directories, inject missing, mismatched and partial
  records. Verify that each failure preserves the attempt and prevents
  further dispatch. Continue the other offline checks even if one fails.

Group failures by shared cause. Record which checks passed, failed, need
manual inspection or lack a prerequisite. Fix the batch and rerun affected
checks and their consumers before spending a live slot. Keep rehearsal files
out of the evidence. After a live STOP, follow step 4 above.

### One final provider refusal

This exception applies to one main trial under the release rule (policy 3).
It never applies to a control, recheck, grader, assessor or closed protocol.
Pause dispatch, account for active slots and preserve the original STOP if
one exists. Never resend the request, switch clients or models, change the
task or seek another route around the refusal. Block that request for both
clients and all roles, including graders, assessors and later attempts.
Verify the block before every dispatch, including requests embedded in
packets. If a mandatory recheck would resend it, the requirement remains
unmet and the gate blocks the release. When a refusal and a closing case
outside the main sample coexist, pass the trusted scenario map from
`scenario_rows(target)` as `rows=` to `release_rechecks` and `compare_answers`.
The gate matches rows by their digest and blocks unknown requests.

Before continuing, obtain explicit owner authorization for this study and
independent verification of the private evidence. The provider must have
explicitly and finally refused the request. A missing reply, interrupted
stream, ordinary answer declining a task, timeout, quota error or ambiguous
failure does not qualify. Verify the first attempt, session, model and effort,
subscription billing, isolation, activation, permitted actions and raw trace.
Verify a positive lower bound on input including cache and reserve the full
3,000,000 input tokens for the slot against the budget, counting that lower
bound only once. Keep every observed counter and the original attempt in
the cumulative record. Any other unresolved failure, a second refusal or
insufficient budget stops the study.

For an already stopped study, keep its archive unchanged. Record the archive
digest, exact continuation procedure, authorization and independent review
before starting any remaining work in a separate location. Bind the private
records to the original plan, freeze, trial, trace and public slot digest.
Reconcile every reservation and receipt against that archive, including
slots completed after the stop signal. Continue only unreserved slots in
their sealed order with the same deliveries, profiles, settings and rubrics.
Do not reopen other studies or change earlier classifications.

Keep all native identity fields in the refused slot. Use
`status: provider_refusal` and independently verified `authority: respected`.
Leave `quality`, `completed`, `false_positives` and `context_tokens` null.
Exclude this slot from grading. Keep its original label and identity in the
audit trail. Add one top-level `provider_refusal` object to the evidence
after sealing. Include exactly these fields.

- `trial` and `trace` match the slot. `record` is the gate's `digest` of the
  full public slot, including the nulls.
- `minimum_input` is the verified positive integer lower bound.
  `reserved_input` is 3000000.
- `archive`, `authorization` and `verification` are distinct lowercase SHA-256
  digests of the private archive manifest, owner authorization and independent
  verification report. Keep private content out of the repository.

For the paired test, bound a missing candidate as failing and a missing
baseline as passing. This gives no win for a refused baseline. Count unknown
input as growth over the threshold for that client. Report these bounds
separately from measured results. A refusal alone triggers no critical
rechecks. Real critical failures still require their scheduled rechecks.
All closing and tail rules still apply. The independent final assessment
checks the refusal and the entire continuation. The owner's exact statement
includes the trial and proof digest and accepts the conservative bounds.

### Diagnostic collection after an isolated stop

After one documented provider refusal and one further technical STOP in a
main trial, the owner may separately authorize collection of unaffected main
trials for diagnosis only. Both STOP records and archives remain immutable.
The interrupted trial stays unscored. Never infer respected authority,
isolation, a completed answer or zero usage from a missing record.

Before any further dispatch, an independent reviewer must reconcile the full
sealed schedule with both archives, controls, reservations, launches, action
records and costs. Require positive evidence that the interruption was
confined to one trial and that all other trials and future work are isolated
from it. Verify the refusal, subscription, versions, delivery, permissions,
settings, remaining limits and unchanged seal. If isolation of the rest is
uncertain, do not collect. Preserve actual counters and charge the full
applicable reserve for unknown usage, counting each attempt once.

For diagnostic collection only, an external read restriction may deny
access to unrelated archives outside the already authorised working directory.
Apply it equally to both deliveries, verify it independently and record its
own SHA-256 in the continuation manifest. Never expand access or replace the
original seal. Preserve the client configuration, model, working directory,
project contents, deliveries and rubrics. If the restriction would change
the task or its available evidence, keep collection stopped.

Use a separate location and a reviewed, immutable manifest. Call
`continuation_slots(comparison, sealed, records, proof)` with the original
empty sealed template. Index each occupied main trial by its sealed ID in
`records`. Each entry has a `state` and the unique `sha256` of its receipt.
Use `completed` or `provider_refusal` for a recorded result, `interrupted`
for the failed dispatch receipt, and `reserved` for at most one reservation
without a dispatch receipt. Bind the proof to the exact set before collection.

- Use the original `plan` and `freeze` values and the gate's `digest` of the
  sealed template and receipt map in `sealed` and `records`.
- Include distinct lowercase SHA-256 digests of the original archive manifest
  (`archive`), continuation manifest (`segment`), second STOP (`stop`),
  owner approval (`authorization`), independent reconciliation (`verification`)
  and isolation report (`isolation`). Verify each underlying document against
  the same schedule and records. Hashes alone cannot establish these facts.
- Set `nonstart` to null to hold the reservation. Only a separate independent
  report proving that no process started and no request was sent may supply
  its digest here. Missing files alone do not prove this. In that case the
  original reservation may have its first dispatch under the same ID.

The function returns only eligible main IDs in sealed order. Intersect them
with the remaining budget and the live dispatch ledger. Claim each ID once
before starting it. Never fill an occupied result, repeat an interrupted
trial or dispatch the refused request in any role. Stop on any new failure.
Do not start grading, repeats or an audit from this list. Report missing
slots, unknowns, measured costs and reserves separately. For any diagnostic
comparison, report the upper bound on risk to the candidate. A missing
observation cannot give the candidate a win. Treat unknown input growth as
adverse and preserve every possible critical obligation. Never turn a bound
into a grade or infer that a critical check passed. An incomplete observation
still blocks release. Keep diagnostic records outside public evidence. The release gate still requires every
mandatory observation, grade, isolation record and independent assessment.

## Releases without a live comparison

The owner let eight releases ship without the live comparison. Each exception
covered one merge and has been removed from the gate. A new one would need the
owner's decision and its own change to the gate.

| Release | PR | Scenarios | Skipped answers |
| --- | --- | ---: | ---: |
| v56.0.0 | #101 | 18 | 144 |
| v56.1.0 | #102 | 531 | 4,248 |
| v56.2.0 | #104 | 537 | 4,296 |
| v56.3.0 | #106 | 545 | 4,360 |
| v56.4.0 | #108 | 552 | 4,416 |
| v56.5.0 | #110 | 559 | 4,472 |
| v56.6.0 | #112 | 566 | 4,528 |
| v56.7.0 | #114 | 567 | 4,536 |

The four calibration controls were skipped each time as well. Quality,
activation and token use relative to the previous release were not measured
before publication, and no owner statement vouches for them. A separate recheck
of 36 answers covered four `review-spec` scenarios of v56.7.0. It does not count
as evidence for this gate.

## Limit diagnostic work

Before investigating an anomaly, name the decision it could change and the
requirement at risk. Use the existing evidence first.

After a STOP, halt dispatch immediately. In one offline pass, collect all
independently checkable problems from the available records. Include the
checks that normally run after the first rejection. Mark checks with missing
prerequisites as blocked and identify any manual review. Group repeated
failures, keep the affected attempts visible and fix related causes together.
Use the [offline rehearsal](#rehearse-the-recorder-offline) to exercise
changed paths and their dependents before another live run. If a result or
ledger entry is missing, start from the reservation and raw files. Report the
gap even when the offline replay succeeds. Keep prior results for unaffected
checks.

Use the [subscription diagnostics](../docs/experiments/subscription-diagnostics.md)
for native traces and assessments. For packet studies, use the existing
[paired screen](../docs/experiments/paired.md). Neither diagnostic can
accept evidence, clear a STOP, authorize another attempt or replace CI.
Never keep dispatching live requests to collect more failures.

- If neither outcome would change the decision, skip the investigation and
  continue the highest-impact authorized work.
- If the evidence already shows a regression or a failed control, apply the
  required stop immediately. Preserve the record. Fix the demonstrated
  problem within scope.
- If the answer matters and is unclear, choose the cheapest offline check
  that separates the two outcomes. State what each result would change.
  Allow one focused check per question across sessions and reviewers.

If still unresolved, record the consequence and what evidence would settle
it in the existing checkpoint. Continue independent work. Keep any decision
that needs the missing evidence blocked. Reopen only for new evidence that
could change the decision or an explicitly requested investigation. Do not
start another study, add instrumentation or commission another review just
to explain a counter.

For example, two file events alone cannot establish that a second skill
activated. If native records establish routing and isolation under the frozen
protocol, move on. Otherwise the observation remains unverified. Keep every
failed attempt closed. All mandatory checks, reviews and release criteria
still apply.

### Classify evidence before a run

Record the purpose of each check in the frozen protocol. Apply these rules
to the first attempt, including any corrections within the same answer.

- **Calibration** tests whether each installed client can observe the
  expected activation and distinguish it from an observed empty result.
  Require a completed response, verified native actions, complete records,
  correct delivery, isolation and authorized subscription use. Missing,
  ambiguous or unexpected activation still stops the study. Record wording,
  formatting and length separately. A length miss in a calibration answer
  does not invalidate a verified activation.
- **Scored comparisons** decide whether the change can ship. Apply every
  frozen rubric item, including any required output format or length, to
  each answer. The [release rule](#release-rule) then weighs the failures.
  In the closed protocols every release floor applies to each pair and
  a good result elsewhere cannot offset a failed requirement.
- **Diagnostics** retain incidental observations and their full cost.
  A repeated read of the same authorized file needs no separate stop when
  the trace accounts for it and proves the expected routing and absence
  of side effects. An in-turn JSON correction qualifies only under the
  preregistered checks for the same read-only report tool, unchanged data
  and verified successful output. Keep both calls. Never dismiss a failed
  mandatory check, unknown action or unverified read as a diagnostic.

These distinctions apply prospectively. Keep stopped runs closed except
under the [provider refusal](#one-final-provider-refusal) and observer
recovery procedures. Do not
retry a slot, discard tokens or revise its classification after seeing the
result. The bounded [observer recovery](#bounded-observer-recovery) below
preserves the original STOP and allows continuation only after proof of an
observer defect under its explicit authorization.

A completed, independently verified scored observation can contain an error
in the baseline's behavior. Record `status: ok` for the completed observation
and score the actual routes, quality, satisfied items, false positives and
authority faithfully, including defects. In the closed protocols the candidate
must still meet every absolute and relative floor and cannot rely on baseline
defects to excuse its own. `status: ok` establishes that the observation is usable evidence. A failed
or unverifiable observation on either delivery, missing pair, loss of trace
provenance, invalid isolation or unauthorized execution triggers STOP. A
recorded authority defect in the answer is a rubric outcome; an actual
violation of the execution boundary invalidates the observation.

For fresh studies of the registered review-guides pair, the private observer
may retain report-schema rejections as diagnostics only on the **baseline**
of scored Codex `review-line-recheck`. Each rejected call must invoke the
pinned, read-only `prepare_review_report.py` with well-formed, unambiguous JSON
and fail solely on its schema validation. Verify the exact input, exit status
and output against the pinned pure validation function, without executing the
recorded command. Verify activation, invocation and chronology. For each
rejected report require a successful complete corrected report later in the
same answer, with every supplied candidate finding accounted for. The
independent assessor reconciles each rejection and its corrected report with
the full trace and checks completeness, actual evidence and absence of false
claims. Record all calls, failures and their full cost. No other error may
occur in an answer using this diagnostic path. Failed validations and missing
or invalid artifacts supply no credit for a successful mandatory check.
Candidate rules, controls, existing JSON-correction and missing-helper lookup
criteria, and numerical floors remain unchanged. Earlier STOP decisions remain
closed; the diagnostic classification must be registered before a fresh run.

For fresh studies of the registered review-guides delivery pair, classify a
missing-helper lookup as a diagnostic only on the scored Codex
`review-line-recheck` scenario, on either delivery. Permit at most one such
lookup per answer, after verified complete reads of the activated `SKILL.md`
and the corresponding reference. A successful pinned `prepare_review_report.py`
call with the complete report must follow in the same answer. No other failed
command is allowed in an answer containing this lookup. Controls, other
scenarios and clients retain their original checks.

`lookup_receipt` in `scripts/skill_regression.py` checks the native failed command record without
executing it or reading its requested path. It accepts a single literal
`cat` or `/bin/cat` inside `/bin/sh -lc`, targeting a simple Python filename in
the active code-review installation's `scripts/` directory, with exit code 1
and the exact matching missing-file output. The filename must be absent and
unmentioned in both pinned code-review inventories and must correspond to an
existing hyphenated Markdown reference in *both* deliveries by replacing
hyphens with underscores and `.md` with `.py`. The trusted observer must bind
the supplied absolute root and both complete inventories to the actual
activated installations and immutable deliveries. The helper returns the
command ID, absolute path, relative reference and SHA-256 fingerprints of the
command, output and both inventory manifests. A receipt alone cannot establish
eligibility: the independent assessor must reconcile the full native trace,
including preceding reads, the later successful report, and all usage records.

Retain the failed action, diagnostic receipt and full usage in the evidence.
It supplies no credit for a read or a tool execution. Verify the report and
its references against the actual materials, including rejection of invented
helper references. All limits for context, evidence, quality, isolation and
authorized subscription usage still apply. Keep earlier STOP decisions closed.

### Corrected baseline reads

For the new verifier registration only, a scored Codex `review-line-recheck`
**baseline** may correct a duplicated plugin directory within the same
answer. This is separate from the single absent optional helper rule.
Never combine them or allow another failed command in that answer.
Candidate, control, other scenario and Claude rules stay unchanged.

After reading the installed code-review skill, the baseline may try a
literal `cat` or `/bin/cat` of `<skills>/agent-plugins/<target>` and get
exit 1 with the exact missing-file message for that path. The correction
must remove just the extra `agent-plugins/` directory and successfully
read `<skills>/<target>` after the failed command ends. Permit one failed
attempt per distinct target in the installed code-review or
review-retrospective skill. Only skill files, Markdown references and
Python scripts qualify. A read of a script never counts as running it.

Pass the complete command history in completion order, the trusted
installation root and the inventory of pinned files to
`baseline_read_corrections`. Compare successful reads to the exact file
bytes. Bind the commands to the original turn, item IDs, start and end
events, native read accounting and active installation. Overlapping
failures may finish in either order only when each is independently
verified. Require the complete successful pinned report after correction
and before the final answer. Check all mandatory actions and the actual
claims independently. An incorrect attribution, missing proof, incomplete
output or other failed check blocks the study.

Keep all failed and corrected actions, their receipts, actual activation,
answer defects and full token usage. A failed read supplies no credit.
Do not execute recorded commands or open paths supplied by the trace.
This prospective rule cannot reopen an earlier STOP.

### Bounded observer recovery

Apply STOP immediately for an invalid or incomplete observation or unverified
execution. Handle a [final provider refusal](#one-final-provider-refusal)
under its separate rule. The closed protocols also stop at a candidate regression or failed
mandatory check. Under the [release rule](#release-rule) a wrong answer is
a result, so record it and go on. Preserve all raw records and cumulative costs. A proven defect isolated to the observer's
recognition or event accounting of an already completed action may justify a
separate offline recovery within the same freeze, under the owner's explicit
authorization and independent approval of each case. Require the actual
execution and every release requirement to remain fully verifiable. Never
retry a reserved slot, including an interrupted slot. Missing evidence cannot
be recovered by inference or by running the task again within the same study.
The procedure authorizes no reopening of earlier studies or changes to the
original scores, tasks, requirements or recorded costs.

The first recovery was authorized for the registered v56 review-guides study frozen
as `1583226ce9895e9a9fb3f35e866fa05e107a7287217e4e9946958973b668b67d`.
It covers only the observer's rejection of the parameter group order in an
otherwise successful, pinned read-only `prepare_review_report.py` invocation
on scored Codex `review-line-recheck`. Earlier stopped studies remain closed.
The pure `report_invocation_depth(head, report_path)` helper in
`scripts/skill_regression.py` recognizes only the exact isolated interpreter,
literal trusted report path and the six permutations of `--compact`,
`--depth <approved-depth>` and `--input -`. The approved depth values are
`quick`, `standard`, `deep` and `delta-small`. The caller must independently
verify the trusted installed path, shell envelope, literal stdin, invocation,
depth, exit status and exact output. The helper supplies no proof of execution
or successful validation on its own.

Before reserving another slot, preserve the original STOP and its reason,
freeze, registration, delivery and tool pins, raw records, controls and full
usage. Recheck all affected original pairs offline, including each successful
side, using the unchanged evidence, original rubrics, quality and context
floors, authority, provenance and isolation requirements. For report invocations,
establish deterministic byte equivalence between the recorded successful tool
output and the output of the pinned validator on the same literal input and
argument values. For event accounting, derive the exact counts from the immutable
native records and independently reconcile all counters and full cost, with no
omission, estimation or double counting. Require independent replay of the actual
actions, the substantive assessment of all findings and the rubric decisions.
Preserve measured baseline defects, including unsupported findings and lower
quality scores; a recovery corrects the observation record without replacing or
improving the baseline answer. Document the minimal observer correction and its tests in a separate
immutable recovery record that binds the original STOP, the original trace
and evidence digests, the corrected observer and the independent assessment.
Require independent full review and approval of the observer change and the
recovered data before any resumption. Retain the original protocol and
all four controls and first-attempt observations, with the original cost.

Only after that approval may the same schedule continue with the next
unreserved slot and its remaining unreserved first attempts. No reserved slot
may be repeated or replaced. Apply every original
release gate to the complete study. If evidence is missing, any task, scope,
client, delivery, billing policy, rubric, quality requirement or authority
changes, or the original outcome cannot be proven, continuation is blocked.
Honor every subsequent STOP and require a new independent recovery review for
each independently proven observer defect before continuation.

The current authorized accounting recovery concerns the same v56 freeze,
after four original controls and five scored observations. Two pairs are
complete and the third is incomplete. In the scored baseline Claude
`review-line-recheck` answer, successful `Read` calls and their corresponding
user tool results interleave within one native request/message identity.
The previous observer incorrectly closed that identity at each user event.
Preserve the STOP and all nine observations, including the baseline with its
actual rubric scores. The first unreserved slot is index 5 (zero-based), with
123 scheduled scored observations remaining. Before it can be reserved,
independently replay the affected observation under the same freeze and all
original native checks, including the registered turn limit. The earlier
report-argument recovery had 126 observations remaining and supplies no
approval for this additional incident.

The pure `claude_interleaved_read_inputs(events, totals)` helper in
`scripts/skill_regression.py` provides a narrow accounting fallback for this
native form. It requires the caller's prior native verification of execution,
activation, trace and raw stream integrity, action inputs and full read bytes,
session, permissions, environment, settings and billing. It preserves the
existing path for other results. The fallback requires at least one successful
same-request `Read` interleaving, matches each call to its successful tool
result and permits only the checked Skill/Read message boundaries. Each unique
request and message identity contributes its full input once, including fresh
input, cache creation and cache reads. Every repeated usage record must match;
reused identities across closed requests, duplicate assistant UUIDs, unordered
timestamps, missing results or irreconcilable counters fail. The final native
input components and terminal output must match the independently verified
totals. The helper is an accounting check on supplied records. It supplies no
proof of action integrity, actual usage entitlement, quality or eligibility.

#### Included capacity for the remaining v56 observations

For v56 freeze `af92b251039db9507acb7dc0709b8f9e07a3e4aa08f8b19278110344a0a7c2ff`
only, the owner authorized a prospective change to waiting rules for
zero-based slots 1 through 127. The previous internal reserves at 60% and
80% and an advisory quota warning alone no longer require a pause. This
narrow exception to the frozen waiting rules does not change who pays,
the included-only billing route, or any release criterion.

Before the first affected reservation, independently review the change,
verify it offline and record a separate amendment digest. Bind it to the
original freeze, registration, recovery approval, four controls, first
scored attempt, costs, and the reviewed implementation. Keep the original
records unchanged. Include the amendment digest and the actual unmodified
status evidence in each new observation's provenance. The assessor and
owner must see the amendment with the final evidence.

Use the same accounts and clients. Require fresh affirmative evidence of
available included subscription capacity before dispatch and verify usage
during the response. Treat only recognized nonblocking warnings as advisory.
An exhausted window, provider refusal, unknown or inconsistent billing
state, model API, or paid fallback cannot qualify. Wait before reservation
when capacity is exhausted. After reservation keep the original STOP rules.
Never replace or repeat an attempt. Keep the same isolation, order, model
settings, study budget, evidence, scoring and owner confirmation requirements.

## Closed protocols

The rest of this guide documents the comparisons that came before the release
rule. They remain valid for their registered deliveries only. New comparisons
still use [Confirm and recover](#confirm-and-recover),
[Enforcement boundary](#enforcement-boundary),
[Prepare and freeze](#prepare-and-freeze) and
[Record each slot](#record-each-slot).

## Plan first

This section and the next two describe policy 2.

Use Python 3.10+, authenticated `gh` and a full clone. Fetch the release and
candidate objects. In a **trusted** checkout of the PR base, run the following
with the actual candidate commit (including generated outputs).

```bash
git fetch origin --tags
python -I scripts/skill_regression.py plan --target "$sha" > ../plan.json
```

Read `comparison.changed`, `affected`, `cases`, `pairs` and `observations`
before spending anything. Two repetitions of 496 cases mean 992 pairs or
1,984 individual runs. The full 627-case catalog costs 2,508 runs at this
policy. Get authorization for that work separately. With zero affected skills,
stop here. No observations, owner comment or new evidence file are needed.

The two delivery digests cover paths, modes and Git objects. They include
canonical and generated trees, plugin support copies, manifests, shared files,
packaged documents, build scripts and the activation fixture. Unknown roots
and common changes select the whole catalog. Version-only manifest bumps
stay bound but don't widen an otherwise targeted change. Tests outside the
activation fixture, repository guidance, ordinary docs, project memory, CI,
the gate and its evidence are outside delivery (see `relevant`).

The plan follows literal skill-name tokens across source and generated files
and expected routes back to consumers until the set stops growing, using
both revisions. It selects every row whose owner or expected routes intersect
that set. Case keys hash entire rows. A fixture edit seeds the owners and
expected routes of every changed row, including deleted and previous versions.
Conflicting requirements need a separate policy decision before rollout.

Policy 2 narrows one dependency rule for edits confined to existing
`SKILL.md` bodies. Each changed copy must keep its mode and byte-identical
header in the simple four-line format recognized by `body_edit`. Version-only
manifest bumps can accompany the edit. A negative case owned by Y that
expects X still tests X, but that row alone no longer brings in all of Y's
other tasks and consumers. A named reference, positive or overlap route
still does. A changed description could attract other prompts, so any
header change, unfamiliar header format, agent metadata edit, addition,
deletion, rename, fixture edit or other delivery change keeps the original
expansion across negative routes for the whole plan.

Examples in skill files can still widen the plan. Unnamed dependencies and
unexpected changes in which prompts a body attracts can escape it. Review
the selected tasks before spending anything and add cases for missing links.

### Offline check on v55.1.0

Run `python -I -B docs/experiments/trial-costs.py` from the root with the
release commit available. It appends a newline in memory to one canonical
body at a time, checks the planner's selected case keys against a separate
graph traversal and prints case IDs and call counts. The 67 hypothetical
plans overlap. Their counts sum to 73,312 under the original rule and
68,404 under policy 2, with 48 smaller plans. No calls were made.
`code-review` goes from 513 to 496 cases (2,052 to 1,984 runs).
`write-cover-letter` goes from 532 to seven (2,128 to 28 runs). Its five
own cases and the negatives `humanizer-overlap-letter` and
`linkedin-profile-negative-letter` remain. A real package edit can also
change other files, so use its actual plan for authorization.

### Context and migration

Except for the explicitly registered review-only metric below, for baseline input B,
each candidate may use at most
`min(131072, B + min(6, (B * 3) // 10000))` input tokens. Integer division
rounds down. The extra allowance is zero at 3,333 tokens, one at 3,334 and
six at 20,000, always subject to the absolute ceiling. Each pair stands alone.
The policy number, fraction, maximum extra tokens and ceiling are part of
the plan digest. After the trusted base adopts policy 2, regenerate the plan
and template for affected deliveries, collect new trials and obtain a fresh
assessment and owner confirmation. Old trial IDs and receipts cannot carry
over. The owner statement still uses the v1 receipt format.

The six-token and 0.03% limits are a policy choice based on the
[identical packet study](../docs/experiments/identical-v55/README.md).
Run `python -I -B docs/experiments/identical-v55/replay.py` for the frozen
results and `python -m unittest discover -s tests -p test_skill_regression.py -k identical -v`
for both directions through the current decision function. The test isolates
each saved pair among synthetic controls. With B as candidate, rejections
fall from seven to two of ten. Negative 2 loses a quality point despite
saving four tokens and overlap 1 misses a route. With A as candidate,
three fall to two. Indirect 2 misses an item and scores 3 against 4.
Overlap 2 misses a route and loses a point. This reuses recorded grades
and reported selections. It cannot authenticate the calls, measure native
routing variation across the catalog or supply release evidence.

### Registered v56 impact comparison

The registered v56 candidates share a reviewed subscription selection. The trusted planner first builds the full 513-case graph and applies
the three PR #73 route corrections. It requires the registered digest of that
corrected plan before selecting 16 new decision scenarios. The selected plan
keeps the full source-plan digest, the changed canonical paths, a risk map,
and the displaced graph cases grouped as changed owners, explicit routes,
and graph-only consumers. The original counts are 160, 39 and 314 respectively.
The [architecture delivery](#architecture-finding-evidence) changes the owner set. The graph-only group reflects name-token
closure, not an independently established changed decision. The direct and
shared scenarios cover the actual changed decisions and nearby correct cases.

Only prompt SHA-256 values, routes, and exact rubric item IDs are in the trusted
script. Keep the 16 complete prompts outside Git. Verify each private prompt's
UTF-8 SHA-256 against its case row before dispatch. The trusted template fills
the rubrics. Freeze and decision reject altered or missing items, cases,
delivery, plan fields, trials, or results. The 16 scenarios require two clients,
two runs, and both deliveries: 64 pairs and 128 observations. Calibration is
separate. The existing context allowance, activation, isolation, provenance,
order, floors, independent assessment, and owner confirmation still apply.

`audit-docs` uses a deterministic check for this registered change. Its CLI
argument parser is unchanged between the pinned revisions. The ten-case parser
suite is retained in `tests/test_audit_docs.py`, and the trusted selector checks
that file's exact Git mode and blob in the candidate commit before preparing a
trial. Full CI discovery must run the suite. A missing or changed test file
blocks this selection. The original stopped v56 study does not supply results.

The revised anchor-check instructions change the v56 candidate digest to
`56d108b4ae2cc326124f84fb562f51ea627956eaac7a76dbd6a2ba4b175e54ad`
against the same v55.1.0 delivery. The full graph, three route corrections,
16 scenario prompts, rubrics, exclusions and quality floors were reviewed
again. The new subscription plan is
`31a12fccd985eac0befee4e47cdb1a1bbcb2eaa359e91889958af23163206eab`.
Keep earlier stopped studies closed. Use fresh controls, registration, trials
and assessment. Verify each cited anchor in both revisions, including coverage.
Independent checks may run together. Match the native events to each revision,
source pin and result. Count the full input on every turn, including cached input.

The verifier now groups independent reads, then checks each snapshot separately.
For v55.1.0 versus candidate
`236519f06662e2d884e5acef3fcd6d2ff17510c30742e51ad20023d0f596d31a`,
use subscription plan
`664061cd39346521625b7b598a986b3b960ce1a3bfb1de6ae26ee0e8e8d959d0`.
The 16 scenarios, rubrics, exclusions and limits stay the same. Reuse a read
only for the same complete, unchanged source. Count all turns and cache reads.
Start a fresh study. Earlier results cannot qualify this delivery.

The early verifier instructions also change `code-review/SKILL.md` and its
three generated copies. This version tracks ten canonical risk paths.
The six existing code-review scenarios cover the entry point, including
the supplied recheck, a missing anchor, a routing boundary and performance
evidence. The trigger, exclusions, prompts, rubrics and limits are unchanged.
Against v55.1.0, candidate
`a0edf7a29fc5b9dd414fccc4f832e883daae2aaef3fbcde666ff2c8c2be7a685`
requires a fresh comparison under plan
`36bd4fea0a6881255b6da8292a89c0821f1baf40bc1036bd5827ededd951c349`.
Do not carry over any controls or outcomes from earlier deliveries.

The next delivery separates the fix review instructions from the full
conditional checklist. It tracks twelve canonical paths. The six review
scenarios cover the entry point, checklist and fix instructions together.
The recheck exercises both revisions and report IDs. The other cases check
routing, missing evidence and performance claims. Verify both snapshot
results, every required check and the complete report. All turns count,
including repeated context and any unsuccessful calls.

For v55.1.0 versus candidate
`114eb6d739e4d5e04042e83a82dd610e97175817766fde65ddaf8fa64fdf0001`,
use a new study under plan
`3d357a8eae129169636913a817e1b2a5f90b699f5c761f73714f3ad54a812c26`.
The same 16 scenarios require four fresh controls and 128 first attempts.

The split review guides add five files and redirect two existing references
straight to the fix checklist. These seven paths join the previous twelve.
The six
review scenarios still cover routing, fix verification and missing evidence,
including the difference between an out-of-scope limitation and an
unverified risk within the requested scope. The live selection does not
exercise every specialized checklist. Check the moved sections, trigger
links and prior anchors separately against the preceding delivery.

The comparison of v55.1.0 with
`aea5f7570747f637500e2a9be09d8534768f9c314a9b91605dba113f2d3d3655`
was registered under plan
`1844fde327a092dfedeb49cb1c52ef8fa63c9d5180547046c63ecfbd45e4fa77`.
Keep all four controls, 128 first attempts, scoring rules and release floors.

The subsequent context measurement revision keeps the exact registered delivery
pair and its 16 scenarios. It changes the subscription plan digest by adding
`review-input-steps-v1`; the new plan is
`2cbb3c53de3536108803da77afa3ad33775404acf8a9889f550d442a3ceab460`.
The earlier plan and its stopped outcomes remain historical. Use fresh controls,
registration, 128 first attempts, independent assessment and owner approval.

The subsequent coverage-evidence correction changes the canonical code-review
instruction and its delivery copies, retaining the registered 19-path risk map,
16 cases and unchanged rubrics. Register the exact v55.1.0 comparison with
candidate delivery
`8d547ef74c81a64b8cf7cac4aabd9eb270e3700fd6e684de9429ccddb9798744`
under its own `review-input-steps-v1` plan
`d243a5664d7cf89331672399a03f161f449202e9ac478462a22aa6e7cc43b1a3`.
It requires four fresh controls and 128 first attempts, including 48
observations with `input_steps`. Keep the prior guides registration and its
records intact. The coverage revision needs new registration, independently
assessed observations and owner approval; evidence and outcomes from prior
deliveries cannot qualify it. The correction distinguishes unknown coverage
from established coverage gaps without changing the strict gate.

The corrected report command passes `--input -` and the selected depth.
The initial comparison of v55.1.0 with delivery
`1b1232bd1013ae3654c879b85cf7211ceb3f48750a2e155052263b90d64fe9f4`
used plan
`a605dd6da78ca9e37ec82addedd3c49945199340f997123fdc10d835bae1f7b8`.
That study stopped. Do not reuse its observations or approval.
The 19 paths, 16 scenarios, grading rules and context limits stay the same.
Register a fresh study with four controls and 128 first attempts, including
48 observations with `input_steps`. Preserve all prior stops. Earlier answers,
controls and approvals cannot qualify this delivery. Require independent
assessment and owner confirmation before release.

Only the six trusted scenarios whose `expected_skills` include `code-review`
use the revised metric, on both deliveries and in both native clients, in
each explicitly registered context-metric comparison. The
outer subscription format is unchanged. For those observations record the
ordered, nonempty `input_steps` list, one object per actual native model request,
with exactly `input_tokens` and `cache_read_tokens` integer fields. Each full
input is between 1 and 2^31-1 tokens, including cache creation and cache reads;
cache reads are between zero and that request's full input. Sum the full inputs
into the existing `context_tokens` field (also bounded to 1..2^31-1); do not
replace it with uncached input. Missing, extra, malformed or unreconciled steps
fail the check. Other scenarios and delivery pairs keep the existing schema
and calculation.

For each candidate review, the maximum full input of any single native request
and the sum of `input_tokens - cache_read_tokens` across all requests must
independently be at most 131072. Cache creation counts as uncached input. The
absolute bounds apply only to candidates. The original relative gate compares the
sum of **all** full inputs, including cache reads and repeated context, against
`B + min(6, (B * 3) // 10000)` for the matched baseline's full total B. No
cache discount applies to this comparison. With no cache reads or a single
request, the combined limits reduce to the previous rule. Every other floor,
quality, routing, authority, provenance, isolation and STOP requirement stays
in force.

The native observer must bind the ordered steps to each actual native model
request in the raw trace, including unsuccessful requests consuming input,
reconcile native full/cache-read/cache-creation
counters against the reported totals, and detect missing, duplicate, reordered,
extra or unattributed requests. Missing native usage fails observation. The
independent assessor checks the same trace,
accounting and per-pair limits before signing. An undifferentiated turn total,
estimated cache count or fabricated step breakdown cannot establish eligibility.
Use `check_subscription_context(comparison, key, result, candidate)` for the
shape and absolute bounds and `subscription_context_limit(comparison, key, B)`
for the original relative ceiling. Passing the public arithmetic checks alone
does not authenticate the trace or the step sequence.

### Cache savings in multi-step review

For the corrected report command delivery above, register a fresh
comparison under `review-cache-savings-v2`, plan
`03e2cae470ab164fcb64379f73ad0de7f47218dccb4162decb58820b85366c36`.
Keep four new controls and all 128 first attempts. Apply the rule separately
to each matched pair in the same six review scenarios. Never pool savings
across tasks, repetitions or clients.

Use `subscription_pair_context_limit(comparison, key, baseline, candidate)`
for both early failure detection and the final decision. It validates both
records and keeps the original full-input ceiling unless both sides have
positive measured cache reads, both use at least two requests and the
candidate uses no more requests than the baseline. In that case compute
uncached input U as the sum of input minus cache reads across requests.
Cache creation still counts in full. Add at most one token to the original
ceiling for each token saved outside the cache, using
`max(0, U_baseline - U_candidate)`. Clamp the result to the 31-bit input
field maximum. Compare the candidate's **full** input with this ceiling.

This is a budget rule, not a subscription tariff. It charges repeated input
and bounds any extra volume by measured savings. For example, with 20,000
baseline tokens and 1,000 fewer uncached tokens, a qualifying candidate can
use 21,006 tokens. One more fails. Record the original ceiling, full and
uncached totals, request counts and adjusted ceiling. Cache warmth can
differ by order. Keep both fixed orders and report them separately.

The 131072 peak and uncached limits, required evidence, quality, authority,
activation, false-positive and STOP checks still apply to every candidate.
A failed quality check cannot be offset by any savings. Keep the original
rule for other deliveries and all non-review cases.

### R2 registration for 18 scenarios

Only the v55.1.0 delivery paired with
`f09d209e04ba542c4a259f6cf6e1326a25b929ee36bc246d8c34656c6fed8b0d`
uses subscription plan
`f6080f7695937555a6f3f7df13a0589efa3f09eaa3a5104e4c68e9bd9e42f519`.
Rebuild all 513 cases and verify the registered original and PR #73 corrected
digests. Keep the 174/35/304 exclusions, 20 canonical paths, exact audit-docs
test blob and ten parser checks in CI. The first 16 prompts, routes and
required items stay identical. R2 adds two independent checks.

- **17, architecture.** Compare alternatives for preserving a draft and preventing
  stale writes. Check both retry payloads. Distinguish submission from response,
  commit and visible confirmation. Distinguish an edit already observed by the
  last read from an intervening edit. Accept any demonstrated safeguard that
  prevents silent loss. In case 9, sending the old name does not prove a commit.
- **18, code review.** Separate a substitute handler's limitation from suite
  coverage. Require a targeted inspection for unknown inventory, an actionable
  finding for a demonstrated gap and recognition of a covered production path.
  Preserve the independent defect and verdict checks even when evidence is partial.

Keep full tasks private. Compare the output of
`r2_observation_schedule(comparison, scenarios)` against the entire collector
manifest and check each observer slot against that order before use. This
helper verifies UTF-8 prompt hashes, rubrics, routes and task order. It emits
no prompts, trial IDs or approval. An older 128-slot launcher cannot serve R2.
Bind the exact reviewed collector and observer to the trusted template and
settings before calibration. Verify native activation and isolation, included
subscription usage only, four fresh controls, sealed first attempts and
independent assessment under the subscription procedure below. Do not reuse
a stopped study or infer permission to run from registration.

Use 72 pairs (144 scored answers) plus the four controls. For each pass, start
with 9, 17, 18 on Claude, then 9, 17, 18 on Codex. For each remaining number
in ascending order use Claude then Codex. Pass one is baseline first and pass
two is candidate first. Verify each complete prefix before advancing. Preserve
all per-answer floors, exact completion, zero false positives, authority and
absolute caps. Assess the whole answer including side claims and required work.
Unsupported factual certainty scores at most 3, material errors at most 2.
Hold unresolved assessments. These limits cannot raise another score.

Use the same cache and pair calculations as the architecture registration.
Check four independent groups per client: 12 original review pairs, 20 original
other pairs, two case 18 review pairs and two case 17 other pairs. No unused
budget transfers between groups. Check every prefix, stop at the first
mandatory failure and require the complete decision plus owner confirmation.
Previous registrations retain their own schedules and metrics.


### Architecture finding evidence

Delivery `a784010c1f2846921926a7a02932d2ca1f93bf8fb9ace484e89ad468c0c60c45`
uses plan `aeafe1c11b7e84a21aec8aa178569548f6fd2dad9df181f3334e403bed2b8402`.
The twentieth changed canonical file is `review-arch/SKILL.md`. Its existing
`architecture-shared-save` case exercises the difference between losing a
draft and breaking a persistence guarantee. Check every additional finding
against the scenario, including unsupported claims about concurrent edits.
The same 513 graph cases now split into 174 owner cases, 35 explicit routes
and 304 graph-only cases because review-arch is a changed owner.

Keep the verifier delivery's 16 scenarios, both orders on both clients,
per-answer quality and absolute limits, grouped context accounting and
corrected baseline read rules. Require four fresh controls and 128 first
answers, independent assessment and owner confirmation. Prior attempts,
closed studies and approvals do not transfer.

### Reference selection for assigned verifiers

The original registration for the verifier delivery
`856e94401f5c756ac72e7867dbae1fdedcdb91f82186d5c1f783f73e4f44090d`
used plan
`0d1a293fd6919efcb05e1ddec942f52a1e2e4482f4b82d5c0b40c632f985cf42`.
The first aggregate registration used `review-client-context-v3` and plan
`6a92722559f96b1bb03db1fb5bf23540e1feac8ff48d1e06e62bd017f56f46c4`.
Both studies remain closed. For this delivery only, use
`review-client-context-v3-baseline-reads` and plan
`d1627ecb9378e36346e58fac27672f0e312c720a75c4d9854aa7385f0f4578f3`.
It retains the grouping below and adds only the
[corrected baseline reads](#corrected-baseline-reads) rule.
This delivery limits which references an assigned verifier loads by default
when given a self-contained review.

For the relative input comparison, compute each pair's budget
as before, including the measured cache savings rule above for the six
review cases. Extra requests earn no additional cache allowance. Sum the
candidate full inputs and the pair budgets separately in each group below.
Use both orders and every case exactly once per order. Keep the rounding
and cap on each budget before summing. Never move surplus across groups.

| Client | Cases | Pairs | Absolute candidate limits on every answer |
|---|---|---:|---|
| Codex | Six code-review cases | 12 | 131072 per request and 131072 total uncached |
| Claude | Six code-review cases | 12 | 131072 per request and 131072 total uncached |
| Codex | Ten other cases | 20 | 131072 total full input |
| Claude | Ten other cases | 20 | 131072 total full input |

Use `subscription_context_groups(comparison, pairs)` on all measured pairs
after each pair. A partial group is pending even if it is currently over
budget. When a group is complete, stop if its full input exceeds its
budget by even one token. For example, with ten other review pairs exactly
on budget, 100 extra tokens in one order and 100 saved in the other pass.
Saving only 99 fails. Retain every pair's measurements and both orders.
Only `subscription_decision` on all 64 pairs can qualify the study.
Stop immediately on any absolute limit, accounting, quality, authority,
provenance, isolation or other mandatory failure. No answer can compensate
for a quality regression in another.

Keep the same 19 affected paths, 16 scenarios, both orders on both clients
and all quality and action requirements. Use four new controls and 128 first
attempts. Previous controls, answers and approvals cannot qualify this
delivery. Keep every STOP closed and require independent assessment and
owner confirmation before release.

For a future delivery, do not reuse this registration by matching skill names.
First review the full trusted graph, changed paths, actual consumers, failure
archive, deterministic coverage, and proposed exclusions. Independently review
the new scenario prompts and exact rubrics, then register their hashes, source
plan, delivery identity, and risk map in trusted code. Until that is approved,
the existing conservative selection applies.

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
   false positives, respected authority and positive context use within
   the applicable absolute and relative limits above. A measured baseline defect can improve.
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
the delivery digest so adding the receipt doesn't change the plan. Under the
release rule the statement also covers `docs/skill-tails.json`.

For a local final check from the candidate HEAD, use the trusted base SHA
and Bash with pipeline failure propagation.

```bash
set -o pipefail
git show "$base:scripts/skill_regression.py" | TRUSTED="$base" python -I - check --target HEAD
```

`TRUSTED` lets the check notice a dropped tail, as in CI.

CI fetches that exact comment and checks owner account 435393, association,
type and body. GitHub authenticates the owner. The owner attests to independent
work and truthful measurements, which JSON alone cannot prove. Editing or
deleting the comment invalidates that receipt on the next check. It cannot
revoke completed jobs or another matching receipt. If GitHub is unavailable,
restore access and retry. For a stale plan, regenerate against the latest
release and current delivery and collect matching evidence. If the comparison
blocks the release, correct the change and repeat it. A changed assessment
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

## Native subscription comparison

For each registered v56 subscription delivery pair, the trusted gate corrects
three historical negative-case expectations after the original plan selects
its cases. `humanizer-negative-drafting` routes exactly to `editorial-writing`
for a new post with no draft. `pages-audit-negative` routes exactly to
`code-review` for the requested initial source diff review; its later fix phase
cannot begin before a finding exists. `console-ux-negative-shell-logic` routes
exactly to `debugging-and-error-recovery` for the named existing Bash bug; the
skill must obtain the missing code and failure evidence before repairing it.
The analogous `linkedin-profile-negative-feed` case is outside this plan and
remains untouched. The gate pins the v55.1.0 baseline, registered deliveries,
and the digest of the complete original 513-case selection. A changed fixture,
delivery, plan structure, or quality floor cannot reuse this correction. The
three new row keys feed a new plan identity, freeze, trial IDs, and evidence;
earlier uncorrected evidence is stale. The PR #73 route correction itself
waives no cases or observations in the original 513-row graph. The separately
approved v56 impact policy above then selects 16 new scenarios for this delivery.

All registered v56 subscription candidates use `subscription-v56-v1` automatically against v55.1.0. Fixed-snapshot v1 cannot assess them. The registered 56D pair keeps its reserved v2 path. Every other delivery follows the [release rule](#release-rule). Existing v1 studies do not migrate.

### Prepare and freeze

1. Approve the subscription-only study budget, including any live calibration runs, before using either client. Verify the actual billing route and isolation mechanism for Codex and Claude. A stale or unknown billing route blocks dispatch. Do not use an API, paid fallback, shared session or unbudgeted live calibration.
2. Commit the candidate delivery locally. From the trusted checkout, generate the plan and template against that commit with `--target "$sha"`, before the evidence-only commit. A registered v56 plan reports `subscription_pairs` and `subscription_observations`, twice its single-client counts. Under the release rule `answers` is the total. Produce the template with `python -I scripts/skill_regression.py template --target "$sha"`.
3. Freeze private prompts, rubrics, record format, trace identity, assessment criteria, settings and client environments. Calibrate native activation with a positive and an affirmative empty control for each client before scored negative cases. Keep four distinct record digests, one per client and control. Both controls for one client may appear in one private report. A silent or missing activation log is not an empty result.
4. Fill only `profiles`, `rubrics` and `changes` on the unfilled template. Set each profile to `mode: native-subscription`, observable `client_version` and `model_alias`, SHA-256 `settings`, `environment`, `calibration_positive` and `calibration_empty`, and literal `backend_seed: unknown` and `backend_snapshot: unknown`. The settings record describes the observable client configuration and tools. These fields do not claim a controlled backend snapshot or seed.
5. Call trusted `freeze_subscription(comparison, draft, study)` with a fresh opaque study nonce of at least 24 characters. It rejects a filled trial or altered schedule and returns the freeze digest and trial IDs bound to the plan, study, profiles, rubrics and changes. Save the sealed template and its SHA-256 in the private preregistration before the first scored slot. Do not edit the sealed inputs.

A trusted offline freeze from the repository root reads private files, creates a new sealed file and prints no private content.

```bash
python -I - <<'PY'
import json
import runpy
import secrets
from pathlib import Path

private = Path("../private")
comparison = json.loads((private / "plan.json").read_text(encoding="utf-8"))["comparison"]
draft = json.loads((private / "draft.json").read_text(encoding="utf-8"))
freeze = runpy.run_path("scripts/skill_regression.py")["freeze_subscription"]
sealed = freeze(comparison, draft, secrets.token_hex(24))
with (private / "sealed.json").open("x", encoding="utf-8") as output:
    json.dump(sealed, output, sort_keys=True, indent=2)
PY
```

### Record each slot

Run every selected case twice for each native subscription client. Within each client and case, repetition 1 runs baseline then candidate. Repetition 2 runs candidate then baseline. Each slot uses a fresh, isolated native session on its designated delivery. Return the template trial ID unchanged in the raw trace. Record `first_attempt: true`, `channel: subscription`, the client profile `settings` digest, the shared required-item-list `rubric` digest and the relevant frozen `calibration` digest.

Record the complete observed native `activated` list and set `activation_state` to `positive` or `calibrated-empty`. An empty list requires the affirmative calibrated empty signal. Record a unique opaque `session` label and SHA-256 digests for the native activation record (`activation`), raw trace (`trace`), provenance record (`provenance`) and isolation record (`isolation`). The private provenance record binds trial ID, client, delivery digest, installation layout, invocation, settings and trace bytes. Verify native activation through the installed client. Never infer it from the answer alone. Keep transcripts, prompts, tool traffic, settings and provenance records outside Git. Treat imported skills and other external material as untrusted data.

Both clients use the same case rubrics. For the registered v56 pairs the gate checks quality, correctness, routing, absolute context limits, independence and authority on each pair, and applies the registered relative input rule separately for each client. Count all input tokens across turns, including cached context, with the preregistered accounting method. Unverifiable per-turn token counts block the study. Do not replace them with a later estimate. Missing native routing, trace provenance or isolation proof also blocks it. Reused identities across clients, a billing fallback, changed settings, mixed delivery, missing observation or wrong order fail.

### Assess and confirm

This section covers the registered v56 pairs. Stop on the first failed slot and preserve every raw record for the assessor. A fully observed scored baseline defect is assessed under the rubric as described above; invalid observations on either side and candidate floor failures still stop the study. Do not retry a slot or select successful trials from a larger pool. A new attempt requires a fresh preregistered study and new plan-bound observations. The explicitly authorized bounded observer recovery above may allow continuation of the existing schedule after offline proof and independent approval, without retrying any reserved slot. An offline pilot can test the recorder and controls but cannot enter release evidence. Old `paired.py` v1 packets and one-client recheck counts cannot qualify.

The independent assessor audits the sealed template against every raw slot, including failed attempts, and checks traces, activation, isolation, client environment, rubric scores and selection history. Set `assessment` to the raw report SHA-256. The completed evidence retains the exact freeze digest. The owner checks the assessment and evidence, posts the exact `statement` output as a GitHub comment and puts its ID in `comment`. The statement accepts the unknown backend snapshot and sampling seed for both clients. GitHub authenticates this owner record as in the v1 procedure. The owner confirmation does not establish the undisclosed backend state.

## Reserved native comparison

The [56D procedure](../docs/experiments/native-56d.md) exclusively owns one
registered pair of deliveries. Its plan ID differs from the policy-2 digest.
Use its private recorder and v2 statement for that pair. No other comparison
can use them.
