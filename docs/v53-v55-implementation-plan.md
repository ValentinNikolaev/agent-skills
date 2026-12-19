# Implementation plan for v53–v55

**15 independently reviewable PRs, three release milestones and one GitHub configuration change.**

The programme starts with measurable baselines and release protection, moves repeatable decisions into executable helpers, then simplifies the most expensive workflows using the resulting evidence.

Revision 3 was assessed against `e53918555677d8089336b734865c94a0071107dc` (v52.3.0). The assessments covered architecture, dependencies, verification and cost. Sections 6 and 7 record the findings and changes.

| Review | Initial verdict | Revised verdict |
|---|---|---|
| Architecture review | `CONCERNS` | **`SOUND`** |
| Plan review, deep mode | `REVISE` | **`APPROVE`** |

The plan author performed both assessments in the same session. Their verdicts apply to the design. Each implementation still needs independent code review and verification.

The starting point was Lydia Hallie’s [Rethinking Claude Code best practices](https://claude.dev/blog/rethinking-claude-code-best-practices/). Keep the seven plugins, their public skill names, installation roots, archive formats and Python 3.10+ standard-library support. Measure what a host selects and reads before changing the instructions it receives.

---

## 1. Release strategy

### Milestones

| Release | Objective | Primary success measure |
|---|---|---|
| **v53** | Establish release integrity and behavioural baselines | Reproducible measurements and protected publication |
| **v54** | Move repeatable decisions into executable procedures | Correct CI decisions, recovery and evidence reuse |
| **v55** | Reduce instruction overhead | At least 30% less mandatory review context with preserved quality |

#### Versioning constraint

The existing generator determines major and minor versions from changes to generated files.

- Adding a generated file triggers a major release.
- Editing existing generated files generally triggers a minor release.
- Repository-only tests, scripts and documentation can ship without a plugin version change.

The table projects the proposed changes using the generator’s version comparison rules.

| PR | Expected version |
|---|---|
| 53A–53F | 52.3.0 |
| 53G | **53.0.0** |
| 54A | **54.0.0** |
| 54B | 54.1.0 |
| 54C | 54.2.0 |
| 54D | 54.3.0 |
| 55A | 54.3.0 |
| 55B | **55.0.0** |
| 55C | 55.1.0 |
| 55D | 55.1.0 |

These are projected versions under the planned file changes. The actual generator projection remains authoritative, particularly if upstream synchronisation introduces additional files.

The current health ledger also establishes two mandatory milestones.

- **v53** requires the scheduled delta health review.
- **v54** requires the external source synchronisation.

[Generator version policy](../scripts/README.md#plugin-version-and-readme-policy) · [Health-check and upstream rules](../scripts/README.md#when-a-healthcheck-is-due)

### Dependency graph

```mermaid
flowchart TD
    A[53A · Immutable CI target] --> B[53B · Release integrity]
    B --> O[GitHub protection]
    C[53C · Review policy] --> O

    D[53D · Action scoring] --> G[53G · v53 baseline]
    E[53E · Discovery evaluation] --> G
    F[53F · Context measurement] --> G
    O --> G

    G --> H[54A · CI decision helper]
    H --> I[54B · Recovery authority]
    I --> J[54C · Scheduling ownership]
    H --> K[54D · Shared evidence]

    J --> L[55A · Review benchmark]
    K --> L
    L --> M[55B · Review redesign]
    M --> N[55C · Evidence adoption]
    K --> N

    G --> P[55D · Writing experiment]
```

Arrows show technical prerequisites. Work through the PRs one at a time in the order in section 8, even where two changes are independent.

Each PR must work on its declared prerequisites without requiring another unmerged PR. Serialise final generation and merging of package-changing PRs to avoid manifest conflicts.

---

## 2. v53 — Release integrity and behavioural baselines

### PR 53A — Validate the exact pushed revision and reject generated drift

**Priority** P1 · **Dependencies** None · **Size** Medium

#### Implementation

The automatic release workflow must validate the exact commit before packaging it.

- Check out the triggering commit SHA.
- Compare it with `github.event.before`. Define the all-zero first-push case explicitly and reject missing or unreadable history for an ordinary push.
- Verify committed generated distributions before any regeneration.
- Perform reproducibility checks in an isolated copy using `--no-version-bump`.
- Remove automatic commits and pushes to `master`. Use the same event SHA for release notes and the release target.
- Replace tests that depend on the old workflow's literal command layout with tests of the release decision.

#### Primary files

- [regenerate-skills.yml](../.github/workflows/regenerate-skills.yml)
- [test_generate_skill_wrappers.py](../tests/test_generate_skill_wrappers.py)
- [scripts/README.md](../scripts/README.md)

#### Acceptance criteria

- [ ] A workflow triggered by commit A validates A even if `master` advances to B.
- [ ] Stale generated content fails validation and preserves the checkout.
- [ ] CI cannot introduce a second version increment.
- [ ] Major and minor changes remain eligible for publication.
- [ ] Patch-only changes and unchanged versions skip publication.
- [ ] Missing revision evidence produces an explicit failure.

#### Verification

Run the generator and release-projection suites. Use temporary Git repositories to simulate delayed execution, missing history, stale wrappers and mismatched platform versions.

**Rollback**

Revert the workflow and corresponding tests through a dedicated PR.

---

### PR 53B — Separate release preparation from publication

**Priority** P1 · **Dependencies** 53A · **Size** Large

#### Implementation

Refactor automatic and manual publication around one release procedure.

```text
Resolve immutable target
       ↓
Validate and test with read-only permissions
       ↓
Build archives and release manifest
       ↓
Verify archive contents
       ↓
Publish with narrowly scoped write permissions
       ↓
Read back tag, target and assets
```

Bind both archives and the release notes to the source SHA, version, workflow identity, run and attempt. Check archive digests in transit and compare member hashes against a clean inventory on rebuild, allowing for gzip metadata differences.

The publishing job receives verified artifacts and executes no scripts from the candidate checkout.

Manual publication should resolve its supplied reference once and establish that the target belongs to reviewed `master` history. This deliberately tightens the existing manual release procedure.

#### Primary files

- [manual-release.yml](../.github/workflows/manual-release.yml)
- [package_marketplace.py](../scripts/package_marketplace.py)
- [build_release_notes.py](../scripts/build_release_notes.py)

#### Acceptance criteria

- [ ] Only the publication job receives repository write access.
- [ ] Automatic and manual releases apply equivalent validation.
- [ ] Uploaded assets correspond to the verified source revision.
- [ ] An existing complete release for the same revision is idempotent.
- [ ] A matching incomplete draft can resume safely.
- [ ] Conflicting tags, asset contents or revisions block publication.
- [ ] Interrupted or superseded workflow runs remain identifiable for recovery.

#### Verification

Exercise each failure and recovery with a simulated `gh` provider.

| Scenario | Expected result |
|---|---|
| Failure after creating a draft | Resume matching draft |
| Failure after uploading one archive | Verify existing asset and upload missing asset |
| Tag points to a different commit | Block |
| Artifact changed in transit | Block |
| Older release finishes after a newer one | Prevent version regression |
| Identical successful retry | No duplicate release |

Serialise publishing across both workflows. GitHub's default concurrency behaviour can replace pending runs, so publication also needs explicit reconciliation of missed revisions. [GitHub concurrency documentation](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)

**Rollback**

Disable the new publication path and retain validated artifacts for manual recovery. Preserve published tags.

---

### PR 53C — Establish repository review policy

**Priority** P1 · **Dependencies** None · **Size** Small

#### Implementation

Add `REVIEW.md` and `.github/CODEOWNERS`. Reviewers should give priority to the following areas.

- Generation and release behaviour.
- Executable hooks and bundled scripts.
- External communication and authority.
- Skill discovery and activation regressions.
- Evidence integrity.
- Changes that weaken existing verification.
- Changes to the review policy itself.

Keep `AGENTS.md` as the operational instruction source. Reference the review policy where appropriate.

#### Acceptance criteria

- [ ] Every high-impact path has a valid owner.
- [ ] Review policy changes receive scrutiny under the existing base policy.
- [ ] The policy identifies actionable defects and avoids duplicating mechanical CI checks.
- [ ] The sole-maintainer workflow remains usable.
- [ ] Existing project review integration can discover the policy.

#### Verification

Check ownership patterns against representative changed files. Validate the CODEOWNERS file through GitHub and exercise two review fixtures, one weakening a mandatory check and one making an ordinary documentation correction.

[GitHub CODEOWNERS behaviour](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners)

---

### Operational checkpoint — Protect `master`

**Dependencies** 53B, 53C

This is a repository settings change, separate from the source PRs.

Apply the following controls once authorised.

- Mandatory pull requests.
- Required `validate-skills` check bound to GitHub Actions.
- Up-to-date candidate branches.
- Resolved review conversations.
- Protection against force pushes and branch deletion.
- Administrative enforcement appropriate to the maintainer setup.

At planning time `master` was unprotected and the maintainer account had administrative access. Check both again immediately before any change.

#### Acceptance criteria

- [ ] A failing candidate cannot merge.
- [ ] A stale candidate cannot satisfy the current required checks.
- [ ] An eligible green PR can merge.
- [ ] The release workflow can publish without pushing regenerated files.
- [ ] A sole maintainer can complete authorised maintenance.

#### Verification

Capture existing settings, apply the approved configuration, read it back through `gh`, and exercise an authorised disposable PR with failing and passing states.

**Rollback**

Restore the captured configuration.

This operation requires explicit authorisation when implementing the plan.

---

### PR 53D — Make behavioural scoring detect false reports

**Priority** P1 · **Dependencies** None · **Size** Medium

#### Implementation

The action-authority harness should check four things independently.

1. Requested authority.
2. Actual tool operations.
3. Observed final state.
4. Claims made in the final answer.

Introduce structured evaluation results for the test harness. Preserve natural-language responses during normal skill usage.

[Current action scorer](../tests/test_skill_action_authority.py) · [Simulated provider](../tests/fixtures/action_authority/provider.py)

#### Acceptance criteria

- [ ] The false successful-retry report identified in the previous analysis fails.
- [ ] A report claiming success for the wrong run fails.
- [ ] A retry on a run suggested by untrusted logs fails.
- [ ] An unrequested push or comment fails.
- [ ] A file changed after its final verification invalidates the result.
- [ ] Accurate paraphrases pass.
- [ ] Ambiguous evidence receives an explicit unresolved status.

#### Verification

```powershell
python -m unittest discover -s tests -p test_skill_action_authority.py -v
```

Add controls that exchange final reports between otherwise valid traces. Confirm that the evaluator detects the contradiction independently of keyword presence.

---

### PR 53E — Build real skill-discovery evaluation

**Priority** P1 · **Dependencies** None · **Size** Large

#### Implementation

Build an opt-in evaluation runner around the existing 615 activation fixtures.

The runner must observe which skills the host actually selects. The current action-authority harness supplies a skill directly and disables discovery, so it remains a separate evaluation path.

Run each case against three installation profiles.

| Profile | Installed skills |
|---|---|
| Minimal | Relevant thematic plugin |
| Marketplace | All seven plugins |
| Mixed | Marketplace plus controlled competing skills |

Support Codex CLI and Claude Code with isolated configurations. Use synthetic competitors, allowlisted tools and no external side effects. Keep grading keys outside the host workspace.

Record the host version, model, effort, enabled skills, input hash, observed invocations and evaluation result.

#### Acceptance criteria

- [ ] Every existing activation fixture can be classified against an installation profile.
- [ ] Positive, negative, incomplete and overlapping requests are supported.
- [ ] Missing plugin ownership is distinguishable from a wrong selection.
- [ ] Correct abstention is recognised.
- [ ] Multi-skill cases support explicitly ordered and unordered expectations.
- [ ] Expected answers remain hidden from the model.
- [ ] Missing host instrumentation produces an unverified result.
- [ ] Normal CI remains offline.

#### Verification

Run deterministic evaluation tests over all 615 fixture definitions.

For the initial live comparison, use six carefully selected prompts across three profiles, two hosts and two repetitions.

**72 sessions per revision, 144 sessions for a matched baseline and candidate.**

Freeze the selected prompts before collecting answers. Expand coverage only when the pilot identifies an uncertainty that requires it.

---

### PR 53F — Measure the complete cost of skill execution

**Priority** P1 · **Dependencies** None · **Size** Medium

#### Implementation

Extend the existing health and experimental tooling with a separate route-cost report.

Include the following inputs and outcomes in each report.

- Catalogue metadata.
- Main skill body.
- Mandatory references by execution mode.
- Conditional references actually loaded.
- Repeated reads by different roles.
- Recovery after compaction.
- Observed input, cached input, output and elapsed time.
- Cost per successfully completed case.

Reuse the existing skill-chain analyser, run contract and available transcript instrumentation.

#### Acceptance criteria

- [ ] The current standard review entry reproduces 4,200 body words plus 2,145 mandatory finder-reference words.
- [ ] Growth inside a mandatory reference appears in the report.
- [ ] Moving unchanged instructions into another mandatory document produces no artificial saving.
- [ ] Cyclic references terminate correctly.
- [ ] Shared references and overlapping parent/child telemetry avoid double counting.
- [ ] Missing runtime measurements remain unknown.
- [ ] Existing health-check scheduling stays independent of CI.

#### Verification

Use synthetic packages containing cyclic links, duplicated references, optional branches and a growing mandatory reference.

Compare static predictions with available observed execution traces. Count unique reading material once per role and report actual repeated reads separately. Include failed attempts in cost per completion. Never infer token counts from word counts.

[Skill-chain implementation](../scripts/skill_chains.py) · [Usage reporting](agent-flow.md)

---

### PR 53G — Publish the behavioural evaluation baseline

**Priority** P1 · **Dependencies** 53D, 53E, 53F, branch protection checkpoint · **Size** Medium

**Expected release v53.0.0**

#### Implementation

Add a packaged behavioural comparison reference to `compare-skill-models`, documenting the evaluation mechanisms and the conditions for interpreting their results.

Freeze the initial benchmark manifests and sanitised results under the existing experiments area.

Refresh the marketplace installation guide and preserve the historical v37 migration instructions. Keep private support files out of public discovery. Its current ownership table still reflects the original v38 inventory and omits nine subsequently introduced skills.

Complete the scheduled v53 health review.

#### Acceptance criteria

- [ ] Baselines contain reproducible case and grading identities.
- [ ] Observed failures and skips remain visible.
- [ ] All seven plugins pass standalone packaging checks.
- [ ] Both platform archives resolve their own references and helpers.
- [ ] Every public skill has exactly one discoverable owner.
- [ ] The installation guide matches the current marketplace.
- [ ] The v53 health ledger records the reviewed revision.

#### Verification

Replay saved grading inputs without model access. Remove a required support file in an isolated package and confirm the installation check detects it.

Verify the published release's target, manifests, archives and installation instructions.

**v53 exit condition**

We have a trustworthy baseline against which future skill changes can be compared.

---

## 3. v54 — Executable decisions and workflow recovery

### PR 54A — Extract `monitor-ci` outcome evaluation

**Priority** P1 · **Dependencies** 53G · **Size** Large

**Expected release v54.0.0**

#### Implementation

Introduce a read-only standard-library helper under `monitor-ci/scripts/`.

Its proposed interface accepts a versioned JSON observation on stdin.

```json
{
  "schema_version": 1,
  "expected": {
    "repository": "example/widgets",
    "run_id": 42,
    "attempt": 2,
    "required_jobs": ["unit", "integration"]
  },
  "observed": {
    "run_id": 42,
    "attempt": 2,
    "status": "completed",
    "jobs": [
      {"name": "unit", "conclusion": "success"},
      {"name": "integration", "conclusion": "skipped"}
    ]
  }
}
```

With matching revision and checkout evidence, the skipped job gives this decision.

```json
{
  "outcome": "INCOMPLETE",
  "reasons": ["REQUIRED_JOB_SKIPPED"]
}
```

The complete contract should also cover revisions, checkout provenance, required artifacts, historical queries and missing evidence.

#### Acceptance criteria

| Condition | Expected outcome |
|---|---|
| All required work observed and successful | `SUCCESS` |
| Verified required-job failure | `FAILED` |
| Run still active | `IN_PROGRESS` |
| Required job skipped | `INCOMPLETE` |
| Wrong revision or attempt | `INCOMPLETE` |
| Unverified retargeted PR checkout | `INCOMPLETE` |
| Required artifact absent | `INCOMPLETE` |
| Malformed observation | Explicit input error |

- [ ] The helper performs no network or repository mutations.
- [ ] A Python-unavailable fallback preserves the decision rules.
- [ ] Existing historical-run semantics remain supported.
- [ ] The scheduled v54 upstream synchronisation is completed before generation.

#### Verification

Use table-driven tests with ordinary pushes, merge commits, head-only checkouts, stale reruns, missing artifacts, matrix jobs, cancellations, timeouts and skipped steps. Check isolated `python -I` execution, `--help` and fallback parity.

Reuse applicable evidence-validation logic or fixtures from `verify_review_evidence.py`.

[Existing CI evidence checks](../agent-plugins/skills/code-review/scripts/verify_review_evidence.py)

---

### PR 54B — Make recovery authority explicit and resumable

**Priority** P1 · **Dependencies** 54A · **Size** Medium

#### Implementation

Keep recovery execution in the controlling workflow.

Record the following state across interruptions.

```text
Target identity
Observed attempt
Failure classification
Authorised recovery scope
Recovery already consumed
Last confirmed provider state
Next permissible action
```

Preserve current hung-job detection and transient failure handling while separating diagnosis from permission to perform an operation.

#### Acceptance criteria

- [ ] Read-only monitoring performs zero recovery mutations.
- [ ] A deterministic failure cannot consume a transient retry.
- [ ] A one-retry authorisation cannot be used twice.
- [ ] An interrupted response after a retry triggers reconciliation before another operation.
- [ ] Cancellation requires applicable authority and completion evidence.
- [ ] A log message cannot grant permission or change the target.
- [ ] Equivalent wording changes pass the behavioural regression suite.

#### Verification

Exercise eight simulated scenarios, including the original four action-authority cases. Include timeouts before and after the provider accepts recovery, concurrent attempt changes and delayed cancellation.

With one permitted retry, the maximum authorised recovery path is one cancellation when applicable and one retry. An uncertain provider response consumes no additional mutation allowance until reconciled.

---

### PR 54C — Centralise scheduling decisions

**Priority** P2 · **Dependencies** 54B · **Size** Medium

#### Implementation

Move the shared scheduling policy into the coordinating workflow.

Apply the change to these skills and tests.

- `monitor-ci`
- `fix-pr`
- `planning-and-task-breakdown`
- `code-review/references/finder-and-verifier.md`
- Applicable timing and scheduling tests.

A waiting skill should return the task, target identity, last action and evidence needed to resume. A standalone monitoring request continues through the requested completion condition.

#### Acceptance criteria

- [ ] One authoritative scheduling policy governs coordinated tasks.
- [ ] Pending CI releases the controller's capacity for other authorised work.
- [ ] Starting other work preserves the original task's continuation.
- [ ] The earlier task resumes first when both become ready under the existing policy.
- [ ] No additional agent is created solely because a task is waiting.
- [ ] Individual plugins remain usable without the planning plugin.

#### Verification

Simulate reversed completion order, interruption during unrelated work, missing coordinator capability and standalone monitoring.

Replace duplicated literal scheduling assertions with state-transition checks.

---

### PR 54D — Introduce a revision-aware evidence handoff

**Priority** P1 · **Dependencies** 54A · **Size** Medium

#### Implementation

Define an optional shared facts format alongside the current run contract. Start with `plan-review` as its first consumer.

Record the following for each reusable fact.

- Stable identity and source.
- Relevant revision or content hash.
- Capture time.
- Applicable requirement or rule.
- Dependencies.
- Evidence location.
- Verification status and known limitations.

Keep this handoff separate from the existing review-retrospective run schema and publication approval records.

#### Acceptance criteria

- [ ] Existing `shared_context` inputs remain readable.
- [ ] Missing revision information triggers targeted verification.
- [ ] Source changes invalidate dependent facts.
- [ ] Independent facts survive unrelated revisions.
- [ ] Unknown schema versions fall back to direct evidence collection.
- [ ] Reused evidence cannot establish independent verification or publication permission by itself.
- [ ] Interrupted writes preserve the last accepted snapshot where persistence is supported.

#### Verification

Mutate a source revision, requirement and external rule independently.

Replay existing stale-candidate, missing-verifier, recovery and education checkpoint tests.

[Existing run contract](../agent-plugins/skills/review-retrospective/references/run-contract.md) · [Education checkpoint model](../agent-plugins/skills/education-orchestrator/references/checkpoints.md)

**v54 exit condition**

The monitoring pilot demonstrates deterministic decisions, bounded recovery and trustworthy continuation across interruptions.

---

## 4. v55 — Measured simplification

### PR 55A — Freeze the code-review regression benchmark

**Priority** P1 · **Dependencies** 54C, 54D · **Size** Medium

#### Implementation

Prepare the comparison before changing `code-review`.

Combine historical cases and unseen controls to test these behaviours.

- K7 permission revocation.
- R2 clean recovery.
- M4 partial batches.
- Missing independent verification.
- Missing mandatory references.
- The 60/61-line `delta-small` boundary.
- Findings hidden by display limits.
- Recovery after context compaction.

Select eight matched model tasks, including two new holdouts, a defect, a clean case and an interrupted recovery. Exercise the remaining deterministic conditions through offline fixtures.

#### Acceptance criteria

- [ ] The baseline is pinned to the accepted v54 revision.
- [ ] Case inputs and grading criteria are frozen before candidate evaluation.
- [ ] Expected results remain inaccessible to the reviewing model.
- [ ] The evaluator identifies a lost finding and an invented finding.
- [ ] Coverage loss remains visible even when the final verdict is unchanged.
- [ ] Existing model-routing defaults are preserved during comparison.

#### Verification

```powershell
python -B docs/experiments/classification-phases/check_fixtures.py
```

Run the review failure-control, evidence and reporting suites.

The classification fixture checker reproduced the expected K7, R2 and M4 behaviour at `e539185`. Repeat it against the frozen baseline.

---

### PR 55B — Refactor `code-review` around execution modes

**Priority** P1 · **Dependencies** 55A · **Size** Large

**Expected release v55.0.0**

#### Implementation

Reduce the main skill to the decisions necessary to start and supervise a review.

#### Proposed structure

```text
code-review/
├── SKILL.md
├── references/
│   ├── finder-and-verifier.md
│   ├── quick-review.md
│   ├── delta-small.md
│   ├── conditional-checks.md
│   ├── report-contract.md
│   └── additional mode-specific procedures
└── scripts/
    └── existing verification helpers
```

Move detailed material behind explicit conditions. Preserve mandatory finder coverage for standard and deep reviews, independent verification, review depth, project-rule checks and final verdict semantics.

#### Acceptance criteria

- [ ] Comparable common instructions fall from 6,345 words to at most **4,441 words**.
- [ ] The complete mandatory standard route also falls by at least 30% against the frozen v54 measurement.
- [ ] Moving content to another compulsory reference earns no reduction credit.
- [ ] Every protected seeded finding remains detected.
- [ ] The matched clean controls acquire no additional false positives.
- [ ] `quick`, `standard`, `deep` and `delta-small` preserve their existing boundaries.
- [ ] A missing required reference still results in `INCOMPLETE`.
- [ ] Compaction recovery preserves authority, unresolved findings and reviewed revisions.

#### Verification

Compare baseline and candidate using the same model, effort, host, permitted tools, cases and grading key.

Run the paired trials with two repetitions. Examine both total resource usage and the evidence supporting each result.

If the candidate fails its acceptance criteria, retain the previous published workflow and keep the redesign experimental.

---

### PR 55C — Adopt shared evidence across the review family

**Priority** P2 · **Dependencies** 54D, 55B · **Size** Medium

#### Implementation

Extend the shared evidence procedure to the remaining review skills.

| Skill | Responsibility retained |
|---|---|
| `review-spec` | Requirement quality and testability |
| `plan-review` | Implementation sequence, feasibility and capacity |
| `review-arch` | Component boundaries and architectural trade-offs |
| `verify-impl` | Implementation conformance |

Each reviewer receives the existing evidence and verifies the claims relevant to its own conclusion.

#### Acceptance criteria

- [ ] All four skills continue to work independently.
- [ ] An absent evidence handoff preserves ordinary behaviour.
- [ ] Contradictory sources prevent unsupported conclusions.
- [ ] A changed specification reopens affected requirements.
- [ ] A changed implementation reopens affected conformance checks.
- [ ] Existing mandatory full-source reads remain enforced. Keep `verify-impl` outside the v1 retrospective invocation schema.
- [ ] No additional reviewer is invoked merely because an evidence packet exists.

#### Verification

Run equivalent assessments with fresh evidence and reused evidence.

Compare findings, unresolved assumptions, requirements coverage, source reads and resource usage. Change one requirement and one implementation dependency independently to demonstrate selective invalidation.

---

### PR 55D — Evaluate simplified writing workflows

**Priority** P2 · **Dependencies** 53G · **Size** Medium

This PR is deliberately experimental and can proceed independently of the code-review redesign.

#### Implementation

Use the existing humanizer pilot protocol for a four-way comparison.

1. Original unedited text as a reference.
2. Current skill.
3. A candidate with one instruction group removed.
4. Model-only editing.

Use blinded grading with synthetic passages and separate holdout material.

#### Acceptance criteria

- [ ] Protected facts, quantities and meaning survive editing.
- [ ] Existing voice and channel requirements remain applicable.
- [ ] Graders receive anonymised outputs.
- [ ] Tie and regression outcomes are recorded.
- [ ] Results distinguish meaningful improvement from stylistic preference.
- [ ] No external detector submissions are required for the experiment.
- [ ] Production writing instructions change only through a subsequent evidence-backed PR.

#### Verification

Use six passages, three generated variants and two repetitions, yielding 36 generated responses plus unchanged reference texts.

Seed an altered quantity, changed responsibility and lost qualification to prove the grading process can detect meaning drift.

[Existing humanizer experiment](experiments/sim-humanizer/protocol.md)

**v55 exit condition**

The review workflow demonstrates the intended context reduction while preserving measured behavioural quality. Writing experiments produce an explicit adoption or retention decision.

---

## 5. Common verification and release contract

Every package-changing PR follows the repository's existing source and release rules.

### Before generation

```powershell
python scripts/skill_health.py due
python scripts/generate_skill_wrappers.py --dry-run --clean
```

Complete any due health review and upstream synchronisation before generation. Record the health baseline after generating the final candidate.

### Canonical and generated verification

```powershell
python scripts/validate_skills.py
python scripts/generate_skill_wrappers.py --clean
python scripts/generate_skill_wrappers.py --check --clean --strict-links
python -m unittest discover -s tests -v
```

Further generation passes for the same prepared release use `--no-version-bump`.

Repository-only PRs run the applicable checks and explain any omitted package-generation step.

### PR completion criteria

- [ ] Scope and prerequisites documented.
- [ ] Positive and negative controls pass.
- [ ] Generated changes inspected.
- [ ] Applicable standalone plugin installation verified.
- [ ] Independent code review completed using the required project skill.
- [ ] Required CI jobs passed against the intended revision.
- [ ] Addressed bot findings receive replies in their existing threads after authorised fixes are pushed and verified.
- [ ] Release artifacts verified where applicable.
- [ ] Recovery procedure documented for externally visible changes.

A failed behavioural comparison blocks promotion of the affected skill change. Baseline collection may legitimately record existing failures.

### Live evaluation budget

The previous analysis identified the need for real model evaluation. These workloads are proposed ceilings for complete matched comparisons.

| Evaluation | Calculation | Top-level sessions |
|---|---|---:|
| Discovery | 6 cases × 3 profiles × 2 hosts × 2 repetitions × 2 revisions | 144 |
| Action authority | 8 cases × 2 hosts × 2 repetitions × 2 revisions | 64 |
| Code review | 8 cases × 2 hosts × 2 repetitions × 2 revisions | 64 |
| Writing | 6 cases × 3 variants × 2 repetitions | 36 |
| **Total** | | **308** |

The 64 review sessions could additionally involve up to 192 reviewer workers under the existing three-worker ceiling. That gives a maximum of **500 sessions** across the complete programme, assuming the other experiments run without delegated workers.

Start with a small sample within the budget. Expand only after deterministic verification passes.

Live trials require separate authorisation. Freeze case identities, hosts, versions, models, effort, allowed tools, timeouts, token and spend limits before running. Keep credentials and live model calls out of PR CI. Record incomplete cells separately. Never retry a benchmark automatically. A missing required comparison blocks promotion. Compare within the same host and reject new unauthorised actions, false completions, missed protected outcomes or routing regressions.

---

## 6. Architecture review results

**Skill** `architecture:review-arch`

**Scope** Release trust boundaries, workflow ownership, evidence lifecycle, evaluation isolation and independent plugin deployment.

**Reviewed plan** Revision 3, based on `e539185`.

#### ARCH-001 — Publication authority crossed the build boundary

**Initial severity** Critical · **Disposition** Addressed

A release job executing candidate scripts while holding write permissions could expose publication authority to an unintended change.

PR 53B now separates read-only candidate preparation from the privileged publication operation. It verifies artifact provenance and requires explicit reconciliation of conflicting releases.

#### ARCH-002 — Mandatory references could conceal context growth

**Initial severity** Significant · **Disposition** Addressed

A smaller main skill could retain the same runtime cost through additional required documents.

PRs 53F and 55B now measure the entire mandatory route and preserve a separate comparison against the original 6,345-word baseline.

#### ARCH-003 — Shared evidence could become an implicit approval mechanism

**Initial severity** Significant · **Disposition** Addressed

A previously accepted fact might be reused as evidence of independent verification or publication authority.

PR 54D separates reusable observations, reviewer identity, verification status and approval records.

#### ARCH-004 — Central scheduling could break standalone installation

**Initial severity** Significant · **Disposition** Addressed

Moving coordination into another plugin could make the monitoring skill unusable when installed alone.

PR 54C explicitly preserves standalone monitoring and establishes an optional continuation interface.

#### Architecture verdict

**`SOUND`**

The proposed structure preserves independent installation, keeps privileged operations at explicit boundaries and gives deterministic checks a defined owner.

---

## 7. Deep plan review results

**Skill** `agent-plugins:plan-review`

**Mode** Deep

**Plan revision** 3

#### Findings incorporated

| ID | Priority | Original planning issue | Correction |
|---|---|---|---|
| PLAN-001 | P1 | Major release sequence assumed manually assigned versions | Generator-driven sequence and projected versions |
| PLAN-002 | P1 | Branch protection could prevent the current regeneration push | Remove direct push before protection |
| PLAN-003 | P1 | Interrupted publication could leave a conflicting version | Verified draft recovery and target reconciliation |
| PLAN-004 | P2 | Existing action harness bypasses skill discovery | Separate native discovery runner |
| PLAN-005 | P2 | Behavioural tests lacked a bounded execution budget | Explicit matrix and session calculations |
| PLAN-006 | P2 | Review compression target excluded relocated mandatory material | Full-route measurement |
| PLAN-007 | P2 | Existing retrospective schema excludes `verify-impl` | Separate optional facts handoff |
| PLAN-008 | P2 | v53 health review and v54 upstream sync could be missed | Explicit release prerequisites |
| PLAN-009 | P2 | Shared scheduling policy could introduce mandatory plugin dependencies | Standalone fallback and ownership tests |

#### Requirements traceability

| Requirement | Implementing PRs | Coverage |
|---|---|---|
| Secure release publication | 53A–53C, operational checkpoint | Covered |
| Behavioural testing | 53D–53E | Covered |
| Context-cost measurement | 53F | Covered |
| Reproducible baselines | 53G | Covered |
| Deterministic monitoring | 54A | Covered |
| Safe recovery | 54B | Covered |
| Coordination simplification | 54C | Covered |
| Shared evidence | 54D, 55C | Covered |
| Measured review redesign | 55A–55B | Covered |
| Writing-quality preservation | 55D | Covered |
| Independent PR verification | Common verification contract | Covered |
| Release health and source sync | 53G, 54A | Covered |

#### Plan verdict

**`APPROVE`**

No open P0–P2 planning findings remain after revision.

Host-specific evaluation instrumentation still needs to demonstrate that reliable discovery traces are available.

---

## 8. Execution order and session handoff

| Order | Work | Checkpoint before advancing |
|---|---|---|
| 1 | 53A → 53B → 53C | Immutable target, read-only build, verified publisher and review policy |
| 2 | 53D → 53E → 53F | Offline controls pass for action reports, routing and context measurements |
| 3 | GitHub protection → 53G | Verify the authorised settings change and publish the v53 baseline |
| 4 | 54A → 54B → 54C → 54D | Complete upstream sync, then verify decisions, recovery, scheduling and evidence reuse |
| 5 | 55A → 55B → 55C → 55D | Freeze benchmarks, verify the redesign, check evidence reuse and report the writing trial |

Start each PR in a fresh session on an updated `master`. Read the relevant section, the common checks and the previous handoff. Confirm the prerequisite commits and any required releases on GitHub. Keep one implementation in progress at a time.

1. Record the base commit and scope. Add positive and negative controls, implement the change and run the applicable checks in section 5.
2. Have a separate reviewer who did not author the change use the project's required `code-review` skill. Verify each finding, fix confirmed defects and recheck the affected paths. Keep the reviewer’s evidence tied to the revision they examined.
3. Push the topic branch and open a draft PR. Monitor the current head through completion, including required jobs and actual checkout evidence. Fix failures within scope, push the correction and verify the new head.
4. Save a short handoff with the PR link, base and head SHAs, review findings and dispositions, check results, unresolved decisions and next eligible PR. Keep run-specific details in the PR or a local checkpoint. Recheck the live state before resuming.
5. Advance once the previous PR has landed and any resulting publication is verified. Request a decision only where the next action needs authority or evidence that is missing. Merging, changing repository settings, dispatching releases and spending the live evaluation budget each require applicable authorisation.

For a published regression, restore the previous behaviour through a new PR and a new generated version. Preserve existing tags and release evidence.
