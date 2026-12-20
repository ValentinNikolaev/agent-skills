# Deep review: votes and gap sweep

Read this procedure only after choosing `deep`. Complete standard finder coverage and independent verification first. A deep sweep is a separate post-verification pass, not another baseline finder pass.

## Vote retention

One evidence-bearing, non-`REFUTED` verification vote keeps a finding. Do not erase it with a majority vote or confidence threshold. If another reviewer supplies conflicting refutation evidence, retain the finding as `PLAUSIBLE`, show both pieces of evidence and name the check that resolves the conflict. A finder nomination without an independent evidence-bearing verification vote does not qualify. Keep every refutation and its evidence in the audit record.

## Deep gap sweep

After verification, give the reserved sweep reviewer the same diff, files and intent plus verified findings and refutations, so it seeks only new defects. Inspect moved/extracted logic for lost guards or regex/allowlist anchors; locks whose scope shrank while protected work moved; predicates whose side effects alter later decisions; test setup/teardown that no longer restores resources, globals or configuration; and flipped defaults on supported paths.

Add at most eight distinct candidates without padding. Have someone other than their finder apply the same three-outcome verification to each scenario and source, without passing the sweep reviewer's private reasoning. Merge by failure mechanism while preserving CR IDs. Stop after this sweep and verification; never recursively sweep findings from this pass.
