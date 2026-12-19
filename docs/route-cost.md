# Offline route cost report

Run `python scripts/route_cost.py path/to/input.json`. The command reads files and
prints JSON; it does not call a model or change release state. Input paths are
relative to the input JSON directory. `skill_dir` identifies a canonical skill
package. `catalogue` defaults to `agents/openai.yaml`; `body` defaults to
`SKILL.md`.

```json
{
  "schema_version": 1,
  "skill_dir": "../agent-plugins/skills/code-review",
  "routes": [{
    "role": "finder", "mode": "standard",
    "route_verified": false,
    "mandatory": ["references/finder-and-verifier.md"],
    "conditional_loaded": [],
    "reads": ["SKILL.md", "references/finder-and-verifier.md"],
    "recovery_reads": []
  }],
  "attempts": []
}
```

Declare each execution mode and role separately. `mandatory` names references
required by that route. `conditional_loaded` names branches actually taken;
an optional reference outside the route has no cost. `reads` records ordinary
observed file reads in order. `recovery_reads` records additional reads after
compaction; do not include the same event in both fields. The report
counts each distinct file once for a role's unique route and reports repeated
read words separately. The execution unique-route total sums role totals,
including shared files because each role receives its own context. Static
links, including cycles, do not imply reads.
The existing `skill_chains.py` report can identify hand-offs to investigate;
it does not establish that a reference was loaded.

The route list is a declared execution contract. Its completeness must be
checked against the skill instructions for the mode and role; the command
cannot infer conditional branches from Markdown links. Set `route_verified:
true` only after that check. The machine report always shows
`declared_route_words`, but `complete_route_words` remains `null` until every
role is verified. Any read outside the declared route is listed in
`undeclared_reads` and prevents verification. The example measures the entry
and finder reference, not every possible standard-review document.

`attempts` accepts run-contract-shaped records with `run_id`, `usage`, `timing`
and `completed`. `usage` holds observed `input_tokens`, `cached_input_tokens`
and `output_tokens`; `timing` holds observed `elapsed_seconds`. All attempts,
including failures, contribute to the numerator, while only `completed: true`
records contribute to cost per completion's denominator. A child record with
`parent_run_id` is omitted from totals when its parent is present and declares
`includes_children: true`. Otherwise the input fails rather than silently
dropping measured child usage. `elapsed_seconds` sums measured attempt durations;
it is elapsed agent time across attempts, not wall-clock span when they overlap.
Missing measurements remain `null`; word counts are never converted to tokens.
Transcript tooling described in [agent-flow.md](agent-flow.md) can provide
observed usage, but turn-level counts need attribution before adding them as
attempt totals.

The synthetic standard finder fixture reproduces the historical 4,200-word
body plus 2,145-word mandatory finder reference, or 6,345 words before
catalogue metadata. This is a fixed comparison baseline, not a claim that the
current body remains exactly 4,200 words. `body_words` excludes YAML
frontmatter, matching the health metric. `body_frontmatter_words` is separate,
and both it and catalogue metadata remain in `declared_route_words` and
observed file reads. `comparable_core_words` is body plus mandatory references,
without metadata. The 53F base revision (`fc98a4f3`) measures 4,200 body words
and 2,145 mandatory finder-reference words, giving a 6,345-word comparable
core. Growth in either required file increases the relevant
total; moving text between required files does not reduce it.
