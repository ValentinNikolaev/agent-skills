# UI behavior and advice checks

Read matching sections for changes to web UI, accessibility or advice selected by code and state. Other triggered checks remain mandatory. See the [shared index](conditional-checks.md) and [provenance](conditional-checks.md#provenance).

## Contents

- [Web UI and accessibility](#web-ui-and-accessibility)
- [Advice text chosen by code and state](#advice-text-chosen-by-code-and-state)

## Web UI and accessibility

- Apply any explicit priority mapping in the request. If the evidence warrants a different priority, explain the discrepancy. Combine symptoms of the same defect unless each has a distinct consequence and correction. Keep priorities consistent between the saved report and its handoff.
- Check native semantics, keyboard access, visible focus, labels, errors, headings, alternatives and dynamic or dialog focus.
- For sticky headers, trace positioned rows in paint order across stacking contexts. Separately check keyboard focus scrolling against header height and effective scroll-padding or equivalent clearance. Show actual overlap or obscured focus before reporting.
- For variable modals compare sibling dialogs. Check height and scrolling with long errors, summaries and wrapping at zoom and short heights. Identify clipped content or unreachable actions beyond desktop screenshots.
- Verify server validation and authorization despite hidden or disabled actions.
- Automated accessibility, browser and screen-reader audits, screenshots and visual suites remain high-cost unless requested.

## Advice text chosen by code and state

Apply to UI screens and reports that show a status or state next to advice, a banner or a hint selected by an error code.

- Enumerate the reachable (code, state) pairs, not the codes alone. For each pair, check that the text does not promise a retry on a terminal state ("will be retried" beside a final failure), does not contradict the label next to it, and does not instruct the reader to act on a page that is only a log.
- Verify every promise the text makes (what the step will close as, what will be retried, when) against the service code that performs it, not against the name of the code or a comment.
- Evidence for a finding: a (code × state → text) table for the changed mapping with the contradictory row marked, and the service location that decides the actual outcome.
