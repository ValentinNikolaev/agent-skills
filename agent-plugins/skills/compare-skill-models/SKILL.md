---
name: compare-skill-models
description: Compare models running one pinned skill on matched cases. Use for model selection and regression trials with a grading key, including cost and latency when measured.
---

# Compare Skill Models

Determine which model can perform a particular skill on the user's workload. Use a single-case review for feedback on a patch. Use a skill revision experiment when the instructions themselves are the variable.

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
