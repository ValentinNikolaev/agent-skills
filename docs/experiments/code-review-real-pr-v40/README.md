# Code-review v40 on real Python and Go PRs

The release candidate produced **0 false comments out of 18** in a fresh confirmation on the 12 PRs used for v39, across GPT-6.2 Sol and GPT-6 Luna. Its first run on the same PRs produced **1 out of 18**. Across those two runs it produced 35 supported comments and one false comment. The recorded v39 run had 11 supported and 7 false. Counts include repeat observations of the same defect. [Baseline study and pinned PRs](../code-review-real-pr-v39/README.md)

The released change asks the verifier to establish what worked before the patch, what the new code owes the caller, and what the same caller actually observes. It also checks whether another assertion already catches the proposed faulty implementation. A grounded conditional risk can still be reported. The new reference contains 535 words. [Released instructions](../../../agent-plugins/skills/code-review/references/verify-review-claims.md)

## Fresh reviews

Each cell gives **supported / false** comments from six PRs. The finder saw the frozen PR packet and its version of the review skill. Previous findings, grades and test outcomes were withheld.

| Language | Model, low effort | v39 | v40 selection run | v40 confirmation |
| --- | --- | ---: | ---: | ---: |
| Go | GPT-6.2 Sol | 2 / 4 | 8 / 0 | 7 / 0 |
| Go | GPT-6 Luna | 0 / 0 | 0 / 0 | 0 / 0 |
| Python | GPT-6.2 Sol | 9 / 2 | 9 / 1 | 10 / 0 |
| Python | GPT-6 Luna | 0 / 1 | 0 / 0 | 1 / 0 |
| **Total** | | **11 / 7** | **17 / 1** | **18 / 0** |

On Cobra #2397, Sol found that the duplicate-argument tests can pass with an adjacent-only comparison. Luna never reported a Go finding on these six PRs. In the first v40 run, the false comment asked attrs to snapshot an existing public name in a test whose stated purpose was to restore a previously broken wildcard import. [Cobra #2397](https://github.com/spf13/cobra/pull/2397) · [attrs #1671](https://github.com/python-attrs/attrs/pull/1671)

One confirmation finding asked for a correction to the Cobra #2356 PR description. The author says the fix limits a slice's capacity at the append. The diff allocates and copies the arguments before command lookup. The baseline rubric accepts an actionable contradiction with a stated promise. The blind grader used a code-and-tests-only interpretation and marked this finding false. Keeping that original decision yields **1/18**. Counting only findings requesting a code or test change, and excluding this description correction from the denominator, yields **0/17** for the confirmation. The data preserve both grades. [Cobra #2356](https://github.com/spf13/cobra/pull/2356)

## Rechecking the original 18 comments

The replay fixes the **comments** as well as the PRs. Its denominator always contains the same 11 supported and seven false v39 comments. Fresh reviews above can discover other issues. The primary replay follows the originating model for each comment, preserving the original mix of 17 Sol comments and one Luna comment.

| Candidate | Verification change being tested | False kept, of 7 | Supported kept, of 11 | Fresh supported / false |
| --- | --- | ---: | ---: | ---: |
| 1 | Check scope, promised behavior, witness and test coverage | 4 | 11 | 14 / 0 |
| 2 | Trace the complete base operation and the shared test path | 2 | 9 | 18 / 1 |
| **3, released** | Record the base, obligation and contradicting head outcome before disposition | **0** | **9** | **17 / 1** |
| 4 | Distinguish changed wording from lost information and check composed operations | 1 | 10 | 20 / 2 |
| 5 | Name a counterexample to the headline explicitly | 1 | 11 | 18 / 2 |
| 6 | Tie a proposed test substitution to the operation changed in the patch | 1 | 11 | 21 / 2 |
| 3, independent repeat | Same package, same model settings, new sessions | 1 | 11 | 18 / 0 |
| 7 | Start from the headline and request the finder's witness when necessary | 2 | 7 | 17 / 1 |
| 7, replay repeat | Same two-stage procedure | 1 | 7 | — |

Candidate 3 was selected for its result on the historical false comments and its fresh yield. On a repeat, the historical Testify #1938 claim about lost expected-type detail survived. The new message still contains `int`. A separate claim that the PR description overpromises unchanged output is valid. The two-stage handoff in candidate 7 also lost supported comments, so it was discarded. [Testify #1938](https://github.com/stretchr/testify/pull/1938)

An independent GPT-6.2 Sol verifier at **medium** effort rechecked all 18 original comments with additional numbered excerpts from the pinned source. Both packages received identical PR evidence, including helper implementations omitted from quick review. With v39 the verifier kept 11 supported comments and **3 false**. With v40 it kept **all 11 supported and 0 false**. The excerpt list and outcomes are recorded per PR. An earlier attempt to let the verifier read the checkout directly hit the Windows read-only execution policy in all nine PR groups of each arm. Only the subsequent inline-excerpt comparison establishes access to the extra source.

We also gave a fresh low-effort verifier the output from each discovery run. It retained 9 supported and 5 false comments for v39, 16 supported and 1 false for the first v40 run, and 15 supported and 0 false for the v40 confirmation. The losses among supported findings matter when choosing the depth and model for a real review.

## Two additional PRs

These two PRs were selected before the second revision and were excluded from tuning the released instructions. Each version received four fresh reviews across the two models.

| Sample | v39 supported / false | v40 supported / false |
| --- | ---: | ---: |
| [Cobra #2241](https://github.com/spf13/cobra/pull/2241) | 3 / 0 | 2 / 0 |
| [more-itertools #1359](https://github.com/more-itertools/more-itertools/pull/1359) | 4 / 0 | 3 / 1 |

Both models found that reusing a Cobra command tree can leave a help target with an earlier execution context. For the Python PR the author explicitly promises zero-repeat input preservation and early rejection of invalid repeat types. That puts pre-existing behavior covered by those promises in scope. An isolated comparison confirmed that an index-protocol object accepted at base fails at head. Luna's v40 comment that some invalid values could be accepted inconsistently did not establish that consequence. The selected upstream tests passed at both PR heads, one Go test and three Python tests with two subtests.

## Evidence and limits

The original packets were rebuilt and checked against the v39 input hashes. Fresh reviews used Codex CLI 0.172.0 with fresh ephemeral sessions and the same schema, PR description, changed hunks, neighboring head lines, models, effort and tool restrictions as the baseline. Each reviewed package came from ValentinNikolaev/agent-skills. Three independent graders checked shuffled new findings without the model or candidate identifier. The adjudication applied the original rubric to PR-description corrections consistently, including all five occurrences for Cobra #2356. Each version can emit several comments about one underlying failure. These PRs have no exhaustive defect inventory from which to estimate recall.

The 408 evaluation sessions, including discarded candidates, repeats, and verifier diagnostics, reported 24,708,174 input tokens (8,875,904 cached) and 191,208 output tokens. Summed session time was 7,179 seconds with concurrent runs. These are CLI usage counters and exclude the graders, local tests and release workflow. The two additional PRs and the confirmation repeat show why a zero in one run does not estimate a general false-positive rate. [Results, instructions, skill diffs, grades and source references](results.json)
