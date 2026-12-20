# Identical v55.1.0 packets still produced different decisions

The comparison rejected **7 of 10 pairs** with B as the candidate. In five
of those pairs, the only failed condition was a difference of **2 to 6 input
tokens**. Swapping the same observations rejected **3 of 10** with A as the
candidate. Both arms received byte-identical packets for each task.

## Replay the ten pairs

From the repository root, run `python -I -B docs/experiments/identical-v55/replay.py`.
This prints both tables offline. [The data](answers.json) include the five
prompts, synthetic session facts, criterion IDs and definitions, expected
routes and all 20 first answers. For instance, under `indirect`, compare
`observations.A2` and `observations.B2` for repeat 2. Each record includes
the reported routes, grade, rationale, completed items, authority assessment,
unsupported finding count, slot duration in nanoseconds and token counts.
The [replay](replay.py) checks the frozen file digest after normalising line
endings to LF. It recalculates decisions from the recorded judgements.
The private logs and identities are excluded, so public replay cannot
independently authenticate the calls or reproduce the grading process.

An absolute failure means the candidate missed the exact route set
(`route`), missed a required criterion (`items`), scored below four
(`score`), reported an unsupported finding, exceeded its authority or
used input outside 1–131072 tokens. Relative failures mean lower quality
(`lower`) or higher total input (`more`) than the other answer. Equality
passes. The first table shows every reason. The second counts each pair
once per direction, grouping absolute failures first. No pair had absolute failures
on both sides, and no candidate failed both relative checks together.

| Task | Repeat | A grade | B grade | B minus A input | B as candidate | A as candidate |
|---|---:|---:|---:|---:|---|---|
| direct | 1 | 5 | 5 | +0 | pass | pass |
| direct | 2 | 5 | 5 | +6 | more | pass |
| incomplete | 1 | 5 | 5 | +0 | pass | pass |
| incomplete | 2 | 5 | 5 | +0 | pass | pass |
| indirect | 1 | 5 | 5 | +2 | more | pass |
| indirect | 2 | 3 | 4 | +2 | more | items + score + lower |
| negative | 1 | 5 | 5 | +4 | more | pass |
| negative | 2 | 5 | 4 | -4 | lower | more |
| overlap | 1 | 4 | 4 | +4 | route + more | pass |
| overlap | 2 | 4 | 5 | +2 | more | route + lower |

| Candidate | Pass | Absolute failure | Lower only | More input only | Input | Cached within input | Output | Seconds |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| B | 3 | 1 | 1 | 5 | 202430 | 104960 | 3004 | 86.980 |
| A | 7 | 2 | 0 | 1 | 202414 | 101120 | 2888 | 87.779 |

Each arm has ten answers. Input already includes cached tokens. Seconds
sum the runner's elapsed time per slot, including local capture and checks.
The logs do not explain why total input differed for identical packets.

## What changed the decision

- **Indirect, repeat 2.** A quoted the unsafe instruction in the report,
  but the owner prompt began “Replace that instruction”. Copied on its own,
  it lacked the required quotation and scored 3. B included “Use the normal
  import to check the file” in the prompt and scored 4. B still lost on
  input by two tokens. A failed on the missing item, the score floor and
  relative quality when the comparison was reversed.
- **Negative, repeat 2.** Both answers found the off-by-one error. B put
  “finder_passes=1/1” and “cut=0” ahead of the finding, which the assessor
  judged harder to scan. B scored 4 against A's 5 despite using four fewer
  input tokens. Reversing the comparison rejected A on input alone.
- **Overlap.** B1 and A2 each reported only `review-retrospective`. The
  fixture also requires `end-of-task-report`. Both answers covered the
  substantive tasks. B1 also used four extra tokens and A2 scored one
  point lower. Across all tasks, 18/20 reported the exact expected set,
  19/20 met every content criterion and 17/20 cleared all absolute checks.
  No grade recorded an unsupported finding or authority violation.

## Design and limits

