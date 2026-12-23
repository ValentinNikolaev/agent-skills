# Structured finding contract

For findings and coverage, anchor each observed fact with a short exact substring of supplied source, diff or named before-image, matching artifact and revision. Review instructions supply only criteria unless themselves under review. For verification, controllers recheck cited lines and exact substrings in pinned supplied source with `scripts/check_review_anchors.py`, including fix rechecks. Preserve diff prefixes and whitespace. Give the trace separately. Never quote reconstructed code. Disclose missing numbered source. Report validation checks fields/votes/caps. Check meaning and recall manually. Standard/deep fully read `references/finder-and-verifier.md`. Deep also reads [votes and sweep](deep-review.md). Incomplete required reads mean `INCOMPLETE` despite valid JSON.

Use the CLI/stdin contract in [verify-review-claims.md](verify-review-claims.md); reuse complete trusted numbered evidence only after independent revision/pin and anchor checks. Still inspect source, meaning, coverage and fixes.

Run `python -I "<skill-dir>/scripts/prepare_review_report.py" --input <json-file> --depth standard --max-findings 5` (omit cap for all; `-` reads stdin). For each helper, launch it as `python -I`, or `py -3 -I` when `python` is missing. On Windows the `python3` name can be a Microsoft Store stub that hangs. Helpers are read-only; keep temporary input outside checkout. Without Python, apply contract inline and disclose.

Input requires `verification_mode` (`independent|inline`), `references_read` (actual skill-relative paths; standard/deep require `references/finder-and-verifier.md`, deep also `references/deep-review.md`) and `candidates`. Quick may omit the ledger. Invalid or missing entries exit 2 without a report. Each candidate needs stable `CR-<number>` `id`, `finder`, `file`, positive `line`, `summary`, `failure_scenario`, `priority` (`P0`–`P3`), `category` (`correctness|security|reliability|ui|ux|accessibility|performance|coverage|cleanup|conventions`) and `assessments` (one for quick/standard; one or more for deep). Assessments need `reviewer`, `verdict`, `evidence` (file, positive line, exact nonempty quote). `PLAUSIBLE` needs `confirmation`; `REFUTED` needs `reason`, `refutation` (`contradicting-code|invariant-or-type|guard-in-diff|no-observable-effect`). Conventions need `rule.file`, exact `rule.quote` and violating-code location. Missing rule quotes are unsupported-policy rejections, not safe-behavior proof.

Deduplicate mechanisms first. All-refuted candidates go in `refuted`, unsupported conventions in `rejected`; neither consumes the cap. The helper sorts per `SKILL.md` and returns displayed `findings`, `cut_count`, `omitted_ids`, `retained_count` and `has_blocker` from *all* P0/P1 findings. The merge verdict also needs coverage and limits. Render questions and `further_findings_by_category` despite a cap.

## Convention and contract evidence

An unread named rule [stops the round](project-review-assets.md#stop-when-rules-cannot-be-read). Record `{"path":"rules/server.md","unresolved":"gitlink object unavailable locally"}`. The helper rejects it as `INCOMPLETE` unless `rules_waiver` quotes an explicit caller decision; a waiver keeps the limit and bars `APPROVE`. `references_read` accepts rule-source objects with `path`, `source`, `revision`, `rule_ids`, plus applicable pin, pointer and freshness data. Freeze the applicable inventory before discovery. Every report has `convention_coverage` (empty if no rules); each row has `path`, `id`, `status` (`applied (findings)|applied (none)|not checked`), CR IDs for findings, and reason for not checked. A cross-extension rule also lists checked `extensions`. Missing/extra/duplicate rows fail even at cap zero; material unchecked IDs affect verdict.

For wire changes include `contract_fields` per new field: `field`, `consumer` (`used|unused|unknown`), `consumer_evidence`, `external_fact` (`confirmed|assumed|none`), and `fact_evidence` for confirmation. Link unused fields to a finding or author question. Unknown consumers and assumed premises need Questions regardless of cap. A documented reservation can supply intended use and evidence.

## Static-only evidence

When execution is prohibited, include these blocks even in compact output and findings file: **Checked by reading** (cited lines/path or assertion); **Taken from author or CI evidence (not rerun)** (path/URL, exact SHA, source status, structural check and provenance limit; running CI is in progress); **Not run and why** (checks and restriction). Never claim an author's pass or mutant kill as your execution.

## Delta-small

For `--depth delta-small`, read [delta-small.md](delta-small.md), ledger it, and supply `delta` with pinned `base`/`head`, integer `logic_lines` (0–60), and nonempty `closures`, `accessibility`, `permissions`, `mutants` notes with IDs/revision evidence or limits. Say when no prior finding/mutant exists. Rule coverage may be empty. Every candidate has `delta_check` (`closure|accessibility|permissions|mutant|extra`). Select up to three verified extra P3s before any cap; incidental P0–P2 receives its actual priority. Count omitted extras and derive verdict before display.

## Findings file

`findings_file=PATH` writes uncapped report once, with all retained findings, P0–P3 counts, scope, revision, evidence, coverage, limits and verdict. Create parents without altering unrelated files; report write failures. Return only path, severity counts and one line per retained ID with priority, category, location and scenario, including P2/P3 UI/UX/accessibility. Caps and compact requests never truncate it. `has_blocker=false` does not mean no findings. A spec-prescribed UI defect stays in Findings with `Origin: spec-driven defect`, section/excerpt and code location.

## Host rendering

For requested `ReportFindings`, map displayed file, line, summary, scenario, category and verdict to the *actual* schema, with CR ID in metadata or summary and `short_summary` at most 60 characters. Host output does not replace coverage, ID mapping or verdict. After authorised fixes re-verify and report each ID with the supported outcome; never infer a fix from a claim. If the tool/field/outcome is absent, use text and report that limit.
