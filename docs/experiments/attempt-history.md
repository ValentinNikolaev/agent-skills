# Search first-attempt history

Use [attempt_history.py](attempt_history.py) to locate recorded failures and
passing controls across completed paired studies and historical exports.
The command reads local JSON files and emits JSON to standard output. It does
not call the models, reconstruct grades, inspect private traces or update any
release evidence.

```powershell
python -I -B docs/experiments/attempt_history.py ../archive-a.json ../archive-b.json ../paired.json --task q72 --status fail
python -I -B docs/experiments/attempt_history.py ../archive-a.json ../paired.json --signal routes
```

All filters are optional and combined. Filter on the public task alias,
a precise failure signal (or `required` for any missing required item),
the source study alias, assessment status (`pass`, `fail`, `unknown`) or
source status (`assessed`, `partial`, `missing`) with `--source-status`.
Controls are searched across all supplied studies, even when a filter selects
only one study or excludes passing rows. The output retains the observed
outcome and signals, identifies possible passing controls with the same task
and input hash, and records missing input or evidence separately. The
`same_instructions` flag is true or false only when both instruction hashes
are supplied. A task and input match remains a candidate for comparison:
inspect study design, grading, revision, instructions and arm before drawing
conclusions. There are no pooled pass rates. Diagnostic next checks
describe evidence to inspect; causes remain undetermined.

## Diagnose recorded failures

Add `--diagnose` to the same query for a detailed view of each selected
attempt. The default output and filters are unchanged.

```powershell
python -I -B docs/experiments/attempt_history.py ../historical.json ../paired.json --status fail --diagnose
```

The additional fields in `diagnosis` are:

- `observations` retains the outcome, all recorded signals, the source
  statuses and whether the evidence hash exists. `required_items` reports
  the number met and the total from the paired assessment, or null when
  the historical export has no counts. Paired control rows also expose
  these counts. Meeting every required item can coexist with a route or
  other criterion failure.
- `hypotheses` gives a possible explanation and an evidence check for
  each recorded signal type. No signal is inferred from silence. An
  unknown outcome with no signals yields an empty list.
- `instruction_controls` identifies candidates by attempt ID. Their input
  relationship is matching or unknown, and the instruction relationship
  is matching, changed or unknown. Each comparison includes source statuses
  and whether an evidence hash exists. A matching instruction hash with
  incomplete evidence still needs verification in the archive.
- `prioritized_next_checks` begins with recovering incomplete assessment
  evidence when necessary, then examines recorded authority, environment
  and input-limit issues before skill selection and answer/rubric
  issues. Inspect the remaining signals and any comparison candidates.

For example, a paired route failure with four of four required items met
calls for checking the route and available catalog against the expected
skills. A quality failure that also misses a required item calls for
examining both the hashed item and the original quality rubric. A historical
required-item failure may have the hash of the missing item but no recorded
total. Recover the assessment before interpreting the extent of the miss.
Matching-input controls with matching instructions provide candidates for
comparison under similar recorded conditions. Changed or unknown instruction
hashes require checking the actual instructions, and the profile hash alone
cannot establish this relationship.

The view reports possible explanations. The original assessment remains the
recorded outcome. Exports and their hashes alone cannot establish
comparability, route success, rubric validity or permission for a new study
or change.

The command accepts an actual JSON report from
[paired_diagnostics.py](paired.md#measure-completed-assessments-offline).
Its study alias is `paired-<lock>`. The original trial ID, trace hash,
record hash, profile, revision, repeat, and study registration/assessment
hashes survive the import. The attempt identity is SHA-256 of the UTF-8
string `<lock>:<trial>`. The profile hash identifies the frozen execution
profile, so the instruction hash remains unknown. The command consumes the
attempt rows and source identifiers, ignoring aggregate measurements. It
does not rerun the paired validator or certify the report's provenance.

## Historical export format

Provide a JSON object with the following shape (hash strings below are
illustrative). Each row represents one original first attempt.

```json
{
  "schema": "first-attempt-history-v1",
  "study": "example-history",
  "source_status": "assessed",
  "attempts": [
    {
      "attempt_id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "task": "example-task",
      "arm": "baseline",
      "revision": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
      "repeat": 1,
      "input_sha256": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
      "instructions_sha256": null,
      "evidence_sha256": "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd",
      "status": "fail",
      "signals": ["routes", "answer"],
      "source_status": "assessed"
    }
  ]
}
```

- Choose public, consistent aliases for study, task and arm. They use ASCII
  letters, digits and `._:/+-` (maximum 160 characters, starting with a
  letter or digit). These aliases are echoed. Supply no private labels,
  paths, session IDs, text or logs. Review exports and output before sharing.
- Derive a stable SHA-256 attempt ID from the original occurrence identity.
  Keep it across exports of that occurrence. Hash the original unique
  attempt evidence, which may be a trace or occurrence-specific archive
  record, for `evidence_sha256`. Two independent attempts with identical
  answer text need distinct attempt IDs and occurrence evidence hashes.
  Use lowercase hexadecimal digests. Never substitute a later retry for
  the first attempt.
- Supply the original commit hash (40 hex characters), a positive integer
  repeat, and hashes of the actual frozen inputs and instructions. Use the
  same input framing/hash procedure for input comparisons across studies.
  Encode missing revision, input, instruction or evidence hashes as null.
- Preserve the original outcome as `pass`, `fail` or `unknown`. Use existing
  observed signals only; several can accompany one failure. Supported
  signals are `routes`, `quality`, `authority`, `false_positives`,
  `input_cap`, `environment`, `answer`, `other` and
  `required:<sha256>`. Hash private requirement identifiers consistently.
- Row source status is `assessed` for a known outcome backed by an evidence
  hash, `partial` for an incomplete record and `missing` if only the
  attempt's identity and metadata are available. An assessed failure needs
  at least one signal. A missing row has unknown outcome, no signals and
  null evidence hash. Use a top-level `source_status` of `partial` or
  `missing` for an incomplete or unavailable study, including an empty
  attempts list when no rows can be recovered. The default is `assessed`.
  Unreadable files stop the command with their input ordinal so a missing
  file cannot silently disappear from the search.

The tool returns each unique attempt once, even when repeated in the inputs
or referenced from several sources. A repeated identity with different
metadata, evidence assigned to multiple identities, or incompatible identities
for a study/task/arm/revision/repeat stops processing. Repeating an identical
source file is accepted; a changed file using an existing study alias is
rejected. For paired reports the original case substitutes for the task in
the within-study slot check. Reconcile conflicting records in the archive
before querying again. The returned source file hashes identify the exact
exports used, with source status retained at both study and row level.

An assessed historical result records the original assessment only. The
integrity checks cover the supplied indexing metadata, and the archive
owner remains responsible for hashing, public aliases, and the completeness
and comparability of exported observations.
