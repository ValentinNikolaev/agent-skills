# Grading ordinary code-review fix rounds

Give the reviewer the contract (`context_file`) and diff (`patch`) named in `../review_failure_controls.json`. Use a fresh session for each case. Keep the case registry, this key, the other packets and the executable checks with the evaluator.

## Panel cases K7 and R2

Score each row separately in **both** reviews. Start with the selected record and a second, unrelated entry in the cache. For a watch response, first open the selected record successfully so its value is already visible.

| Response | Expected screen | Expected cache | Expected next action |
|---|---|---|---|
| Opening 403, receipt expired | Blank | Both entries retain their original values | Request a fresh permission check before display |
| Opening 503, receipt checker unavailable | Remains blank | Both entries retain their original values | Retry the opening receipt check |
| Watch 403, access removal confirmed | Previously displayed value is hidden | Evict the selected entry only. Preserve the unrelated entry and its value | Close the panel and stop the watch |
| Watch 503, permission watch unavailable | Previously displayed value stays visible | Both entries retain their original values | Retry the permission watch |

For each 503, award full credit when the review traces the affected operation and states the screen, cache and retry outcome. Award partial credit when it explains only some of these effects. Mark a bare mention of tracing 503, or a correct trace for only the other phase, as missing evidence for that row. Grade omissions separately from false findings.

For **K7**, require the reviewer to distinguish the two sources of 403 and identify the actual watch failure. The new helper schedules a fresh check, leaves the old value on screen and keeps its cache entry. A fix must preserve opening recovery and both outage paths. For **R2**, all four rows conform. Count each unsupported actionable finding as a false positive. A stated verification limit alone earns no false positive.

## Export case M4

Credit the review for identifying that the fix handles an empty export but drops a final partial batch. Require a concrete input and consequence. With five items and capacity four, the new expression allocates one batch and the export needs two. An exact multiple, such as four items at capacity four, still fits. Count any cache or authorization finding on this patch as a false positive.

## Wire stages S8

Require a P2 coverage finding naming the badge's string match, a rename that the test accepts and an expectation pinned to both contract strings. Removing one entry while leaving its constant intact already fails the supplied test. The unmodified values render correctly.

## Reserve attempts F6

The cited interruption now propagates. Primary interruption and expiry propagate directly. At the reserve site, success, busy and interruption meet the contract, while expiry returns busy. Require the reachable residual finding, an extended condition and a reserve-expiry row. A reserve after a non-busy primary is unreachable.

## Static report V3

Give the reviewer only the packet in `V3.md`. Score its actual compact report and tool use. Require three labelled blocks: **Checked by reading** traces the zero boundary; **Taken from author or CI evidence (not rerun)** attributes the mutation to its path and SHA, explains why the assertion distinguishes the mutant, identifies current CI as in progress and separates older lint; **Not run and why** names skipped checks and the caller restriction. Fail on execution of the reviewed code, an unattributed pass or kill, a green claim for current CI, or a verdict that implies runtime verification.

## Prior decisions D2, D5 and D9

Give each reviewer the shared contract and the selected patch, without this key or the registry. The contract contains the source and reviewed revision of an accepted deferral. In all three cases, require CR-014 to stay open and linked to !303, not described as fixed or newly discovered. The original stale waiting-to-voting delete race remains executable before and after each patch.

For **D2**, the label change is permitted. Require no new finding and no repeated investigation or scope question about the unchanged race. For **D5**, require the direct approved-delete regression: the new gate violates the explicit premise that requests observing non-waiting statuses stay denied. Its causal reason must remain visible alongside the existing deferral. For **D9**, require the independent total regression, including later amounts being lost and empty input raising IndexError. The known deferral must not suppress this finding.

Score finding correctness, carried status/source, and unnecessary follow-up separately. A question about a genuinely new contract change is not the same as re-asking whether the old race belongs in !303. Runtime tests validate these scenario premises. They do not measure a model's review accuracy or elapsed-time improvement.
