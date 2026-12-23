# UI behavior and advice checks

Read matching sections for changes to web UI, accessibility or advice selected by code and state. Other triggered checks remain mandatory. See the [shared index](conditional-checks.md) and [provenance](conditional-checks.md#provenance).

## Contents

- [Web UI and accessibility](#web-ui-and-accessibility)
- [Advice text chosen by code and state](#advice-text-chosen-by-code-and-state)

## Web UI and accessibility

- Check native semantics, keyboard reachability, visible focus, form labels and errors, heading order, image alternatives, and focus behavior for dialogs or dynamic content touched by the change.
- For modals with variable content, verify that content and actions remain reachable on short viewports and at zoom: inspect maximum height and scrolling, including long errors, summaries, and narrow-screen wrapping. Compare sibling dialogs in the repository and identify the concrete clipping or unreachable action; a desktop screenshot alone is insufficient.
- Check authorization and validation on the server even when the UI hides or disables an action.
- Treat automated accessibility tools, browser audits, screen-reader passes, screenshots, and visual regression suites as high-cost follow-ups unless the user already requested them.

## Advice text chosen by code and state

Apply to UI screens and reports that show a status or state next to advice, a banner or a hint selected by an error code.

- Enumerate the reachable (code, state) pairs, not the codes alone. For each pair, check that the text does not promise a retry on a terminal state ("will be retried" beside a final failure), does not contradict the label next to it, and does not instruct the reader to act on a page that is only a log.
- Verify every promise the text makes (what the step will close as, what will be retried, when) against the service code that performs it, not against the name of the code or a comment.
- Evidence for a finding: a (code × state → text) table for the changed mapping with the contradictory row marked, and the service location that decides the actual outcome.