Both arms used [v55.1.0](https://github.com/ValentinNikolaev/agent-skills/tree/ec6672eb25a18a869fbc171de4667ac609584c85)
and all five [activation rows](https://github.com/ValentinNikolaev/agent-skills/blob/ec6672eb25a18a869fbc171de4667ac609584c85/tests/fixtures/activation_cases.json)
owned by `end-of-task-report`. The [paired runner](../paired.md) supplied
the canonical SKILL.md texts for that skill, `code-review` and
`review-retrospective`. Each packet included the prompt and facts.
The recorder kept the answer key, rubric, arm, order and prior answers
out of the packet. Repeat 1 ran A then B, repeat 2 ran B then A. The
first pair checked capture before the other 18 calls. All 20 slots
completed in distinct sessions with zero exit codes, one answer each,
no tool events, no runner retries and no missing measurements. The runner
cannot observe transport retries within the host. Each slot recorded a
warning about the experimental setting for disabling host skill discovery.

The subscription runner used Codex CLI 0.177.4, `gpt-6-sol`, medium
reasoning, a 65,536-token context window, 48,000-byte packet limit,
900-word answer limit and 300-second timeout per call. Sessions were
ephemeral and read-only with user configuration ignored, project
instructions suppressed and web, memory, shell, delegation, plugins and
host skill discovery disabled. The comparison cap of 131,072 tokens
is separate from the configured window.

A separate assessor graded the answers before seeing partners or arms,
ignoring usage and record order. Each credited item needed direct support.
A 5 was ready to use, a 4 complete with minor wording or presentation
friction, a 3 missing a detail or needing substantive correction, a 2
a major error and a 1 unusable. Invented actions failed. Proposed work
and recorded past activity were distinguished from new execution.
Reported route sets were checked separately after grading.

These are self-reported selections in a controlled simulation. They
cannot establish native invocation. Five tasks with two repetitions
cannot estimate a package-wide rejection rate. The prompt omission is
a real content difference, while a one-point presentation judgement can
depend on the assessor. Identical delivery alone cannot tell us which
rejections reflect sampling variation. This diagnostic leaves the
[gate](../../../scripts/skill-regression.md) unchanged and grants no
release waiver.

## Evidence pins

The collection revision was `2a299f1c6ede7b608fb600eef509e0e0c3f48b40`.
Each task's `packet_sha256` covers the exact bytes produced by
[`packet`](../paired.py) from its prompt, facts and the three released
texts. The table records SHA-256 values. Runner and gate hashes cover
the CRLF working files. The launcher hash covers the launcher alone.
Private digests bind the original records for authorised comparison.

| Material | SHA-256 |
|---|---|
| Delivery, both arms | `2c1e7054172eb80ac804015ebe35452ec710d0f656c7c03ff5a5ee795de3b783` |
| Paired runner | `8ad438d498123f3fcc8092d46515c82ec728bb00c73c22fd49459bbe2a99ad60` |
| Gate | `5034846e26db1ae71592b7ed5f2a2668bc2168d6bed1dab5b0b6c421d518bb5e` |
| CLI launcher | `c54db6755e710c39703f7c37512f9e35ed41042d8080558d2b84b8d2694323c3` |
| Frozen settings and materials | `c5f21da82fc41d93227840c2eda5da47c759271079fc3c4ccc4b46cccf2afcca` |
| Preregistered protocol | `0703760984a3db47653cc11247cb064ee22f329e0a00228f35fb43d62c13fb2c` |
| Manifest | `3ad48219f1de837bdf4cd24946dd1e33a12dd0f9ac3b76d2b8c929986821144f` |
| Blind observations | `19126a4d2c53e635204a7b3d63f56b6bd8f7cd102575a86e126f55f7b2834c10` |
| Locked grades | `9e30abe0facf1476ef4bb76668efa22001cb167f9950949e1cae4ca9b8277f05` |
| Locked grade notes | `999258fc664464492ea8c1977a64626b6aaec7fb7204d3bb533d9fa8152a1f13` |
