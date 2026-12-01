# Counterexample pass

After an empty ordinary review, the coordinator uses the finder brief and finishes its notes before opening the verifier pass. For a delegated role, supply its brief, the pinned hunks, applicable project rules and PR description. The verifier also receives candidate locations and claims. Use the skill's read-only and scope restrictions in both roles. When working inline, keep the same order. A structured public report is the last step. Its findings array is for verified defects and material test gaps.

## Finder brief

Build a small table of counterexamples for the changed behavior and its tests. For each row record the location, subject, input, promised result, result of the changed or faulty operation, relevant assertion, and disposition, in that order. Use concrete values. Two comparisons serve different purposes:

- **Caller behavior.** Try a supported input absent from the examples. Combine a documented boundary with a value that takes a different internal branch. For example, if a function changes its working limit on large inputs and promises to preserve its default, trace a large input at that default. Follow conversions and method dispatch on the actual receiver. Derive the expected result independently of the changed expression.
- **Test sensitivity.** Design one ordinary incorrect implementation that would satisfy the added assertions. Start from what those assertions share. Change position, ordering, comparison, or environment only where it affects the operation. Supply a new input with different expected and faulty results. Trace the other relevant assertions too. An assertion that rejects the substitute closes this gap.

Forward a row that shows a contract mismatch or an escaping fault to verification, using its location and the claim demonstrated by the row. Keep a conditional trigger when the mechanism follows from the source. Rows with equal outcomes, a catching assertion or an unknown contract stay in the working notes. Derive the handoff from the rows so a concrete discrepancy cannot disappear in a separate empty candidate list. A substitute must represent a realistic implementation choice. A table hard-coded to the example inputs can defeat almost any test and supplies no useful finding.

## Verifier brief

Check each proposed claim on its own subject. First derive the result independently from the diff and supplied evidence. For a behavior change, establish the obligation and compare the old and new results for the same input. For a test gap, trace the proposed wrong operation against the visible assertions and evaluate the distinguishing input against the contract. The production implementation can be correct while the test accepts the wrong operation.

Record the concrete counterexample or contradiction before deciding. If the wrong operation survives the relevant assertions and breaks the contract, retain the test-gap finding at the test. For a test that inherits the environment, evaluate both implementations in the same supported environment. If another assertion catches the fault there, name it and withdraw that gap. Keep a narrower supported claim when its original wording overstates the harm. Mark a conditional source-grounded failure plausible and give its trigger.

Read the exact sentence the author would receive. It needs a correction the author can make to this change. A sentence that only explains how the fix works, notes missing context, or asks for more examples without a surviving fault belongs in the notes. Withdraw an inherited issue outside the change. Before withdrawing a test gap, check that the cited assertion actually fails with the proposed wrong implementation and its specific input or environment.

For a test-gap claim, the subject of all three checks is the assertion. If a realistic wrong operation passes the relevant tests and violates the contract on a specific input, report the gap at the test with that input. If wording could imply a production defect, narrow the finding to the demonstrated gap. Before submitting an empty result, check that each established mismatch or surviving wrong operation has either a finding or a concrete counterexample that defeats the same claim.

## Observed numbers

For a compatibility promise, derive the base result independently. An author's statement of equivalence supplies the obligation. For a numerical contract, express the expected and returned values in the same units. If the contract specifies significant figures, write the normalized coefficient and count its digits separately from the exponent. Distinguish the calculation's working precision from the precision promised to the caller.

When a bounded check supplies several observed numeric outputs with an exact expected value for each, compare every row. If execution is permitted, pipe a JSON array to [compare_review_numbers.py](../scripts/compare_review_numbers.py) on standard input. Each row has five strings: `location`, `input`, `basis` (the source of the expectation), `expected` and `actual`. Use the base as the expectation only for inputs covered by a preservation promise. Use an independently established oracle for changed behavior. The helper compares finite decimal values exactly. Formatting, signed-zero distinctions and approximate tolerances need their own contract-specific check. Under static-only restrictions compare supplied values by reading.

Hand each distinct mismatch to verification with its input, both values and the basis. Check the cited obligation and that the measurement used the reviewed revision. Matching rows cannot refute a mismatch on another input. Group cases sharing a cause in the final finding.

### Verifying a measured mismatch

Give the verifier the exact contract quotation, its source, the captured input and both values. Ask it to answer two questions independently for that row. Does the cited obligation prescribe this expectation on this input? Does the evidence establish this actual value at the submitted revision for the same operation and units? For each question record `supported`, `contradicted`, or `unknown` with the source or counterexample. An intended behavior change can invalidate a base-as-expected comparison.

When both answers are supported and the exact comparison differs, report the mismatch with its input and the correction required by the contract. If a premise is contradicted, withdraw that row. An unknown premise follows the ordinary plausible-risk and coverage rules. An independently documented new requirement can fail even when the base also failed on that input.
