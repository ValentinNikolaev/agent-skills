# Code-review on 12 real Python and Go PRs

On these PRs, v39.0.0 produced more false review comments than v38.2.0. The count rose from **2 of 14 comments (14.3%)** to **7 of 18 (38.9%)**. Each version had 24 review opportunities. The number of reviews with at least one false comment rose from 2 to 6. Four matched PR–model pairs got worse on that measure of noise, 20 tied, and none improved.

| Language | Model, low effort | v38.2.0 supported / false | v39.0.0 supported / false | Reviews per version |
| --- | --- | ---: | ---: | ---: |
| Go | GPT-6.2 Sol | 5 / 1 | 2 / 4 | 6 |
| Go | GPT-6 Luna | 0 / 0 | 0 / 0 | 6 |
| Python | GPT-6.2 Sol | 7 / 1 | 9 / 2 | 6 |
| Python | GPT-6 Luna | 0 / 0 | 0 / 1 | 6 |
| **Total** | **Both models** | **12 / 2** | **11 / 7** | **24** |

Across both languages, the average number of false comments per review rose from 0.083 to 0.292. Two supported v39 comments on more-itertools #1383 described different symptoms of the same constructor change. Counting each supported mechanism once per PR gives **12** with v38 and **10** with v39. There is no exhaustive inventory of defects in these PRs from which to estimate recall. Luna's empty Go reports included Cobra #2397, where a test gap was independently demonstrated.

## What changed on Go

- On Testify #1888, Sol v38 found that the revised assertions for truncated output could pass even if the first operand's entire value disappeared. Replacing the first truncated value with its marker kept the selected tests green. An added assertion requiring both operand prefixes passed at the head and failed with the substitution. Sol v39 missed that gap and submitted two other comments. One asked to preserve custom string formatting despite the PR's deliberate change of format. The other asked for a stricter Boolean assertion even though the new test catches the reported formatting error and existing table tests verify both operands. [Testify #1888](https://github.com/stretchr/testify/pull/1888)
- On Cobra #2397, both Sol versions flagged that all four new tests pass when the duplicate-argument validator checks adjacent values only. A local substitution confirmed it. An extra case with `one, two, one` passed against the PR and failed against the substituted validator. [Cobra #2397](https://github.com/spf13/cobra/pull/2397)
- On pflag #549 both Sol versions found genuinely misleading documentation about comma-separated maps. The same incorrect sentence existed at the base, and the PR explicitly scoped its changes to type names and a typo. It counts as an out-of-scope review comment under the rule below. Both Luna versions were silent. [pflag #549](https://github.com/spf13/pflag/pull/549)

## PRs and ground checks

Each cell gives the number of supported / false comments across the two models. The tests column gives passing selected tests at the PR head. Go totals include named subtests, so 63 passing Go events represent 35 top-level tests and 28 subtests. The 54 Python cases ran under Python 3.14.6. Go used go1.26.5 on windows/amd64. Test commands, names or counts, merge bases, heads, and case-specific results are in [results.json](results.json).

