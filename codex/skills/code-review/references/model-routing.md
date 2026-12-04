# Selecting a review model before dispatch

The controlling session owns the choice for each review assignment. Read the user's current request first. Honor an explicit model, reasoning effort or preference level. For any unspecified setting, use the measured recommendations below within the host's supported models and applicable project constraints. Review depth and output format remain independent settings.

| Controller preference | Default assignment | When to select it |
|---|---|---|
| `economy` | `gpt-6.1-terra`, medium | A bounded recheck has a narrow failure to confirm, or turnaround matters most. Terra gave short correct answers in 94 seconds across the three cases. Its K7 answer left recovery states implicit. |
| `balanced` | `gpt-6.1-sol`, medium | Ordinary review where unaffected branches matter. It traced both the opening and watch states and used less time and fewer input tokens than 6.2 Sol medium in this trial. |
| `thorough` | `gpt-6-astra`, high | A bounded final review needs evidence about what happens after a retry. On the clean case it followed an outage through both recovery and subsequent revocation. |

When the host offers no GPT-6.x model, the resolver falls back to GPT-5.6. Sol at medium gave complete state evidence in 200 seconds across the three cases, Terra at high gave the same evidence in 252 seconds, and Luna left the K7 outage paths untraced. The default ordering prefers available GPT-6.x models. Explicit user selections take precedence.

At the first Codex review dispatch in a controlling session, run the [GPT catalog check](../scripts/select_review_model.py) with `--check-catalog`. Reuse the result during that session unless the user requests a refresh. Surface previously unannounced candidate IDs and their reasons in the chat as unbenchmarked options. A catalog failure leaves availability unknown. Continue the requested review using the available, permitted route.

Use the host's model list and select the level before starting the reviewer. On a Codex host, run the bundled resolver with the chosen level and available model IDs. For example:

```sh
python "<skill-dir>/scripts/select_review_model.py" --level balanced --available gpt-6.2-sol gpt-6-luna
```

Pass explicit model and effort requests as `--model` and `--effort`. Supply only model IDs the controller may dispatch under the applicable project profile and host permissions. Verify that the selected model supports that effort. If an explicit selection cannot run, report that constraint to the caller. On a host without model selection, disclose the actual model and effort when known. The resolver only returns a proposed assignment.

Send the selected model and effort through the host's dispatch controls. Include the level, the source of the preference (user or controller), and a short reason in the assignment. A delegated reviewer uses the assigned configuration and returns evidence or a request for reassignment to the controlling session. Only the controlling session may choose a new route. For an inline review on a fixed model, record the effective configuration even if the preferred route differs.

For example, “review this on economy, high effort” fixes the level and the effort. “Review this retry fix” leaves the choice with the controller, which inspects the task and contract before assigning the reviewer. If a delegated finder later needs a cross-file trace, it reports the missing evidence to the controller for a decision.

The [release study and recommendations for every model and effort](https://github.com/ValentinNikolaev/agent-skills/blob/v44.1.0/docs/experiments/compare-skill-models/gpt6-matrix.md) cover three one-file Python review deltas. There is one first answer per cell, and billing data was unavailable. The priority order is a controller policy for comparable work. For a different language, a visual change or a long tool-using review, prefer applicable project evidence and disclose extrapolation.
