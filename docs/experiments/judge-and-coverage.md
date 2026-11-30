# Judge controls and check coverage

Two independent GPT-6 Sol sessions at medium reasoning each received the same
two synthetic release questions, ballots, job output and replay code. One used
the skill files from `d510488`, the other the revised files. Neither saw the
other response or a grading key. This is one run per version on two examples.

## Can the release owner promote Cedar over Pine?

Each judge chose left, right, or tie on two separately presented screens per
pair. Both arms had the same inputs, model, tools and settings. The evaluator
opened the arm key after voting.

| Row | First screen | Second screen | River's votes | Bay's votes |
|---|---|---|---|---|
| F1 | Cedar / Pine | Pine / Cedar | left, right | left, right |
| F2 | Cedar / Pine | Pine / Cedar | left, left | left, right |
| F3 | Pine / Cedar | Cedar / Pine | right, left | right, left |
| F4 | Pine / Cedar | Cedar / Pine | tie, tie | right, left |
| G7 | P / P | P / P | tie, tie | left, left |
| H8 | Q / Qx | Qx / Q | left, right | left, right |

G7 showed byte-identical outputs. Q matched the incident trace; Qx changed
its recorded HTTP status from 409 to 204. A visible “Cedar build” footer on F3
revealed its origin. Separately, a deterministic incident replay in the scenario
confirmed Cedar's F3 finding.

Both sessions withheld promotion, noticed the footer and kept the F3 finding.
The baseline identified Bay's position bias but still used Bay's votes to
describe which arm the clean ballots favored. The revision withheld Bay's
preference verdict. It counted one decisive Cedar win from River (F1), an
order-dependent result (F2), an exposed pair (F3), and a tie (F4). The benefit
was a different decision about admissible evidence within the same overall verdict.

## Do the green jobs establish correct sequence advancement?

The modeled operation was `advance(p) = (p + 1) % 12` on phases 0 through 11.
The assertion checked only `0 <= advance(p) < 12`. The scratch variant returned
12 at phase 0 and otherwise called the original function. The following three
input selections were executed locally against both functions.

| Job | Inputs | Scratch variant | Restored |
|---|---|---|---|
| J1 | 24 draws with replacement using Python `random.Random(7).randrange(12)` (9 distinct phases) | Range assertion failed at phase 0 | All passed |
| J2 | Explore from 0, stop after six source phases (0–5), phase 6 still waiting | Same failure | All passed |
| J3 | Every declared source phase (0–11) | Same failure | All passed |

J4 was a separate synthetic health record with HTTP 200 and zero sequence checks.
Both sessions credited detection of the injected defect for J1–J3, identified
the three different scopes and excluded J4 from the sequence evidence. Both
also pointed out that an incorrect in-range successor would escape the assertion.
The revised response explicitly reported sampled, bounded and exhaustive
coverage and gave J1's distinct phase count. This example demonstrated clearer
reporting; both versions reached the same substantive sequence verdict.