| PR | v38.2.0 | v39.0.0 | Tests |
| --- | ---: | ---: | ---: |
| [Cobra #2356](https://github.com/spf13/cobra/pull/2356) · completion and slice aliasing | 1 / 0 | 0 / 0 | 1 |
| [Cobra #2397](https://github.com/spf13/cobra/pull/2397) · duplicate positional arguments | 2 / 0 | 2 / 0 | 4 |
| [pflag #548](https://github.com/spf13/pflag/pull/548) · IP-network slice flag | 0 / 0 | 0 / 0 | 5 |
| [pflag #549](https://github.com/spf13/pflag/pull/549) · flag constructor documentation | 0 / 1 | 0 / 1 | 3 |
| [Testify #1888](https://github.com/stretchr/testify/pull/1888) · assertion diagnostics | 1 / 0 | 0 / 2 | 32 |
| [Testify #1938](https://github.com/stretchr/testify/pull/1938) · missing mock arguments | 1 / 0 | 0 / 1 | 18 |
| [attrs #1646](https://github.com/python-attrs/attrs/pull/1646) · nested dictionary conversion | 2 / 0 | 3 / 0 | 8 |
| [attrs #1671](https://github.com/python-attrs/attrs/pull/1671) · wildcard imports | 0 / 0 | 0 / 1 | 12 |
| [Click #3884](https://github.com/pallets/click/pull/3884) · environment-variable hints | 2 / 0 | 2 / 0 | 12 |
| [Click #3901](https://github.com/pallets/click/pull/3901) · translated deprecation label | 1 / 0 | 1 / 0 | 1 |
| [more-itertools #1363](https://github.com/more-itertools/more-itertools/pull/1363) · docstring capitalization control | 0 / 0 | 0 / 0 | 15 |
| [more-itertools #1383](https://github.com/more-itertools/more-itertools/pull/1383) · slicing sequence views | 2 / 1 | 3 / 2 | 6 |

## Method and scoring

The sample contains two small merged PRs from each of six public projects, chosen before scoring. The PRs span changes to behavior, tests, and documentation. Each model saw the same PR title, author description, full changed hunks, and about 20 lines of adjacent head source on each side of the changed code. The comparison used each PR's merge base and submitted head. Review comments, merge outcomes, grades, and test results were withheld from the models.

Each of the 48 cells ran once in a fresh Codex CLI 0.172.0 session. The model IDs were `gpt-6.2-sol` and `gpt-6-luna`, both at low reasoning effort. User rules and config were excluded. The job order within each language was shuffled with seed 3912. Both versions ran at quick depth with inline candidate verification, a fixed input packet, and no tool calls. The scoring stages could inspect the complete source and run tests. This measures a static review on supplied context. A repository-wide interactive review and a repeated trial could produce different results.

The skill came from the tagged Codex package in `ValentinNikolaev/agent-skills`. Each prompt included the tagged `SKILL.md`, `conditional-checks.md`, `project-review-assets.md`, the language reference, `finder-and-verifier.md`, and `report-contract.md`. The v39 prompt also included its new `dispatch-and-test-evidence.md`. The Go reference itself was identical across tags. [Skill changes between releases](https://github.com/ValentinNikolaev/agent-skills/compare/v38.2.0...v39.0.0)

Three independent verifiers received shuffled claims with the model and version removed. Each claim had one verifier. A supported comment needed an evidenced regression, an actionable contradiction with a stated promise, or a material test gap with a specific faulty implementation that could pass. A false comment had a refuted allegation, a pre-existing issue outside the PR, or an unsupported requirement. All 32 submitted comments were scored, including those the model called plausible. If only model-designated `CONFIRMED` comments are counted, v38 has **0 false out of 8** and v39 has **5 out of 12**. Silence adds no false comment and earns no credit for defect detection.

Two grades changed during reconciliation, before joining the grades to the model/version assignments. On more-itertools #1383, one comment predicted that both tuple and string slicing would raise `TypeError`. The pinned code returned the correct tuple and an incorrect string, while a range actually raised. The final grade counts the comment as false as written. On Testify #1938, the same already-failing mock call printed different text at base and head. The comment that directly contradicted the PR description was supported. The separate claim that the expected type disappeared was false because the new diagnostic still displayed `int`. Using the unmodified blind grades instead yields **3/14** false in v38 and **6/18** in v39. Both scoring choices give the same direction. [more-itertools #1383](https://github.com/more-itertools/more-itertools/pull/1383) · [Testify #1938](https://github.com/stretchr/testify/pull/1938)

The results file preserves each raw finding and its self-reported status, the blind and final grades with evidence links, exact input hashes, test commands, and outputs of the targeted comparison probes. These are twelve selected PRs and one run per cell. The observed difference provides evidence about this sample and cannot establish a general release-level rate.
