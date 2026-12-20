# Structured finding contract

For findings and coverage, verify each short quoted anchor is an exact substring of the supplied source, diff or named before-image; preserve diff prefixes and whitespace. Give the trace separately, never as reconstructed code presented as a direct quote. The helper validates fields, votes and display caps, but cannot prove quote fidelity, meaning or recall. Standard/deep must fully read `references/finder-and-verifier.md`; deep also reads [its vote and sweep procedure](deep-review.md). Unread or truncated required guidance is `INCOMPLETE` even if JSON passes.

Run `python -I "<skill-dir>/scripts/prepare_review_report.py" --input <json-file> --depth standard --max-findings 5` (omit cap for all findings; `-` reads stdin). For each helper, launch it as `python -I`, or `py -3 -I` when `python` is missing. On Windows the `python3` name can be a Microsoft Store stub that hangs. Helpers are read-only; keep temporary input outside checkout. If Python is unavailable, apply this contract inline and disclose it.

Input has `verification_mode` (`independent|inline`), `references_read` (actual skill-relative paths; standard/deep require `references/finder-and-verifier.md`, and deep requires `references/deep-review.md`) and `candidates`. Quick may omit the ledger. Malformed or missing required entries exit 2 without a report. An assessed candidate has a stable `CR-<number>` `id`, `finder`, `file`, positive `line`, `summary`, `failure_scenario`, `priority` (`P0`–`P3`), `category` (`correctness|security|reliability|ui|ux|accessibility|performance|coverage|cleanup|conventions`), and `assessments`. Quick/standard have one assessment, deep one or more. Each assessment has `reviewer`, `verdict` and `evidence` with file, positive line and exact nonempty quote. `PLAUSIBLE` needs `confirmation`; `REFUTED` needs `reason` and `refutation` (`contradicting-code|invariant-or-type|guard-in-diff|no-observable-effect`). A conventions candidate also needs `rule.file` and exact `rule.quote`; its location is the violating code. Missing rule quotes remain unsupported-policy rejections, not proof of safe behavior.

Deduplicate mechanisms first. All-refuted candidates remain in `refuted`; unsupported conventions in `rejected`; neither consumes the cap. The helper sorts findings per `SKILL.md` and returns displayed `findings`, `cut_count`, `omitted_ids`, `retained_count` and `has_blocker` from *all* P0/P1 findings. It cannot decide the merge verdict, which also depends on coverage and limits. Render questions and `further_findings_by_category` even under a cap.

## Convention and contract evidence

An unread named rule [stops the round](project-review-assets.md#stop-when-rules-cannot-be-read). Record `{"path":"rules/server.md","unresolved":"gitlink object unavailable locally"}`. The helper rejects it as `INCOMPLETE` unless `rules_waiver` quotes an explicit caller decision; a waiver keeps the limit and bars `APPROVE`. `references_read` accepts rule-source objects with `path`, `source`, `revision`, `rule_ids`, plus applicable pin, pointer and freshness data. Freeze the applicable inventory before discovery. Every report has `convention_coverage` (empty if no rules); each row has `path`, `id`, `status` (`applied (findings)|applied (none)|not checked`), CR IDs for findings, and reason for not checked. A cross-extension rule also lists checked `extensions`. Missing/extra/duplicate rows fail even at cap zero; material unchecked IDs affect verdict.

For wire changes include `contract_fields` per new field: `field`, `consumer` (`used|unused|unknown`), `consumer_evidence`, `external_fact` (`confirmed|assumed|none`), and `fact_evidence` for confirmation. Link unused fields to a finding or author question. Unknown consumers and assumed premises need Questions regardless of cap. A documented reservation can supply intended use and evidence.

## Static-only evidence

When execution is prohibited, include these blocks even in compact output and findings file: **Checked by reading** (cited lines/path or assertion); **Taken from author or CI evidence (not rerun)** (path/URL, exact SHA, source status, structural check and provenance limit; running CI is in progress); **Not run and why** (checks and restriction). Never claim an author's pass or mutant kill as your execution.

## Delta-small

For `--depth delta-small`, read [delta-small.md](delta-small.md), ledger it, and supply `delta` with pinned `base`/`head`, integer `logic_lines` (0–60), and nonempty `closures`, `accessibility`, `permissions`, `mutants` notes with IDs/revision evidence or limits. Say when no prior finding/mutant exists. Rule coverage may be empty. Every candidate has `delta_check` (`closure|accessibility|permissions|mutant|extra`). Select up to three verified extra P3s before any cap; incidental P0–P2 receives its actual priority. Count omitted extras and derive verdict before display.

## Findings file

For `findings_file=PATH`, write the uncapped report once, with all retained findings, P0–P3 counts, scope, revision, evidence, coverage, limits and verdict. Create the parent directory if necessary without altering unrelated files; do not claim success if write fails. Return only path, severity counts and one line per retained ID with priority, category, location and scenario, including P2/P3 UI/UX/accessibility. A cap or compact request never truncates the artifact. `has_blocker=false` does not mean no findings. A spec-prescribed UI defect stays in Findings with `Origin: spec-driven defect`, section/excerpt and code location.

## Host rendering

For requested `ReportFindings`, map displayed file, line, summary, scenario, category and verdict to the *actual* schema, with CR ID in metadata or summary and `short_summary` at most 60 characters. Host output does not replace coverage, ID mapping or verdict. After authorised fixes re-verify and report each ID with the supported outcome; never infer a fix from a claim. If the tool/field/outcome is absent, use text and report that limit.
