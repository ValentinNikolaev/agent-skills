# Skill experiments

The [paired benchmark runner](paired.md) freezes task inputs, collects first attempts and replays independent grades offline.

The [subscription diagnostics](subscription-diagnostics.md) group independent failures in existing native attempts and scored comparisons before another live study.

The [candidate recheck checklist](recheck.md) compares pinned committed candidates and identifies verification scopes that need refreshing.

The [first-attempt history search](attempt-history.md) finds recorded failures and passing controls across archived studies.

The [v55.1.0 identical-packet calibration](identical-v55/README.md) replays ten pairs in both directions and separates input differences from route and quality failures.

The [v53 behavioural baseline](behavioural-baseline/README.md) freezes offline action, discovery and route-cost controls. Its model trials remain unevaluated.

The [matched model comparison](compare-skill-models/README.md) runs the pinned review skill on K7, R2 and M4 and grades each model against the original key.

The [Luna counterexample experiment](code-review-luna-counterexamples/README.md) tests an additional review pass on historical misses and ten new PRs, including four held back for the final comparison.

The [v40 follow-up on eight new Go and Python PRs](code-review-v40-new-prs/README.md) compares Sol and Luna and traces missed Go findings through repeated reviews, candidate verification, and executable checks.

The [v40 code-review study](code-review-real-pr-v40/README.md) tracks seven revisions and checks the selected skill on real Python and Go PRs, the original 18 comments, and two additional PRs.

The [real-PR comparison of code-review v38.2.0 and v39.0.0](code-review-real-pr-v39/README.md) scores false comments across 48 reviews of Python and Go changes by GPT-6.2 Sol and GPT-6 Luna.

The [v38.2.0 and v39.0.0 code-review comparison](code-review-v39/README.md) records four model responses to the same defect and control patches, with the scoring key and observed limitations.

The [judge and coverage trial](judge-and-coverage.md) compares how two skill
versions interpreted the same preference ballots and sequence-check results.

The [code-review fix-round experiment](classification-phases/README.md) compares a permission change before and after displaying a cached record. Its [regression grading key](../../tests/fixtures/code_review_deltas/grading.md) covers both outage paths and the clean control.

The [humanizer pilot](sim-humanizer/README.md) used six synthetic passages. The base and both proposed edits each passed all 18 checks. Its replay instructions and scored texts accompany the report.

The [v55 writing trial](writing-v55/README.md) tested removing the humanizer’s six-pattern checklist. The two versions tied across 36 edits including the model-only comparison, so the checklist stays.

## Transfer of edit history

Three rounds tested whether giving a skill editor a history of previous revisions improved its proposed edit. The arms were the existing skill, an edit produced without that history, and an edit produced with it. Each executor answered four tasks twice per arm in each round. A response passed only when all three predeclared criteria passed (`111` in the score files).

| Executor | Skill | Base | Without history | With history |
|---|---|---:|---:|---:|
| Qwen | [audit-docs](journal-transfer/round-01/results.json) | 3/8 | 1/8 | 3/8 |
| Qwen | [prove-checks](journal-transfer/round-02/results.json) | 0/8 | 2/8 | 1/8 |
| Qwen | [verify-impl](journal-transfer/round-03/results.json) | 2/8 | 2/8 | 2/8 |
| GPT-6 Sol | [audit-docs](journal-transfer/sol-replication/round-01/results.json) | 6/8 | 6/8 | 6/8 |
| GPT-6 Sol | [prove-checks](journal-transfer/sol-replication/round-02/results.json) | 8/8 | 8/8 | 8/8 |
| GPT-6 Sol | [verify-impl](journal-transfer/sol-replication/round-03/results.json) | 8/8 | 8/8 | 8/8 |

On fresh GPT-6 Sol tasks, all arms scored 7/8 for [audit-docs](sol-transfer-followup/audit-docs/results.json). For [prove-checks](sol-transfer-followup/prove-checks/results.json), the base and history-free arms scored 4/8 and the history-informed arm scored 8/8 after a [positive control was corrected and rerun](sol-transfer-followup/prove-checks-control/results.json). In the original packet all three arms lacked sufficient evidence to pass that control. The improvement came from two dependency-discovery cases with one pair of authors. The results support testing those cases again with different authors and failure mechanisms.
