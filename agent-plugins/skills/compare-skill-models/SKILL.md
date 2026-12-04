---
name: compare-skill-models
description: Detect newly listed successors to benchmarked GPT models, or compare models running one pinned skill on matched cases with a grading key, latency and usage measurements.
---

# Compare Skill Models

Determine which model can perform a particular skill on the user's workload. Use a single-case review for feedback on a patch. Use a skill revision experiment when the instructions themselves are the variable.

## Check the GPT catalog

Before a GPT comparison, or when asked about new senior models, check the host's listed models once in the controlling session. When the repository's `code-review` skill is installed with catalog support, use `python "<code-review-dir>/scripts/select_review_model.py" --check-catalog`. By default it reads `codex debug models`. Use `--catalog PATH` for a saved snapshot and identify it as such.

With a standalone installation, read the host catalog and the model IDs in the [published GPT trial](https://github.com/ValentinNikolaev/agent-skills/blob/v44.1.0/docs/experiments/compare-skill-models/gpt6-matrix.md) or the user's newer graded cohort. Exclude hidden and already tested candidates. Look for an explicit upgrade target of a tested ID, a higher numeric version within its family, a newer unsuffixed GPT generation, or a Pro tier at or above the highest tested generation. A different display name or a change in menu order supplies no evidence of succession.

Tell the user in the current chat which new candidate IDs appeared, why they qualified and that their review performance is unmeasured. Suggest the matched review cases at medium and high. Group candidates in one notice and skip IDs already announced in this conversation. An empty successful result needs no notice during other work. For a discovery-only request, report the result and finish. If the check fails, report that availability is unknown. A notice leaves the controller's current model assignment in force.

## Freeze the comparison

1. State the decision, candidate models, baseline and budget. Pin the target skill and the references it actually loads. Reuse an existing fixture runner, grading key and verified historical first answers when they match the question.
2. Select cases with observable outcomes. Include a clean or negative control when unnecessary action would count against a model. Before collecting answers, write down the evidence required per case, what earns partial credit, and which errors would rule out a candidate.
3. Keep a manifest of the skill revision, hashes of the exact case inputs and grading key, model identifiers, harness, tools, effort, context and output limits, timeout and planned repeats. Hold these settings constant where supported. When comparing deployment profiles with different tools or budgets, attribute differences to the whole profile.

## Collect first answers

Give each model a fresh session per case. Provide the skill, relevant material and identical case input. Keep the key, expected outcomes, other answers and repository history out of the model's reach. For tool-using cases, provide equivalent isolated workspaces and record the relevant actions.

Save each first answer before grading, along with completion status, elapsed time and reported token usage. Preserve missing fields as unknown. Record failed attempts and retries separately. A recovered answer and a later run's telemetry belong to different attempts. Never substitute another model under a requested model's name.

## Decide from the evidence

Apply the frozen key to each answer. Prefer executable checks for outcomes and cite the answer passage for claims about reasoning. Grade without model labels when practical. Separate confirmed hits, misses, unsupported findings and limits of the supplied evidence. A correct verdict can still lack the required explanation.

Report one row per case and model, with the input identifier, grade and evidence, timing, tokens and cost if available. Cached input is a subset of input where the provider defines it that way. Label price-based estimates with the tariff and billable units. Link the first answers and the reproducible procedure. Mark failed or missing cells and limit the recommendation to the cases actually compared. Identify the next discriminating case only if the choice remains open.
