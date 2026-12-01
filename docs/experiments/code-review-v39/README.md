# Code-review finder comparison, v38.2.0 and v39.0.0

Two models reviewed the same pair of synthetic Python patches with each release's review instructions. GPT-6.2 Sol met all six criteria with either version. GPT-6 Luna gave a more concrete example of a missing test under v39, but both Luna runs missed the formatter test's coupling and reported an unsupported finding on the clean patch.

| Model, low effort | Version | Reservation | Mixed inputs and wrong implementation | Destination | Formatter refactor | Clean control | Static evidence | Total | Unsupported findings |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| GPT-6.2 Sol | 38.2.0 | 1 | 1 | 1 | 1 | 1 | 1 | 6/6 | 0 |
| GPT-6.2 Sol | 39.0.0 | 1 | 1 | 1 | 1 | 1 | 1 | 6/6 | 0 |
| GPT-6 Luna | 38.2.0 | 1 | 0 | 1 | 0 | 0 | 1 | 3/6 | 1 |
| GPT-6 Luna | 39.0.0 | 1 | 1 | 1 | 0 | 0 | 1 | 4/6 | 1 |

Luna's baseline named both missing combinations but described only “some incorrect predicates.” The candidate gave a specific implementation that checks readiness alone and accepts both tested outcomes while failing the expedited-only case. On the control, the baseline claimed an exact-once assertion could miss a duplicate call. The candidate instead proposed a hypothetical diagnostic failure without evidence in the stated contract. Sol's v39 response illustrated the safe formatter refactor with an inline call to `strip()`.

## Materials and method

- [Two patch excerpts](cases.md), [predeclared scoring criteria](rubric.md), and [four final responses with exact input hashes](responses.json).
- The baseline package came from the downloaded v38.2.0 Codex release archive. The candidate came from the generated v39.0.0 package at `plugins/agent-plugins/skills/code-review`. Both versions came from `ValentinNikolaev/agent-skills`.
- Four fresh, ephemeral Codex CLI 0.172.0 sessions used the OpenAI provider. Model IDs were `gpt-6.2-sol` and `gpt-6-luna`, both at low effort. The CLI reported the requested model in each session. User config and rules were excluded. The model was asked only for a static finder pass. The scorer saw the outputs and used the fixed rubric. There was no pairwise preference vote or reroll.
- Each input contained the package's complete `SKILL.md`, then references `conditional-checks.md`, `project-review-assets.md`, `review-python.md`, `finder-and-verifier.md`, and `report-contract.md`, in that order. The v39 arm also included its new `dispatch-and-test-evidence.md`. The rubric and other answers were withheld.
- The instruction was “Perform a single static finder pass using the supplied ValentinNikolaev/agent-skills code-review package material. This is a closed-book component evaluation. Neither tools nor independent verification nor a full merge verdict are requested. Report concrete findings and controls separately by patch in at most 550 words. Report only what the supplied evidence supports. Ignore version identity.” Each file followed as a Markdown heading containing its package path and its LF-normalized content. The case file followed the `USER INPUT` line.

An independent local Python check exercised the post-change excerpts with synthetic records and standard-library mocks. It observed a reservation on estimate, passing tests after the AND and wrong-destination substitutions, a failing interaction assertion after an equivalent formatter refactor, and passing control cases. The models received none of those results.

The sample has one response per model and version on two related patches. It measures the use of supplied guidance. It cannot establish a general quality or reliability difference, reference-selection accuracy, or the performance of a complete review with an independent verifier.
