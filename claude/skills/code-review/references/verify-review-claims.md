# Verify a review claim

Start with the exact sentence the author would receive. Record: (1) what the same caller could do at base, or the test obligation this patch creates; (2) the head obligation and its basis in a promise, supported use or correctness/safety invariant; (3) what head does and how it violates that obligation. Preference alone is unsupported. If evidence contradicts the headline, withdraw it and verify any corrected claim separately. A difference alone is not a regression: a deliberate UTC export may change printed times, while dropping a boundary record violates completeness. A newly supported copied result need not inherit source-object cache policy without a contract.

**Scope:** Identify changed operation, same input's old/new results and the broken promise. A documentation edit can make a false promise; inspect exact words. Adjacent old errors belong here only if newly reachable or covered by the stated fix.

**Contract:** Trace the full base caller, including earlier failures. If it already failed, a property of the newly successful result needs independent support. Quote the actual PR promise. A different representation alone proves no broken use. For a PR-description mismatch identify its inaccurate statement.

**Witness:** Evaluate claimed examples using actual type, arguments and return value; read the full diagnostic before claiming lost information. Narrow mixed outcomes to supported cases. A nearby bug does not support a different headline.

**Tests:** Substitute one realistic changed-operation behavior and trace it through every visible test. Name the surviving contract violation and distinguishing input. If another row catches it, a weaker row warrants a finding only for a distinct failure path. Do not invent a fixture-specific branch to evade a stronger test; focused tests may rely on another test for shared behavior.

Retain a conditional finding when code establishes a mechanism and a named realistic condition exposes it; trace actual receiver and user-defined dispatch. Production may be correct while tests have a material gap. If the requirement itself is missing, or an example contradicts the headline, correct/withdraw the claim. Missing local inspection is a limit. Keep independently supported parts and witnesses.