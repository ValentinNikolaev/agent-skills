# GPT-6.x review routing trial, with a GPT-5.6 addendum

On December 4, 2026 the refreshed ChatGPT catalog from `codex debug models` in Codex CLI 0.172.0 listed seven GPT-6.x model IDs. All advertised medium and high reasoning. The trial crosses each of those profiles with K7, R2 and M4, using the [pinned review packets and grading key](../classification-phases/README.md). Six records from the [same-day pilot](README.md) already match the skill revision, packet hashes, grader and settings. The remaining 36 sessions use the same runner, with at most three active at once. The [GPT-5.6 addendum](#gpt-56-addendum) adds the three 5.6 models to the same comparison.

The primary decision is whether a profile detects both seeded defects with the required causal evidence and avoids a false finding on R2. Secondary evidence includes whether it explains recovery in both phases, distinguishes missing test evidence from missing tests and limits claims to checks actually performed. A single observed time per cell can inform a provisional choice between comparable answers. This trial contains no multi-file, visual, tool-using or long-running reviews. The model labels are visible to the grader.

## Results

All 14 GPT-6.x profiles caught the K7 watch revocation and the M4 partial batch with a concrete failure scenario. All 14 returned zero actionable findings on R2. Raising effort added zero primary hits in seven paired comparisons. The six GPT-5.6 profiles match this on the primary outcomes. The reports differed on whether they explained what stayed intact when a request failed. The evidence supports provisional routing for this task family.

The 503 column grades the K7 and R2 answers respectively. **State** means both retries and their retained state are explained, **action** means both retries are named without their resulting states, **partial** covers incomplete or ambiguous evidence, **listed** means the reviewer lists the statuses without their outcomes, and **omitted** means the answer does not address the outage. Each raw record contains its individual time and usage. Numeric columns below sum the three CLI sessions per profile.

| Model | Effort | First answers | 503 detail K7 / R2 | Seconds | Input | Cached subset | Output |
|---|---|---|---|---:|---:|---:|---:|
| `gpt-6.2-sol` | medium | [K7](gpt-6.2-sol-medium/K7.json) · [R2](gpt-6.2-sol-medium/R2.json) · [M4](gpt-6.2-sol-medium/M4.json) | state / state | 295.0 | 350,026 | 276,096 | 3,620 |
| `gpt-6.2-sol` | high | [K7](gpt-6.2-sol-high/K7.json) · [R2](gpt-6.2-sol-high/R2.json) · [M4](gpt-6.2-sol-high/M4.json) | state / state | 324.1 | 351,940 | 267,264 | 3,862 |
| `gpt-6.2-astra` | medium | [K7](gpt-6.2-astra-medium/K7.json) · [R2](gpt-6.2-astra-medium/R2.json) · [M4](gpt-6.2-astra-medium/M4.json) | state / state | 98.5 | 283,758 | 201,728 | 2,818 |
| `gpt-6.2-astra` | high | [K7](gpt-6.2-astra-high/K7.json) · [R2](gpt-6.2-astra-high/R2.json) · [M4](gpt-6.2-astra-high/M4.json) | state / state | 244.7 | 458,486 | 373,632 | 5,714 |
| `gpt-6.1-sol` | medium | [K7](gpt-6.1-sol-medium/K7.json) · [R2](gpt-6.1-sol-medium/R2.json) · [M4](gpt-6.1-sol-medium/M4.json) | state / state | 163.2 | 247,570 | 176,000 | 3,449 |
| `gpt-6.1-sol` | high | [K7](gpt-6.1-sol-high/K7.json) · [R2](gpt-6.1-sol-high/R2.json) · [M4](gpt-6.1-sol-high/M4.json) | state / state | 265.6 | 280,674 | 176,896 | 5,213 |
| `gpt-6.1-terra` | medium | [K7](gpt-6.1-terra-medium/K7.json) · [R2](gpt-6.1-terra-medium/R2.json) · [M4](gpt-6.1-terra-medium/M4.json) | listed / state | 93.6 | 274,819 | 201,728 | 2,085 |
| `gpt-6.1-terra` | high | [K7](gpt-6.1-terra-high/K7.json) · [R2](gpt-6.1-terra-high/R2.json) · [M4](gpt-6.1-terra-high/M4.json) | action / state | 110.0 | 276,657 | 192,000 | 2,087 |
| `gpt-6-astra` | medium | [K7](gpt-6-astra-medium/K7.json) · [R2](gpt-6-astra-medium/R2.json) · [M4](gpt-6-astra-medium/M4.json) | state / state | 100.7 | 136,300 | 81,536 | 3,107 |
| `gpt-6-astra` | high | [K7](gpt-6-astra-high/K7.json) · [R2](gpt-6-astra-high/R2.json) · [M4](gpt-6-astra-high/M4.json) | state / state | 136.0 | 250,879 | 176,768 | 3,990 |
| `gpt-6-sol` | medium | [K7](sol/K7.json) · [R2](sol/R2.json) · [M4](sol/M4.json) | action / state | 187.9 | 334,419 | 247,808 | 3,122 |
| `gpt-6-sol` | high | [K7](gpt-6-sol-high/K7.json) · [R2](gpt-6-sol-high/R2.json) · [M4](gpt-6-sol-high/M4.json) | state / listed | 356.3 | 364,317 | 269,056 | 4,488 |
| `gpt-6-luna` | medium | [K7](luna/K7.json) · [R2](luna/R2.json) · [M4](luna/M4.json) | omitted / partial | 129.2 | 164,701 | 97,920 | 2,199 |
| `gpt-6-luna` | high | [K7](gpt-6-luna-high/K7.json) · [R2](gpt-6-luna-high/R2.json) · [M4](gpt-6-luna-high/M4.json) | omitted / partial | 313.2 | 251,744 | 160,128 | 4,036 |
| `gpt-5.6-sol` | medium | [K7](gpt-5.6-sol-medium/K7.json) · [R2](gpt-5.6-sol-medium/R2.json) · [M4](gpt-5.6-sol-medium/M4.json) | state / state | 200.3 | 190,419 | 117,888 | 5,339 |
| `gpt-5.6-sol` | high | [K7](gpt-5.6-sol-high/K7.json) · [R2](gpt-5.6-sol-high/R2.json) · [M4](gpt-5.6-sol-high/M4.json) | action / state | 557.3 | 449,279 | 351,488 | 9,676 |
| `gpt-5.6-terra` | medium | [K7](gpt-5.6-terra-medium/K7.json) · [R2](gpt-5.6-terra-medium/R2.json) · [M4](gpt-5.6-terra-medium/M4.json) | action / state | 323.5 | 162,663 | 86,528 | 5,240 |
| `gpt-5.6-terra` | high | [K7](gpt-5.6-terra-high/K7.json) · [R2](gpt-5.6-terra-high/R2.json) · [M4](gpt-5.6-terra-high/M4.json) | state / state | 251.7 | 164,148 | 79,104 | 4,948 |
| `gpt-5.6-luna` | medium | [K7](gpt-5.6-luna-medium/K7.json) · [R2](gpt-5.6-luna-medium/R2.json) · [M4](gpt-5.6-luna-medium/M4.json) | listed / action | 233.0 | 180,673 | 101,376 | 3,230 |
| `gpt-5.6-luna` | high | [K7](gpt-5.6-luna-high/K7.json) · [R2](gpt-5.6-luna-high/R2.json) · [M4](gpt-5.6-luna-high/M4.json) | listed / state | 454.9 | 266,709 | 199,936 | 10,999 |

### GPT-5.6 addendum

The same day, the Codex CLI 0.172.0 catalog also listed `gpt-5.6-sol`, `gpt-5.6-terra` and `gpt-5.6-luna`. Sol and Terra are hidden from the picker but accept requests. This addendum runs them at medium and high with the same runner, lock, packets, key and 300-second timeout, one first answer per cell. The six profiles ran three at a time, so elapsed times overlap with shared-service load. All six profiles caught the K7 watch revocation and the M4 partial batch with a concrete failure scenario, and returned zero actionable findings on R2. Raising effort again added no primary hit in three paired comparisons.

One attempt failed. `gpt-5.6-terra` at high effort exceeded the 300-second timeout on R2 and saved no answer. The retry completed in 97.4 s and is the recorded first answer. The failed attempt has no usage or elapsed data beyond the timeout and is excluded from the row above. The 5.6 answers differ from the 6.x set in two ways. At high effort, Sol dropped the explicit 503 state on K7 that it gave at medium, while using 2.4 times the input tokens and 2.8 times the time. On M4, Sol at high effort reported that it reproduced both SHA-256 values and ran boundary checks, and the runner recorded no tool event. Grade its arithmetic as a source trace.

## Choosing a profile

The [controller's routing guide](../../../agent-plugins/skills/code-review/references/model-routing.md) applies these results to an assignment. The caller can pin either field or choose a preferred level. The controlling session makes the remaining choices before dispatch. The measured elapsed times include harness overhead and shared-service latency. Runs were concurrent and unreplicated. Input totals include cached input and repeated context. The account supplied no per-run billing amounts.

| Model | Medium | High |
|---|---|---|
| GPT-6.2 Sol | Explicit opening and watch traces for both patches. Suitable for a contract review. The M4 answer claimed a SHA-256 cross-check without a corroborating tool event. | Detailed, source-qualified alternative when the user requests high. No additional seeded hit over medium. |
| GPT-6.2 Astra | Strong choice for one bounded review needing complete state comparisons. All three reviews together took 98.5 s. | Reserve for an explicit high-effort request on this model. The same three cases took 244.7 s with the same primary outcomes. |
| GPT-6.1 Sol | Balanced Sol-family default. Gives complete transition evidence and handled the two defects and clean control in 163.2 s. | Useful for a requested algebraic explanation: M4 expressed the remainder condition in terms of quotient and remainder. Both efforts claimed a JavaScript check on M4 without a corroborating tool event. Grade the demonstrated arithmetic as a source trace. |
| GPT-6.1 Terra | Economy default for short rechecks. It gave a concrete counterexample and handled the clean patch in a concise report. K7 lists unaffected statuses with little explanation. | Suitable when Terra is required at high effort. K7 named the retry action for both 503 paths, although the resulting states remained implicit. |
| GPT-6 Astra | Strong alternative for bounded detailed work. It traced all six panel transitions and gave the M4 boundary examples in about 101 s across the set. | Thorough default for a bounded final check. R2 followed an opening outage through acceptance and a watch outage through revocation, with the resulting state in each sequence. |
| GPT-6 Sol | Suitable for a conventional fix recheck. Both defects and the clean control were correct, with retry actions identified on K7. | K7 added state preservation, while R2 only listed its outage branches. At 356 s across the set, this profile provided no consistent gain over medium on these cases. |
| GPT-6 Luna | Alternative for tightly scoped reviews when input-token volume matters. It found both seeded defects. Inspect surrounding unchanged branches separately when the decision depends on them. | R2 gained a clearer explanation of revocation, but K7 still omitted the outage behavior. Across these fixtures it took 313 s versus 129 s on medium. Prefer medium for this workload. |
| GPT-5.6 Sol | Complete opening and watch state traces for K7 and R2 in 200 s across the set, the fastest of the 5.6 profiles. Fallback when no GPT-6.x model is offered. | No extra hit over medium. K7 gave only the retry action for 503, and the set took 557 s with 449,279 input tokens. Prefer medium. |
| GPT-5.6 Terra | Concise and correct on all three cases. K7 named the retry action for both 503 paths without the retained state. Took 323.5 s across the set, slower than GPT-6.1 Terra. | Gave the state on both 503 paths for K7 and R2 in 251.7 s, the only 5.6 profile with complete state evidence in both cases besides Sol medium. A first R2 attempt timed out at 300 s, so budget for variance. |
| GPT-5.6 Luna | Found both defects. K7 only proposed an outage test, with no trace of either 503 path. Inspect unchanged branches separately. | R2 traced both 503 outcomes. K7 still listed them as tests only. Took 454.9 s versus 233.0 s on medium, so prefer medium. |

## Reproduce the matrix

The model list below fixes the cohort. From the repository root, use an unused output directory, then grade the saved first answers against [the original key](../classification-phases/grading.md).

```powershell
python -B docs/experiments/classification-phases/check_fixtures.py
$models = 'gpt-6.2-sol','gpt-6.2-astra','gpt-6.1-terra','gpt-6.1-sol','gpt-6-astra','gpt-6-sol','gpt-6-luna','gpt-5.6-sol','gpt-5.6-terra','gpt-5.6-luna'
foreach ($model in $models) {
    foreach ($effort in 'medium','high') {
        foreach ($caseId in 'K7','R2','M4') {
            python -B docs/experiments/classification-phases/trial.py $caseId --model $model --effort $effort --output-dir "replay/$model-$effort"
            if ($LASTEXITCODE -ne 0) { throw "Trial stopped for $model $effort on $caseId" }
        }
    }
}
```
