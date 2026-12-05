# Regression cases

A regression case keeps one defect a review missed, so a changed skill can be tested against it later. Keep cases in a folder the user names, one Markdown file per case, named `<id>.md`. Start from `regression_cases.py new`, then fill every field with evidence. Resolve `<skill-dir>` to the directory containing `SKILL.md` and run:

```text
python -I "<skill-dir>/scripts/regression_cases.py" new <folder> <case-id> --title "<one line>"
python -I "<skill-dir>/scripts/regression_cases.py" validate <file-or-folder>
python -I "<skill-dir>/scripts/regression_cases.py" list <folder>
python -I "<skill-dir>/scripts/regression_cases.py" export <file> --out <path>
```

## Format

The first line is `# <id>: <title>`. Each field after it is one line, either `Field: value` or `- Field: value`. Put code that needs several lines in a file next to the case and name that file in the field (for example `Control: fixtures/<id>-control.py`):

| Field | Content |
|---|---|
| Visibility | `private` or `public`. Start private. |
| Source | The repository, change and the revisions of the reviewed diff, enough to reproduce it. A public case names an anonymised fixture or diff stored beside the case instead. |
| Found by | Who or what found the defect (a person, a verifier, a later review). Optional. |
| Missed by | The skill, its version and the rounds that did not report it. |
| Acceptance | What a changed skill must do on the original diff, and what it must leave silent. |
| Rule | The rule or check that applies. |
| Location | File and line of the defect. |
| Expected finding | What a correct review reports and why it matters. |
| Violating fragment | The exact text or code. Optional. |
| Control | The corrected version that must stay silent. A case without a control cannot show a false positive. |
| Cause | Why the existing rule did not fire: no rule, rule not applied, rule applied to the wrong input. |
| Skill prompt | The instruction that would have caught it, ready to review. |

## Visibility

A private case may name companies, people, repositories and tickets. It stays in the owner's storage and never goes into a skill, a commit of a public repository or a prompt for an outside service.

A public case has none of that. Rewrite it by hand from the facts, keeping the code shape and removing names, then set `Visibility: public`. `validate` rejects a public case with an email address, a local or network path, a secret-like token (GitHub, AWS and JWT shapes among them), and with any term in the file named by the environment variable `REGRESSION_CASES_DENYLIST` (one term per line). `export` copies a valid public case under its own file name and refuses a private case or an existing target. Neither command rewrites text, so a clean scan is not proof that nothing identifying remains. Read a public case once more before sharing it.

## Use

For an iterative replay over many cases use `review-replay`. For one change, replay a case by giving the changed skill the `Source` diff without the case file, and check that it reports the `Expected finding` and stays silent on the `Control`. Keep the case file away from the evaluating agent. A skill change is justified only when the case fails before the change and passes after it, and an earlier passing case still passes.
