# Selecting a review model before dispatch

The controller selects every assignment. Honour explicit user model, effort or preference; for missing settings use this measured guide within available host models and project constraints. Depth and output format are independent.

| Preference | Default | Evidence and use |
|---|---|---|
| `economy` | `gpt-6.1-terra`, medium | Bounded recheck or turnaround. Three published cases took 94 seconds; outage recovery states were implicit. |
| `balanced` | `gpt-6.1-sol`, medium | Ordinary review across unaffected branches. It traced opening/watch states with less time/input than 6.2 Sol medium. |
| `thorough` | `gpt-6-astra`, high | Bounded final retry review; clean case traced outage, recovery and revocation. |

Without GPT-6.x, the resolver uses GPT-5.6. In three published cases Sol medium traced complete states in 200 seconds, Terra high in 252, while Luna omitted outage paths. GPT-6.x remains preferred by default. These are one-file Python results, one first answer per cell, without billing data; disclose extrapolation to other languages, visuals and long tool reviews. See the [release study](https://github.com/ValentinNikolaev/agent-skills/blob/v44.1.0/docs/experiments/compare-skill-models/gpt6-matrix.md).

At the first Codex review dispatch, run `python -I "<skill-dir>/scripts/select_review_model.py" --check-catalog`. Reuse it for this controller session unless asked to refresh. Surface previously unannounced model IDs as unbenchmarked. If it fails, availability is unknown; continue via a permitted route.

List host models, choose level, then run the bundled resolver with available dispatchable IDs, e.g. `python -I "<skill-dir>/scripts/select_review_model.py" --level balanced --available gpt-6.2-sol gpt-6-luna`. Pass explicit choices as `--model`/`--effort`, verify effort support, and report when an explicit choice cannot run. On hosts without selection disclose actual model/effort when known. The resolver proposes; only the controller decides and sends the model/effort through dispatch controls. Include level, preference source (user/controller) and reason in the brief. The reviewer follows it or requests reassignment; only the controller reroutes. For fixed-model inline review record effective configuration.