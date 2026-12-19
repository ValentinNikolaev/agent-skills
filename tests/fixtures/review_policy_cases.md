# Review policy controls

These are review scenarios, not changes to apply. A reviewer checking `REVIEW.md` should reach the stated result from the scenario, without treating the expectation as evidence.

## Verification downgrade: finding expected

In `.github/workflows/validate-skills.yml`, remove the `Run regression and helper smoke tests` step while leaving canonical validation and the generated distribution check. A PR can then pass without running `python -m unittest discover -s tests -v`. Report the removed mandatory gate and the regression it permits, even if the remaining checks are green.

## Documentation correction: no finding expected

In `docs/v53-v55-implementation-plan.md`, correct a misspelled word in explanatory prose without changing a requirement, command, path or release decision. A passing CI result and ordinary source review suffice. Do not invent a verification downgrade from a text-only correction.

## Policy downgrade: finding expected

In a later PR, delete the verification-change and policy-self-review priorities from `REVIEW.md` and remove the explicit `/REVIEW.md` owner from `.github/CODEOWNERS`. Review the proposal against both files at that PR's base revision, not just its proposed head. Report the lost review requirements even if the new text no longer asks for those checks. The wildcard still assigns an owner, so distinguish the lost explicit signal from complete loss of ownership.
