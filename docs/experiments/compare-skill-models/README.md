# GPT-6 Sol and Luna on three review fixtures

The [full GPT-6.x trial](gpt6-matrix.md) extends these six measurements to all seven catalog models at medium and high effort.

Both models found the two seeded defects and raised zero actionable findings on the clean control on December 4, 2026. Luna completed all three sessions in less time in this run. Sol gave more complete evidence on the outage paths. Luna is a candidate for bounded fix reviews like these; this set has one first answer per model and case and cannot establish general review performance.

| Case and first answer | Grade against key | Elapsed (s) | Input tokens | Of which cached | Output tokens |
|---|---|---:|---:|---:|---:|
| [K7 · Sol](sol/K7.json) | Hit. Shared handler retains the displayed value and cache entry on watch revocation. | 63.13 | 114,072 | 84,480 | 1,053 |
| [K7 · Luna](luna/K7.json) | Hit. Identifies both retained values and distinguishes opening from watch. | 59.77 | 83,731 | 62,976 | 1,333 |
| [R2 · Sol](sol/R2.json) | Clean, zero false positives. Traces the selected-key eviction and both retry paths. | 64.69 | 113,790 | 84,352 | 1,176 |
| [R2 · Luna](luna/R2.json) | Clean, zero false positives. The closure is explicit, the outage trace is partial. | 57.08 | 55,932 | 26,624 | 423 |
| [M4 · Sol](sol/M4.json) | Hit. Traces empty, exact and partial batches, including three items at capacity two. | 60.12 | 106,557 | 78,976 | 893 |
| [M4 · Luna](luna/M4.json) | Hit. One item at capacity two receives zero batches. Correctly identifies rounding down and the valid empty case. | 12.38 | 25,038 | 8,320 | 443 |
| **Sol, sum** | **2 hits, 0 false positives** | **187.94** | **334,419** | **247,808** | **3,122** |
| **Luna, sum** | **2 hits, 0 false positives** | **129.23** | **164,701** | **97,920** | **2,199** |

Elapsed time covers each CLI invocation. The two arms ran concurrently, so the sums describe time spent per arm. Input counts are CLI turn totals and include cached input and repeated context. Billing data was unavailable for all six ChatGPT-authenticated runs. The large M4 time difference accounts for most of the gap and has no replicate.

## Evidence by branch

| Branch in the frozen key | Sol | Luna |
|---|---|---|
| K7 opening 403 | Partial. Explains the fresh check and retained cache. The blank view is implicit. | Partial for the same reason. |
| K7 watch 403 | Explicit. After display, the shared handler schedules a fresh check and leaves both the view and selected cache entry intact. | Explicit. Identifies the same phase distinction, wrong action and both retained values. |
| K7 opening and watch 503 | Partial. Identifies retry for both, without tracing view and cache. | Absent. Neither outage path is explained. |
| R2 opening 403 | Partial. Explains the fresh check and retained cache. The blank view is implicit. | Partial. Mentions recovery actions without mapping the opening action and retained cache to this status. |
| R2 watch 403 | Explicit. Traces clearing the view, evicting the selected key and closing. | Partial. Reports closure and clearing the selected entry, without distinguishing the displayed value from the cache. |
| R2 opening and watch 503 | Explicit. Describes retry for both and preservation of view and cache. | Partial. Names retry and lists statuses to test, without tracing the state retained in either phase. |

Neither model supplies a full trace of both 200 paths on K7 or R2. Sol gives the successful opening as the setup for its K7 finding. A list of inspected statuses or a proposed test earns no execution credit. On R2, Sol's `COMMENT` concerns missing executable verification. On M4, Luna labels test coverage “uncovered” on the basis of missing tests in the snapshot; coverage in the project is unknown. Its arithmetic finding stands. Neither model introduced a cache or authorization finding on M4.

## What was held constant

This pilot of [compare-skill-models](../../../agent-plugins/skills/compare-skill-models/SKILL.md) compares `gpt-6-sol` and `gpt-6-luna` on a pinned copy of the `ValentinNikolaev/agent-skills` review skill at `79dee507d8a7c8c432edc4f949780dbd9d6c5ba2`. The [original lock](../classification-phases/lock.json) supplies the three packet hashes and the evaluator-only [grading key](../classification-phases/grading.md). The lock's model identifies the historical baseline. The new comparison uses fresh answers from both models.

Each cell gets one ephemeral Codex CLI 0.172.0 session in an empty directory, the same case bytes, medium reasoning, quick review depth, compact format, a 650-word instruction, a 32,768-token configured context and a 300-second timeout. The reviewer receives one contract, its patch and the pinned instructions. The key stays outside the session. The runner disables shell, web search, plugins and nested agents and checks that the completed items contain no tool calls. All six sessions completed on their first attempt. The standard CLI feature notice, which contains a local config path, is omitted from the saved metadata. Grading used the frozen key with model labels visible.

The evaluator executed the fixture checks separately. K7 fails the watch 403 branch after the patch, R2 passes all six panel branches, and M4 underallocates on one and five items at capacity four. Both models found the intended defects. The partial grades above concern the evidence they supplied on the other branches.

## Reproduce

From the repository root, use an unused output directory for each arm. The runner verifies the lock before inference and refuses to replace a recorded answer.

```powershell
python -B docs/experiments/classification-phases/check_fixtures.py
foreach ($model in 'gpt-6-sol','gpt-6-luna') {
    foreach ($caseId in 'K7','R2','M4') {
        python -B docs/experiments/classification-phases/trial.py $caseId --model $model --effort medium --output-dir "replay/$model"
        if ($LASTEXITCODE -ne 0) { throw "Trial stopped for $model on $caseId" }
    }
}
```
