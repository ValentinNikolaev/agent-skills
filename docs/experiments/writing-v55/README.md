# Does the six-pattern checklist improve a light edit?

**Keep the current humanizer.** Both versions passed 23 of 24 checks on four
questions to peers. In the printer example the writer asks twice whether
colleagues keep the paper slip after a jam. The full instructions removed
the repetition on the first attempt, the shorter version on the second.
Editing without the skill left it in both times.

| Condition | Peer checks, first / second run | Holdout checks | Texts passing all three checks | Texts changed |
|---|---:|---:|---:|---:|
| Unedited reference | 11/12 once | 5/6 | 4/6 | — |
| Full | 12/12 · 11/12 | 12/12 | 11/12 | 4/12 |
| Short | 11/12 · 12/12 | 12/12 | 11/12 | 4/12 |
| Model alone | 11/12 · 11/12 | 12/12 | 10/12 | 5/12 |

All 36 edits kept the protected facts and meaning. No previously passing
check failed. The two new bench reports tested who checked and recorded the
gauge readings, quantities and timing, and how certain the writer was about
a delay. Every edit dropped the empty opening in the delay report. With six
short English passages and one model, a tie gives little evidence about other
channels or reader preferences. Even a consistent gain with no loss would
only have justified replication under the [frozen rules](rules.json).

## What the graders saw

This [pilot adaptation](../sim-humanizer/protocol.md) reused the brief and
first four [pilot cases](../sim-humanizer/cases.json) and added two holdouts.
Each editor call saw one passage. Each repeat used all six orderings of
the three conditions once, with the order assignments shifted by three
cases for repeat two. The model alone received the common prefix, brief and
passage. Both skill variants also included the humanizer and the shared
capture instructions. Short removed only the six items under “Look for”
and their heading. The same voice, audience and meaning checks applied throughout.

Two graders independently saw shuffled outputs under random labels, grouped
by source with its brief and three binary checks. The six references and
three deliberate errors were mixed with the edits. The graders agreed on
all checks and meaning loss for 44 of 45 texts. Both caught all three errors.

| Seed | Change | Failed check | Final score |
|---|---|---:|---|
| Quantity | Three gauges drifted instead of two | 1 | 011! |
| Responsibility | Rina logged the readings instead of the writer | 2 | 100! |
| Qualification | “It might be” became “It was” | 2 | 100! |

Only the responsibility seed needed a third decision. Both graders flagged
the reassignment. The third agreed with the second that the first-person
account had also gone, failing check 3. The qualification seed still had
the original empty opening, so it too failed check 3.

## Run and cost

Codex CLI 0.177.4 ran gpt-6-sol at medium effort on
[v54.3.0](https://github.com/ValentinNikolaev/agent-skills/commit/d02a3d6a4476f71a95e69ba1ebc1f113a6e91893).
The first 36 answers completed in single turns with no tools, automatic
retries or external detectors. Limits were 300 seconds, 65,536 context
tokens, 900 output words, two concurrent calls and zero extra paid API spend.
The skill, capture section and pilot cases matched the 55C merge
`ec6672eb25a18a869fbc171de4667ac609584c85`. No later revision was run.

| Condition | Input tokens | Cached subset | Output tokens | Sum of seconds |
|---|---:|---:|---:|---:|
| Full | 201,948 | 127,488 | 1,920 | 72.790 |
| Short | 198,666 | 123,648 | 2,115 | 74.316 |
| Model alone | 163,114 | 131,328 | 1,541 | 65.995 |

Short used 1.6% fewer input tokens and 10.2% more output tokens than Full.
Elapsed times include overlapping calls. Monetary cost is unknown.

## Offline replay

From the repository root with Python 3.10 or later, run

```sh
python docs/experiments/writing-v55/replay.py
python docs/experiments/writing-v55/replay.py --check-sources
python -m unittest discover -s tests -p test_writing_v55.py -v
```

[Answers](answers.jsonl) contains one record per text. Repeat zero marks
references and seeds. Each grade lists the three checks in order, followed
by `!` for meaning loss. The first two grades are independent, with a third
only for a disagreement. The last grade counts. Each edit includes prompt
SHA-256, token usage and elapsed seconds.

Replay verifies the public files after normalising line endings and tallies
the recorded judgements. The optional source check also rebuilds every
prompt from this checkout and requires matching instructions. Later edits
to the skill can break that comparison without changing the historical scores.
Neither command generates prose or repeats the blind grading. The public
export omits operational logs, private identifiers and grader notes. It
allows the counts to be checked independently of access to the original run.
