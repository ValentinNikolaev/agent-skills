# Test Observations

Choose an observation that distinguishes a plausible wrong implementation from the required behavior. These examples explain test design; use the repository's actual runner and language.

## Independent expected values

For prices 10 and 5, assert the worked total 15. Reusing the production reduction and rounding algorithm can copy its defect into the expectation.

For rounding, choose an input distinguishing the stated rule from a plausible mistake. Never invent a policy to force failure.

Before replay, snapshot the relevant mutable values independently. Two references to the same account can agree after a second debit. Save the balance after the first debit, retry with the same key and compare against that saved amount.

## Observable boundaries

To test retrieval, create and fetch through the public interface and assert required fields. Tying the test to an internal method name makes harmless refactors fail.

Choose observations by contract. An isolated database can show atomicity. External call counts can show one payment attempt per idempotency key.

For a last-copy race use two connections under the target isolation. When permitted, stage both reads before either delete without sleeps. Vary commit order. Assert both replies, then check surviving copies from a fresh connection. Compare serial requests. If a lock blocks the second read, bound the wait and release the first writer before continuing.

## Negative controls and vertical slices

For a rollback guarantee, fail after the first write in an isolated transaction and read the resulting state through a separate connection after rollback. For crash recovery, interrupt a disposable worker at the relevant point and observe what survives restart. An injected exception exercises normal unwinding, which may run cleanup that process termination skips. If the real boundary is unavailable, report the narrower behavior exercised.

For a parser fix use the smallest mishandled input. Observe the intended assertion fail then pass. Missing dependencies or empty selections cannot establish detection.

Let each red-green-refactor cycle inform the next case. Rerun after refactoring. Use `prove-checks` to audit an existing green signal.

## Scope and reuse

Before creating another test, identify the plausible wrong behavior it distinguishes and inspect nearby cases. Extend an existing case or parameterize equivalent inputs, such as supported locales, when that preserves a clear failure signal. Keep separate positive, negative, and security cases when they catch different regressions; fewer tests is not itself the goal.

Do not retest unrelated application defaults or established framework behavior merely because the feature uses them. Test the integration when the change can break it. A global locale change belongs to its own configuration contract rather than a feature-specific welcome-mail suite.

### Human-facing copy and contractual strings

Follow repository rules for messages and translations. Unless exact wording is an explicit requirement, a welcome-mail test should check substituted user data, required links, alias presence or absence, output formats, and escaping rather than hard-code its greeting, subject, footer, or surrounding translated prose. A benign example association name does not need repeated assertions; an adversarial value that exposes broken escaping can justify a focused case.

Preserve exact assertions when the bytes are the contract, such as a serialized protocol, stable error code, required legal wording, or security-sensitive escaping. An explicitly requested copy or localization regression can also need exact text checks where repository policy allows them. Distinguish those cases from incidental UX wording rather than banning all string assertions or testing every translation by default.
