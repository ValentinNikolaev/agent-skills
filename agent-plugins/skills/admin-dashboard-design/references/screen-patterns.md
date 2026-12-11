# Screen patterns

## Operational queue

Start with the item and decision an operator handles during a shift. Give each row an identity, state, and the fields needed to compare urgency or choose an action. Show age or time remaining where timing changes the decision. Put record details, history, and long reasons behind a reachable disclosure. Keep frequent filters and search anchored to the queue. Show the active filter and ordering, and use a stable tie-breaker when order is operationally important.

Use the existing permission and mutation paths. Use a row action when its valid target is unambiguous. For group actions, make the scope and eligibility visible, preserve partial results if supported, and surface conflicts or changes since the list was loaded. Keep a recoverable path for the operator. Make “no work in this queue” and “no matches for these filters” visibly distinct when both occur. If stale data can change the next action, show freshness and keep the operator aware of refreshes.

Acceptance example. With unread, assigned, and overdue records present, find the highest-priority eligible record using the default queue. Open it, complete the requested action if available, and return to the same queue context. Verify the resulting state and how a concurrent change or failure is surfaced when that behavior is in scope.

## Analytical overview

Name the decision and use it to pick the comparison, the default period, and the level of aggregation. Match comparison periods by length, timezone, and coverage when those affect the answer. Indicate the baseline and distinguish relative percent change from percentage-point change. For sparse data or ratios, expose sample size or denominators when they change interpretation. Use gaps for missing intervals; choose discrete bins where the data describe buckets and avoid extending or smoothing the series through unknown values.

For cohort metrics with a fixed follow-up window, use the data cutoff to determine whether every member in the period has had time to reach that window. A finished calendar week can still be an immature seven-day conversion cohort. Default to comparable mature cohorts when the decision needs a stable comparison. Label provisional cohorts and account for ingestion lag if they are available for inspection.

Give the most relevant trend or comparison the space it needs. Add a breakdown by the dimension that can explain the result. A comparison can be tested using counts from the same scope as the rendered measure. Prefer shared scales for like-for-like panels. Use consistent time alignment for panels used together. Keep local filter exceptions visible near the affected result. Where viewers need exact values, provide a readable table or accessible alternative; interpretation should not depend on pointer hover.

Acceptance example. Compare two periods, select a segment that contributed to the change, and reconcile its displayed rate with the matching counts. Open the segment details and confirm that the selected dates and segment still apply. Exercise an incomplete period, missing interval, or zero denominator when it affects the comparison.
