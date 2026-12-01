# Shared dispatch and test evidence

## Side effects shared by several modes

When a change moves a write or notification across a dispatch, identify which modes now reach it. Compare each affected mode with its observable promise. For example, a preview and an apply operation can compute the same proposed edits but give different guarantees about saving them. Check for an early return, rollback, or caller guard before reporting a regression. Name one affected input and the resulting state. A metric explicitly required for both modes is a legitimate shared effect.

## Tests for decisions and outgoing values

For a changed compound decision, ask which operands are allowed to determine the outcome independently. Inspect the existing rows for a pair that varies each such operand while holding the others fixed and changes the expected result. If the suite checks only the cases where both operands agree, show a wrong implementation that passes those rows and a reachable input that distinguishes it. Respect constraints that make a combination impossible.

When an outgoing call is the promised effect, follow the contract-critical value into the assertion. A wildcard on the destination or quantity may accept a wrong delivery. A wildcard on an opaque trace identifier can be appropriate when another assertion pins the promised values. Identify the accepted wrong call before proposing a tighter check.

## Evidence for claims about a test

Choose a comparison that proves the specific claim. For a missed regression, change a production outcome and show which existing assertion still passes. For brittleness, preserve the public result and contractual side effects and show which assertion fails. For a runner that hides failures, an intentionally failing assertion can establish propagation through the runner. Label outcomes as observed or predicted and use the smallest applicable comparison.
