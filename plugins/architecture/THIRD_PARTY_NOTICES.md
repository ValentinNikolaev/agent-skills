# Third-party notices

Except where noted below, original content in this repository is distributed
under the [MIT License](LICENSE). Third-party material remains subject to its
respective terms; the repository license does not relicense that material.

## December 2026 source updates

The `code-review` reference `dispatch-and-test-evidence.md` adapts selected shared-dispatch checks from [akkie76/code-review-skills](https://github.com/akkie76/code-review-skills/blob/ca7b11c91906c60cc8aed611d5acb191d0335723/dist/codex/evidence-code-review/SKILL.md), test evidence comparisons from [hyhmrright/brooks-lint](https://github.com/hyhmrright/brooks-lint/blob/481808f7551a8975215dc1b1622e8a5ebde7c7a2/skills/brooks-test/test-guide.md), and compound decision and outbound assertion guidance from [amElnagdy/guard-skills](https://github.com/amElnagdy/guard-skills/blob/95a54f2e366aafa0c2fd5fb7ee7e9c18e6779bee/skills/test-guard/SKILL.md). The authors are akkie76 (2026), hyhmrright (2025), and Ahmed Nagdy (2026). All three works use MIT. The package retains their notices in `LICENSE.akkie76-code-review-skills`, `LICENSE.brooks-lint`, and `LICENSE.guard-skills`. The adaptation uses new examples, conditional checks and the local review contract.

- `api-and-interface-design` and `test-driven-development` adapt the keyed retry and crash/rollback examples from [Addy Osmani's API design](https://github.com/addyosmani/agent-skills/blob/e997ac5b9a74eab332d5e9793bb38a38c8cfdd74/skills/api-and-interface-design/SKILL.md) and [TDD guidance](https://github.com/addyosmani/agent-skills/blob/e997ac5b9a74eab332d5e9793bb38a38c8cfdd74/skills/test-driven-development/SKILL.md). Both retain `LICENSE.addyosmani-agent-skills` (MIT).
- `fastapi-development` and the FastAPI reference in `code-review` adapt generated-client and request-size checks from the [official FastAPI skill](https://github.com/fastapi/fastapi/blob/44e5d86b663b7e94b25575f3acf64ea991aee913/fastapi/.agents/skills/fastapi/SKILL.md), under the bundled `LICENSE.fastapi` (MIT).
- `console-ux-design` adapts configuration persistence checks from [spf13's Viper reference](https://github.com/spf13/go-skills/blob/383c2f8916313b7f1260a6d15d92a468e4ecc89e/cobra-viper/references/viper-config.md), under the bundled `LICENSE.spf13-go-skills` (MIT).
- `php-modernization` rewrites the consumer compatibility check from [Netresearch's public API inventory](https://github.com/netresearch/php-modernization-skill/blob/d0abb6c66fdf00768ddbdec22a11387b207101f4/skills/php-modernization/references/public-api-inventory.md). The reference retains CC-BY-SA-4.0 and the package includes `LICENSE.netresearch-content` and the updated `NOTICE.netresearch`.

## Pairwise judging and state-space coverage

`review-retrospective` adapts the swapped-order comparisons and judge controls
from the [100x evaluation protocol](https://github.com/DeadInternetStudios/100x-engineer-skill/blob/a5086df66c5512692f492d40d4de49efeea2f729/evals/PROTOCOL.md).
`prove-checks` adapts the coverage distinctions in its
[property-checking guide](https://github.com/DeadInternetStudios/100x-engineer-skill/blob/a5086df66c5512692f492d40d4de49efeea2f729/skills/100x/references/properties.md).
Both packages retain the upstream MIT terms in `LICENSE.100x-engineer-skill`,
copyright 2026 Dead Internet Studios.

## Editorial interviews, descriptions, and notifications

`editorial-writing` adapts the incident question from `statya/references/intervyu.md`.
`humanizer` adapts the name-removal check from `redaktura/references/otsenki.md` and
the notification-purpose check from `ux-copy/references/uvedomleniya.md`.
These passages are rewritten in English with new examples and scope limits.
Source: [N1arko/redaktura-skills at d1ebaff](https://github.com/N1arko/redaktura-skills/tree/d1ebaff4fb8b97f939826a1cac284c10303be6f1),
copyright 2026 [Людмила Сарычева, Никита Архипов](https://gladlax.ru),
licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Both packages include the upstream terms and attribution in `LICENSE.redaktura-skills`.

## LinkedIn profile and Featured proof workflows

The `linkedin-profile-optimizer` and `linkedin-featured-proof` skills adapt and
substantially rewrite selected profile-section audit and goal-dependent Featured
selection guidance from [sergebulaev/linkedin-skills at commit
`261240ac5c4da8b4465cbd364d14ce52ffed12ce`](https://github.com/sergebulaev/linkedin-skills/tree/261240ac5c4da8b4465cbd364d14ce52ffed12ce/skills/linkedin-profile-optimizer).
Upstream is MIT, copyright 2026 Sergey Bulaev. Its complete license is retained as
`LICENSE.linkedin-skills` in both canonical packages and their generated copies.

The profile skill also adapts and substantially rewrites cross-source consistency,
career-throughline, first-person prose, and public-proof guidance from
[`sickn33/agentic-awesome-skills` at commit
`a3072641b750a1fb2f6ce695a5f984ea3d4c3ec1`](https://github.com/sickn33/agentic-awesome-skills/blob/a3072641b750a1fb2f6ce695a5f984ea3d4c3ec1/skills/linkedin-profile-optimizer/SKILL.md),
the redirect target of the supplied `antigravity-awesome-skills` repository.
The guidance is by WHOISABHISHEKADHIKARI, the author named in the upstream skill.
Upstream licenses its code under MIT and its written content, including this
guidance, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Its
content notice is retained as `LICENSE.agentic-awesome-skills` in that canonical
package and generated copies. Earlier releases named MIT by mistake.

The adaptations remove unsupported algorithm and conversion promises, outdated
limits, mandatory metrics/skill counts, forced pacing, and source-specific tool
dependencies. They add evidence provenance and status checks, optional
job-intelligence integration, current taxonomy verification, explicit scope,
privacy-aware proof selection, and export verification. No upstream scripts,
assets, integrations, or personal candidate records are bundled.

The supplied `cyalcala/linkedin-profile-optimizer-skill` was inspected at
`5d909e74f0767668bd06abfce8ed64658aaa0f91`; no license was found. Its text,
scripts, templates, and assets are not redistributed. The requested capabilities
are independently implemented using the user's requirements and primary platform
sources. The supplied VitaeContext playbook URL returned 404 on 2026-10-15 and
provided no verified material. Attribution does not imply endorsement.

## TypeScript type design, Zod, and focused workflow improvements

The `typescript-type-design` skill adapts and substantially rewrites selected
generic-inference, conditional/mapped-type, discriminated-union, and type-test
topics from Seth Hobson's
[`wshobson/agents` at commit `044b4b21f083948e69ec878a7b07c8d0951a6ffa`](https://github.com/wshobson/agents/tree/044b4b21f083948e69ec878a7b07c8d0951a6ffa/plugins/javascript-typescript/skills/typescript-advanced-types),
specifically `SKILL.md` and `references/details.md`. The adaptation replaces
assertion-based stubs and non-enforcing type-test examples with checked examples;
it does not copy broad developer roles or model settings. The upstream MIT
license, copyright 2024 Seth Hobson, is retained as `LICENSE.wshobson-agents` in
the canonical package and generated distributions.

The `zod` skill adapts and substantially rewrites selected boundary-validation,
schema composition, input/output inference, error, codec, and migration topics
from
[`secondsky/claude-skills` at commit `88378361314f558fb719aec0af9fd898ab36f0b2`](https://github.com/secondsky/claude-skills/tree/88378361314f558fb719aec0af9fd898ab36f0b2/plugins/zod/skills/zod),
including `SKILL.md` and selected references. Examples are rewritten; upstream
installation/configuration templates, performance claims, package manifests, and
unverified API examples are not imported. The upstream MIT license, copyright
2025 Claude Skills Maintainers, is retained as
`LICENSE.secondsky-claude-skills` in the canonical package and generated copies.

The alternative-contract guidance in `api-and-interface-design` and the
observation/anti-tautology guidance in `test-driven-development` adapt and
substantially rewrite selected topics from
[`mattpocock/skills` at commit `49dd158d1076134a641b33efb035946536778336`](https://github.com/mattpocock/skills/tree/49dd158d1076134a641b33efb035946536778336),
specifically `skills/engineering/codebase-design/DESIGN-IT-TWICE.md`,
`skills/engineering/tdd/SKILL.md`, `tests.md`, and `mocking.md`. The local
workflows retain optional delegation, proportional clarification, refactoring,
and evidence-based verification. They do not import hooks or the upstream
review orchestrator. The MIT license, copyright 2026 Matt Pocock, is retained as
`LICENSE.mattpocock-skills` in both canonical skills and their generated copies.

No text or scripts from SpillwaveSolutions/mastering-typescript-skill are
included in these adaptations.

## FastAPI development and review

The `fastapi-development` skill and `code-review/references/review-fastapi.md`
adapt and substantially rewrite the official FastAPI skill and its references at
[commit `0b919816378eaa773df7ce4204414c712c9fdbea`](https://github.com/fastapi/fastapi/tree/0b919816378eaa773df7ce4204414c712c9fdbea/fastapi/.agents/skills/fastapi).
Upstream is MIT, copyright 2018 Sebastián Ramírez. Its complete license is
retained as `LICENSE.fastapi` in both affected canonical packages and generated
copies. Changes add version gates, separate implementation from read-only
review, preserve the chosen stack, distinguish public schemas and resource
lifetimes, and make verification limits explicit. No upstream scripts,
telemetry configuration or installations are bundled. Attribution does not
imply endorsement.

## Python async checks and uv workflow

The `uv-project-workflow` skill and selected queue, semaphore and lifecycle
checks in `code-review/references/review-python.md` adapt and substantially
rewrite [wshobson/agents at commit
`044b4b21f083948e69ec878a7b07c8d0951a6ffa`](https://github.com/wshobson/agents/tree/044b4b21f083948e69ec878a7b07c8d0951a6ffa/plugins/python-development/skills),
specifically `uv-package-manager` and `async-python-patterns` and their references.
Upstream is MIT, copyright 2024 Seth Hobson. Its full license is retained as
`LICENSE.wshobson-agents` in each affected package and generated copies. Changes
correct command roles, separate lock freshness from frozen consumption,
preserve existing package managers, and distinguish cancellation requests,
worker completion, queue bookkeeping and actual resource bounds. Runtime
controls are repository-authored; no upstream scripts, CI, installers or
mandatory tool configuration are bundled.

## Claude API integration

The `claude-api` skill and its references adapt and substantially rewrite
[Anthropic's `skills/claude-api` at commit
`dbd4588f9e1033efb41dad4bef2f7947c8993d44`](https://github.com/anthropics/skills/tree/dbd4588f9e1033efb41dad4bef2f7947c8993d44/skills/claude-api),
including selected Python/TypeScript API/tool-use and live-source guidance.
Upstream material is Apache-2.0. The complete license is retained as
`LICENSE.anthropic-skills`, with an adaptation notice in
`NOTICE.anthropic-skills`, in the canonical and generated packages. Modified
documents identify the adaptation. Changes narrow activation and initial
language coverage, separate API/Tool Runner/Managed Agents/Agent SDK, verify
release-matched bindings, preserve helper versus wire parameter differences,
and replace fixed model/cost mandates with project policy. No upstream
scripts, updater, model/pricing catalog, credentials or managed provisioning
are bundled. No content from the archived, unlicensed xiaolai repository is
redistributed. Attribution does not imply endorsement.

## PHP, Python, and TypeScript review references

The `code-review` references `review-php.md` and `review-python.md`, along with
selected type-safety, async, module, resource-management, and testing checks in
`review-typescript.md`, adapt and substantially rewrite selected topics from
[`awesome-skills/code-review-skill` at commit
`4850184dfd7765ea7b3c5c4e9b6cf8e0815ee7cb`](https://github.com/awesome-skills/code-review-skill/tree/4850184dfd7765ea7b3c5c4e9b6cf8e0815ee7cb),
specifically `reference/php.md`, `reference/python.md`, and
`reference/typescript.md`. The upstream work is distributed under MIT,
copyright 2025 awesome-skills. Its license is retained as
`agent-plugins/skills/code-review/LICENSE.awesome-skills` and in both generated
copies. The adaptation omits the upstream general reviewer, scripts, mandatory
tools, formatter changes, coverage thresholds, and project-wide tool runs.

## Go workflows and conditional references

The Go checks in `code-review`, the `go-security-audit` and `go-benchmark`
skills, and selected conditional Go guidance in `review-arch`,
`code-simplification`, `debugging-and-error-recovery`, `vet-dependency`, and
`console-ux-design` adapt and substantially rewrite selected workflows and
references from Samuel Berthe's
[`samber/cc-skills-golang` at commit
`8e899e20ff0cd4dc524af3993e4c62d8ee8c5717`](https://github.com/samber/cc-skills-golang/tree/8e899e20ff0cd4dc524af3993e4c62d8ee8c5717).
The selected topics include security, benchmarks/performance, concurrency,
context, safety, errors, testing, database access, observability, refactoring,
troubleshooting, dependencies, design patterns, and command-line interfaces.
The upstream MIT license is retained as `LICENSE.samber-cc-skills-golang` in
each affected canonical package and both generated copies. The adaptations
omit automatic delegation, installations, fixes during audit, mandatory
numeric scoring, production access, and external workflow configuration.

The Go checks in `code-review`, the Go specification reference in
`review-spec`, and selected conditional guidance in `api-and-interface-design`,
`deprecation-and-migration`, and `console-ux-design` also adapt and substantially
rewrite Steve Francia's
[`spf13/go-skills` at commit
`9ac6eca43161163bb21621a520a57df50d5ad464`](https://github.com/spf13/go-skills/tree/9ac6eca43161163bb21621a520a57df50d5ad464),
including its Go, specification review, Cobra/Viper, and release-compatibility
guidance. The upstream MIT license is retained as `LICENSE.spf13-go-skills` in
each affected canonical package and generated copies. The adaptations replace
global project-layout preferences and tool mandates with version- and
repository-dependent checks. No material from the unlicensed Teetsh source is
bundled. Attribution does not imply endorsement by upstream maintainers.

## PHP modernization

The `php-modernization` skill body and its
`references/compatibility-and-tools.md` adapt and substantially rewrite
Netresearch DTT GmbH's
[`php-modernization-skill` at commit
`8df68546e8d9fa00e4530e9c26e73adcc3322834`](https://github.com/netresearch/php-modernization-skill/tree/8df68546e8d9fa00e4530e9c26e73adcc3322834),
including its skill definition and selected migration, typing, immutability,
and tooling references. Upstream content is licensed under
[CC-BY-SA-4.0](https://creativecommons.org/licenses/by-sa/4.0/), copyright
2025-2026 Netresearch DTT GmbH at the adapted revisions (upstream later
renamed the holder to Lufox Digital GmbH with unchanged terms). These adapted documents remain under
CC-BY-SA-4.0 rather than the root MIT license. The upstream license notice and
an adaptation notice are retained as `LICENSE.netresearch-content` and
`NOTICE.netresearch` in the canonical skill and generated copies. Changes
include scoped preview/apply, version-dependent framework checks, explicit
execution side effects, and incomplete-verification states. Original UI
metadata remains under the repository MIT license. No upstream scripts,
Composer plugin, installer, or workflows are bundled. Attribution does not
imply endorsement.

## Humanizer

The `humanizer` skill substantially rewrites selected editing guidance from
[`blader/humanizer` at `8c307f367c91bd974002f10f2be2965d642c13df`](https://github.com/blader/humanizer/blob/8c307f367c91bd974002f10f2be2965d642c13df/SKILL.md),
[`Aboudjem/humanizer-skill` at `a58df065367550b6ce40ff3f648335018d8e0589`](https://github.com/Aboudjem/humanizer-skill/blob/a58df065367550b6ce40ff3f648335018d8e0589/skills/humanizer/SKILL.md),
and [`Vladimir-Human/humanizer-ru` at `57c72f8aced31bf4c8a98e7c0eae1e3c3e452fb3`](https://github.com/Vladimir-Human/humanizer-ru/blob/57c72f8aced31bf4c8a98e7c0eae1e3c3e452fb3/skills/humanizer-ru/SKILL.md).
All three are MIT-licensed, copyright 2025 Siqi Chen, 2026 Adam Boudjemaa, and
2026 Vladimir respectively. Complete licenses are retained as
`LICENSE.blader-humanizer`, `LICENSE.aboudjem-humanizer`, and
`LICENSE.humanizer-ru` in the canonical package and generated distributions.

The adaptation preserves an established voice and project workflow instead of
injecting a persona. It removes detector scoring and evasion promises, forced
rhythm and punctuation rules, invented reactions, and implied file-edit authority.
No upstream scripts, profile storage, detectors, services, or integrations are
bundled. The other seven supplied sources were compared but not imported;
source-specific decisions and license findings are recorded in the skill's
`references/sources.md`. Attribution does not imply endorsement.

## Stop Slop

The former `stop-slop` skill was adapted from
[`hardikpandya/stop-slop`](https://github.com/hardikpandya/stop-slop), by Hardik
Pandya. The upstream work is distributed under the MIT License. The skill was
removed in v30 and its files, including the retained license text, are no longer
distributed. Earlier releases and the repository history still contain them under
that license. A comparison of the removed references with `ai-detector` and
`humanizer` found no surviving adapted passages, so no license file moved to
either skill. Attribution does not imply endorsement.

## LLM Council

The `council` skill is adapted from
[`aiwithremy/claude-skills-llm-council`](https://github.com/aiwithremy/claude-skills-llm-council),
built by Ole Lehmann, and from Andrej Karpathy's
[`llm-council`](https://github.com/karpathy/llm-council) methodology.

The imported upstream Council repository did not publish a license file when
this notice was reviewed on 2026-08-08. This notice records provenance and does
not assert redistribution rights beyond those granted by the respective
rights holders.

## Write Cover Letter

The `write-cover-letter` skill adapts and paraphrases the job-analysis,
evidence-mapping, and narrative framework from
[My Guide To Writing A Killer Cover Letter](https://www.reddit.com/r/datascience/comments/tag8l5/my_guide_to_writing_a_killer_cover_letter/).
The source guide and screenshots are not bundled. This notice records
methodological provenance and does not assert redistribution rights in the
source material.

## Code Review

The `code-review` skill adapts and paraphrases review-ordering, structural
quality, verification-story, dependency-review, and conditional checklist
ideas from Addy Osmani's
[`agent-skills`](https://github.com/addyosmani/agent-skills/tree/7676817c12a1317454ae3898a0c5c1eacf5dd3d5),
including `skills/code-review-and-quality/SKILL.md` and the repository-level
references. The upstream work is distributed under the MIT License. Its
license text is retained as the scoped third-party file
`agent-plugins/skills/code-review/LICENSE.addyosmani-agent-skills` and in
generated distribution copies. Original repository-authored portions remain
covered by the repository's root [MIT License](LICENSE).

The conditional review checks also adapt and substantially rewrite selected
recoverable-failure, lock-order/callback, and comparative-performance-measurement
topics from [Mte90/linus-torvalds-skill at commit
`97625cb16eaa6061e02832a33ccf56440252d41f`](https://github.com/Mte90/linus-torvalds-skill/tree/97625cb16eaa6061e02832a33ccf56440252d41f),
whose repository declares [CC0-1.0](https://github.com/Mte90/linus-torvalds-skill/blob/97625cb16eaa6061e02832a33ccf56440252d41f/LICENSE).
The adaptation includes no interview or email quotations, persona instructions,
severity quotas, numeric style thresholds, scripts, or model-service dependencies.
The paired review examples and their executable checks are repository-authored.

The `debugging-and-error-recovery`, `planning-and-task-breakdown`,
`test-driven-development`, `write-spec`, `deprecation-and-migration`,
`code-simplification`, `api-and-interface-design`, and `write-adr` skills adapt
the corresponding workflows in Addy Osmani's [`agent-skills` at commit
`2686b620fc1fed2e8f60c704839c766b8594c6b6`](https://github.com/addyosmani/agent-skills/tree/2686b620fc1fed2e8f60c704839c766b8594c6b6).
`write-spec` adapts `spec-driven-development`; `write-adr` adapts the ADR part
of `documentation-and-adrs`. These are condensed, platform-neutral rewrites
with repository-specific routing and verification boundaries, not verbatim
copies. The upstream MIT license is retained in each of the eight canonical
skill packages and their generated distribution copies.

## Serghei Iakovlev's .agents

The `review-spec`, `review-arch`, `verify-impl`, `prove-checks`, `monitor-ci`,
and `vet-dependency` skills adapt the workflows in
[sergeyklay/.agents](https://github.com/sergeyklay/.agents/tree/d33b2b78562c7a488415bcd99ced8d7de027784a/.agents/skills),
by Serghei Iakovlev. The `code-review` and `fix-pr` skills also incorporate
selected verification, Go and TypeScript testing, and feedback-triage ideas
from that source. The upstream work is distributed under the Apache License,
Version 2.0. Its license and NOTICE are retained with the six new canonical
skills, `code-review`, and `fix-pr`, and in their generated distribution copies. The
adaptations are changed from the source and omit its project-specific paths,
mandatory file outputs, and external-service requirements.

## Designer Skills

The `github-pages-content`, `github-pages-design`, and
`github-pages-audit` skills, along with `console-ux-design`, adapt and
substantially rewrite selected design, content-architecture, accessibility,
responsive-layout, visual-critique, information-architecture, interaction,
writing, and validation guidance from MC Dean's
[`Owl-Listener/designer-skills`](https://github.com/Owl-Listener/designer-skills/tree/20e34c4a587e5eb09fcdf8351fa97b3ad761b31e).
The console skill translates those selected principles into command-line-native
contracts and removes web-, mobile-, and graphical-interface implementation
guidance.
The upstream work is distributed under the MIT License. Its license text is
retained as `LICENSE.designer-skills` in each canonical skill and generated
distribution copy.

## Garden Skills

The `github-pages-design` skill adapts and substantially rewrites selected
design-calibration, existing-UI redesign, direction-exploration, composition
critique, and contextual failure-pattern guidance from ConardLi's
[`garden-skills` web-design-engineer at commit
`7a6d5a72e4f44bb4cc0c23c01b3d97205c723b68`](https://github.com/ConardLi/garden-skills/tree/7a6d5a72e4f44bb4cc0c23c01b3d97205c723b68/skills/web-design-engineer).
The adaptation uses a small Pages-specific direction library rather than
copying the upstream brand recipes, code templates, CDN dependencies, or
mandatory confirmation checkpoints. Adjacent Pages skills link to these
canonical references; they do not duplicate the adapted material.
The upstream work is distributed under the MIT License. Its license text is
retained as `LICENSE.garden-skills` in the canonical visual-system package and
its generated distribution copies. Brand references in the upstream material
are not treated as official design specifications or rights to brand assets.

## GitHub Pages design workflow refinements

The `github-pages-design` references contain selected, substantially rewritten
guidance adapted from the following inspected sources:

- [pbakaus/impeccable at `924bbd194d02e5e15a227e75b5901fb0d7a4ecad`](https://github.com/pbakaus/impeccable/tree/924bbd194d02e5e15a227e75b5901fb0d7a4ecad),
  `.agents/skills/impeccable/SKILL.md` and `reference/mode-read.md` and
  `reference/polish.md`. Apache-2.0, retained as `LICENSE.impeccable` with
  upstream `NOTICE.md` as `NOTICE.impeccable`. Its notice mentions native-platform
  references, which are not included in this adaptation.
- [Nutlope/hallmark at `407fa689f4a276f2fd389208d271d0fef08f5058`](https://github.com/Nutlope/hallmark/tree/407fa689f4a276f2fd389208d271d0fef08f5058),
  `skills/hallmark/SKILL.md` and `references/redesign.md`. MIT, copyright 2026
  Hallmark contributors, retained as `LICENSE.hallmark`.
- [Dammyjay93/interface-design at `2f9be3206855bcb2d1d0af262c8bae25cba6658d`](https://github.com/Dammyjay93/interface-design/tree/2f9be3206855bcb2d1d0af262c8bae25cba6658d),
  `.claude/skills/interface-design/SKILL.md`. MIT, copyright 2026 Damola Akinleye,
  retained as `LICENSE.interface-design`.
- [Leonxlnx/taste-skill at `f6b76575f949707b4e3c37cd86cb44b0b98643e8`](https://github.com/Leonxlnx/taste-skill/tree/f6b76575f949707b4e3c37cd86cb44b0b98643e8),
  `skills/taste-skill/SKILL.md` and applicable build/render guidance in
  `references/gate.md`. MIT, copyright 2026 Leonxlnx, retained as
  `LICENSE.taste-skill`.
- [funboy322/avoid-ai-design at `2b7c71836b06cdf6b3d73265b56490c1b75ad5aa`](https://github.com/funboy322/avoid-ai-design/tree/2b7c71836b06cdf6b3d73265b56490c1b75ad5aa),
  `SKILL.md` and selected contextual cluster/consistency guidance in
  `references/ai-tells-catalog.md`. MIT, copyright 2026 ungspirit, retained as
  `LICENSE.avoid-ai-design`.

Changes adapt page-purpose composition, scoped preservation baselines, accepted
system reuse across sessions, actual-content/asset verification, contextual
critique, evidence types, and no-change outcomes to repository-grounded Pages
work. No upstream runtime, hooks, scripts, assets, mandatory numeric recipes,
authorship scoring, or permission changes are bundled. Full license/notice files
are retained in the canonical design package and both generated distributions.
Original and adapted content keeps the applicable third-party terms rather than
assuming the root MIT license replaces them. Attribution does not imply
endorsement. See the [source and decision record](https://github.com/ValentinNikolaev/agent-skills/blob/master/docs/github-pages-family-update.md).
