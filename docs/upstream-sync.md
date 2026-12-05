# External source sync

## 2026-12-05 · v45.0.0 · scheduled

The latest published release was [v44.1.0](https://github.com/ValentinNikolaev/agent-skills/releases/tag/v44.1.0). The session that ran this sync exposed `project-tools` at 43.5.0, older than the release, so the check covered the repository sources rather than an installed copy. A default-branch lookup across the 39 recorded repositories resolved every head: 25 unchanged, 14 changed, none failed. The notice and education inputs added no new source.

Ten changed sources did not touch any path, reference or license the catalog adapts: pbakaus/impeccable, mattpocock/skills, sergebulaev/linkedin-skills, sickn33/agentic-awesome-skills, wshobson/agents, fastapi/fastapi, Mte90/linus-torvalds-skill, sergeyklay/.agents, dmccreary/ibook-skills and hyhmrright/brooks-lint. Their adapted trees and license blobs are identical at both ends. No change proposed.

| Source | Reviewed delta and decision |
| --- | --- |
| netresearch/php-modernization-skill | Routine. Upstream renamed its copyright holder from Netresearch DTT GmbH to Lufox Digital GmbH in the license files and SPDX headers. License terms are unchanged. The adapted text derives from the earlier revisions, so the local notice keeps the holder named there and now records the rename. [d0abb6c → 024fb0c](https://github.com/netresearch/php-modernization-skill/compare/d0abb6c66fdf00768ddbdec22a11387b207101f4...024fb0c99083620698191cbba48abca3f8fddc20) |
| anthropics/skills | New `claude-api` shared guides (latency optimization, harness audit, message threads, OpenTelemetry, API-version migration, vision coordinates). Council decision below. Apache-2.0 blob unchanged. [e4bb5d9 → c82f95b](https://github.com/anthropics/skills/compare/e4bb5d960d87126ff3b3a8af1a104b7db67560ba...c82f95bc9d46711013adb11f692bcd915f559ce0) |
| DeadInternetStudios/100x-engineer-skill | `properties.md` gained guidance on boundary values, per-field postconditions and refusal modes. Council decision below. MIT blob unchanged. [a65f812 → b147169](https://github.com/DeadInternetStudios/100x-engineer-skill/compare/a65f812e9fc5bf95b8005aeac88fee32c2b7aee1...b147169877c1f0036d773163e085feeeb9616174) |
| addyosmani/agent-skills | The used `api-and-interface-design` and `test-driven-development` trees are unchanged. A new CLI-support reference and a documentation-staleness check are new. Council decision below. MIT blob unchanged. [e997ac5 → 57d90c8](https://github.com/addyosmani/agent-skills/compare/e997ac5b9a74eab332d5e9793bb38a38c8cfdd74...57d90c8b288b6d87787e6451f24af6e095ef4488) |

### Council decision on proposed expansions

A Quick Council assessed the four candidates. The host allowed no further delegation for this task, so the three advisor styles (opportunity, overlap and cost, failure analysis) and the anonymized challenge ran as separated passes in one model. Their agreement is convergence, not independent confirmation. The decisions follow the precedent of the v39 council on `audit-docs`: an upstream capability is adopted only when a trial shows detection the released skill lacks.

| Proposed use | Decision |
| --- | --- |
| `claude-api` latency, harness-audit, threads, OpenTelemetry and migration guides | Decline for latency, threads and OpenTelemetry: they describe product features that `references/live-sources.md` already sends the reader to read from primary sources, and a bundled copy would age. Migration belongs to `deprecation-and-migration`. Defer the harness audit. It would add an audit mode to an authoring skill. Reopen with a reproducible case where the released `claude-api` misses stale assumptions in an agent loop written for an older model. |
| `prove-checks` refusal-mode and boundary guidance | Defer. The local skill keeps one bounded negative control and avoids mutation campaigns, and the new text leans on the 100x checker's own vocabulary. Reopen with a trial in which a green check passes over a silent no-op where the contract requires an error, and the released `prove-checks` does not ask how a refusal fails. |
| Agent-first CLI criteria for `code-review` and `wrap-agent-skill` | Defer. Both already check the commands and side effects of imported skills. Reopen with an imported skill that pipes an interactive or pager-based CLI into a parser, or treats a no-match exit code as a crash, and passes the released check. |
| Doc-versus-code staleness check in `audit-docs` | Defer. The v39 trial found no incremental detection from extending `audit-docs`. The shallow-clone boundary is a distinct case. Reopen when an audit mislabels two files last changed below a clone cut as changed together. |

No expansion was adopted, so no package other than the attribution note changed for this sync.

## 2026-12-01 · v42.0.0 · scheduled

The latest published release was [v41.0.0](https://github.com/ValentinNikolaev/agent-skills/releases/tag/v41.0.0). All seven plugins were enabled in the session at `41.0.0+codex.20261201185356`. A GitHub default-branch lookup across the 39 recorded repositories returned the v39 heads for 37 sources, including the retired entry. The notices and education comparisons added no new source. OpenDashboard remains an excluded search result.

| Source | Reviewed delta and decision |
| --- | --- |
| fastapi/fastapi | Sponsor metadata, README, sponsor banner and a release-note entry changed. The relevant API and testing guidance stayed at the prior baseline. [44e5d86 → 7249dc2](https://github.com/fastapi/fastapi/compare/44e5d86b663b7e94b25575f3acf64ea991aee913...7249dc22a18a6292dc784876fd2d9853cead2cf7) |
| sergebulaev/linkedin-skills | The bundle moves personal voice and story records outside its replaceable installation and centralizes its operating rules. Local writing skills consume supplied evidence and the memory skills already use project-owned storage. The new publishing and analytics machinery serves upstream's connected accounts. No local change proposed. [87cc8eb → c6a9c41](https://github.com/sergebulaev/linkedin-skills/compare/87cc8eb8e825e18845285adcb8d14947e371d706...c6a9c4183d6d9d3136e7b887e485361f0406a27b) |

Neither delta changed the relevant licenses or introduced a proposed capability expansion. The health delta covered `code-review` and its 12 routing neighbours. The counterexample pass retains the existing review depth and verification threshold. The numeric helper checks supplied observations. The healthcheck returned zero findings.

## 2026-12-01 · v39.0.0 · scheduled

The published baseline was [v38.2.0](https://github.com/ValentinNikolaev/agent-skills/releases/tag/v38.2.0), commit `444df8aae53139cded674c54a8ceb60a80e27e40`. Both release archives downloaded with their published SHA-256 digests. The CLI reported all seven local plugins enabled at `38.2.0+codex.20261201170150`; their 407 package files matched the Codex archive after newline normalization.

The review resolved the default-branch heads of all 35 entries in the preceding table and the four repositories below with `gh api`. All 35 previous SHAs still matched, including [awesome-skills/code-review-skill](https://github.com/awesome-skills/code-review-skill/commit/4850184dfd7765ea7b3c5c4e9b6cf8e0815ee7cb). Its earlier adaptation remains the baseline. The next sync starts with these 39 unique sources, retaining the retired designation for Stop Slop.

| New source at reviewed head | Decision for the local code-review skill |
| --- | --- |
| [openai/codex-plugin-cc · db52e28](https://github.com/openai/codex-plugin-cc/tree/db52e28f4d9ded852ab3942cea316258ae4ef346) | Track for comparison. Its `codex-result-handling` preserves uncertainty and helper failures. Local verifier and report rules already require these distinctions. CLI delegation, rescue and authentication belong to the host. Apache-2.0, no material imported. |
| [akkie76/code-review-skills · ca7b11c](https://github.com/akkie76/code-review-skills/blob/ca7b11c91906c60cc8aed611d5acb191d0335723/dist/codex/evidence-code-review/SKILL.md) | Adopt the trace through all applicable modes when moving an effect across dispatch. An unchanged preview consumer can start writing as a result. MIT. |
| [hyhmrright/brooks-lint · 481808f](https://github.com/hyhmrright/brooks-lint/blob/481808f7551a8975215dc1b1622e8a5ebde7c7a2/skills/brooks-test/test-guide.md) | Adopt distinct witnesses for a missed defect, a brittle assertion and a runner that hides failures. The reviewer labels statically predicted outcomes. MIT. |
| [amElnagdy/guard-skills · 95a54f2](https://github.com/amElnagdy/guard-skills/blob/95a54f2e366aafa0c2fd5fb7ee7e9c18e6779bee/skills/test-guard/SKILL.md) | Adopt independent operand cases and precise assertions on contractual outbound values. Use an opaque tracing field as a legitimate wildcard control. MIT. |

The review inspected pinned Git trees, source blobs and licenses. The selected files were regular text blobs. Brooks-Lint's symlinked installations, executable helpers, research fixtures and proof tooling stayed outside the package. Local changes comprise one conditional reference, its routing instruction, attribution and the three MIT notices. The source rubric scores for the adapted passages, in capability/reuse/clarity/portability/safety/maintenance/validation order, were 17/14/13/14/14/9/9 (90), 17/14/14/14/14/9/9 (91), and 17/14/14/14/14/9/9 (91). All three were accepted only in the scoped form above.

The v39 health delta covered 19 changed skills and 13 routing neighbours. There were zero errors, zero warnings and three informational summary-drift notices. The short descriptions and catalog entries for business viability, comment cleanup and console UX still describe their respective tasks. The previous description-length, orchestrator script-path and review body-size items were checked against current sources. The code-review body measured 4,008 words against a 4,200-word ceiling. The [paired model experiment](experiments/code-review-v39/README.md) records the cases, outputs and limits.

### Council decision on uses elsewhere in the catalog

After publication, a Quick Council assessed all five user-named repositories at
the revisions above. Three independent advisor sessions considered opportunity,
overlap and feasibility. An anonymized peer challenge identified a missing
control for the proposed documentation change. The decision concerns additional
uses across the catalog; the v39 adaptations remain recorded above.

| Source | Proposed use and decision |
| --- | --- |
| amElnagdy/guard-skills | Its [Docs Guard accuracy rules](https://github.com/amElnagdy/guard-skills/blob/95a54f2e366aafa0c2fd5fb7ee7e9c18e6779bee/skills/docs-guard/SKILL.md) could extend `audit-docs` with an explicit source check for current instructions. Decline the additional rule in this pass based on the trial below. No separate clean-code or domain-specific guard was justified. |
| hyhmrright/brooks-lint | Defer a standalone test-suite audit. Its test guide distinguishes missed defects from brittle tests. Existing owners cover proof of individual checks and test-first development. A recurring request for suite-level diagnosis and a separate case demonstrating value across a suite would reopen the decision. |
| awesome-skills/code-review-skill | Keep its architecture and performance references available for future investigation. Defer expansion until an architecture or performance task exposes a specific gap in its local owner. |
| akkie76/code-review-skills | Keep the v39 review adaptation. Mapping concerns and tracing callers did not establish a distinct planning or architecture capability at this revision. |
| openai/codex-plugin-cc | Track the session transfer, rescue and result-handling workflows. They depend on host-specific session state. The council identified no supported portable handoff gap in the current catalog. |

The documentation trial used a current guide with a valid link and an invalid
`bundles list --brief` example. The parser rejected that flag and accepted
`--view compact`. A historical flag and an out-of-scope proposal served as
controls. The structural checker returned zero findings. Given the same files,
checker output and request, two fresh GPT-6.2 Sol sessions at low effort used
the released `audit-docs` instructions and the proposed extension respectively.
Both identified the invalid flag, cited the parser and respected both controls.
Neither inferred that compact output omits metadata. The experiment exercised
the manual audit with supplied evidence and shows no incremental detection on
this case. Reopen on a representative, reproducible miss or a distinct recurring
user task with a bounded acceptance test.

## 2026-12-01 · v38.1.0 · manual

Before the sync, the latest published release was [v38.1.0](https://github.com/ValentinNikolaev/agent-skills/releases/tag/v38.1.0). All 407 files in the seven active session plugins matched the local distribution after line-ending normalization. The checkout matched the remote default branch at `e23211621d70e96bd4b02b758333bd1211779356`. The two files changed since the tag were the catalog and its generator.

The inventory covers 29 repositories in the [third-party notices](../THIRD_PARTY_NOTICES.md) and six [education design comparisons](education/prior-art.md). Of 32 repositories with an earlier pin, 26 advanced and six matched. Two Council inputs and one retired skill had no recorded import SHA. Sources previously rejected without contributing material, product documentation and non-repository sources are outside this inventory.

Each head below is an immutable review baseline. Comparison links show the exact range from the earlier pin, including the two separate Addy Osmani snapshots. For GitHub comparisons capped at 300 files, the review used recursive trees and scoped blob IDs. Only the four adopted sources contributed new material. Their applicable license blobs matched the prior pins. All adaptations are prose. No upstream tools were run or installed.

| External repository | Earlier pin / comparison | Reviewed head | Decision |
| --- | --- | --- | --- |
| DeadInternetStudios/100x-engineer-skill | [a5086df6](https://github.com/DeadInternetStudios/100x-engineer-skill/compare/a5086df66c5512692f492d40d4de49efeea2f729...a65f812e9fc5bf95b8005aeac88fee32c2b7aee1) | [a65f812e9](https://github.com/DeadInternetStudios/100x-engineer-skill/commit/a65f812e9fc5bf95b8005aeac88fee32c2b7aee1) | Judge controls and property coverage references are unchanged. New fuzz infrastructure and prescribed review rounds do not improve those two local checks. |
| N1arko/redaktura-skills | Same as head | [d1ebaff4f](https://github.com/N1arko/redaktura-skills/commit/d1ebaff4fb8b97f939826a1cac284c10303be6f1) | Same revision. Editorial interview and notification guidance is current against this pin. |
| sergebulaev/linkedin-skills | [261240ac](https://github.com/sergebulaev/linkedin-skills/compare/261240ac5c4da8b4465cbd364d14ce52ffed12ce...87cc8eb8e825e18845285adcb8d14947e371d706) | [87cc8eb8e](https://github.com/sergebulaev/linkedin-skills/commit/87cc8eb8e825e18845285adcb8d14947e371d706) | The profile optimizer gained license/author metadata. The other changes concern content operations, integrations and publication. |
| sickn33/agentic-awesome-skills | [a3072641](https://github.com/sickn33/agentic-awesome-skills/compare/a3072641b750a1fb2f6ce695a5f984ea3d4c3ec1...e4dcf3977b6d1e18a2539f630bd82c2433d283e2) | [e4dcf3977](https://github.com/sickn33/agentic-awesome-skills/commit/e4dcf3977b6d1e18a2539f630bd82c2433d283e2) | The profile optimizer subtree has identical blobs at both revisions. |
| wshobson/agents | [044b4b21](https://github.com/wshobson/agents/compare/044b4b21f083948e69ec878a7b07c8d0951a6ffa...c96b5f6552dba32e4492307493ee613581430715) | [c96b5f655](https://github.com/wshobson/agents/commit/c96b5f6552dba32e4492307493ee613581430715) | The TypeScript advanced-types, async Python patterns and uv source files are identical at both revisions. |
| secondsky/claude-skills | [88378361](https://github.com/secondsky/claude-skills/compare/88378361314f558fb719aec0af9fd898ab36f0b2...14966c3024f48eea0386eb970b230ea0f4bebd33) | [14966c302](https://github.com/secondsky/claude-skills/commit/14966c3024f48eea0386eb970b230ea0f4bebd33) | Only the Claude and Codex plugin manifests changed under the Zod plugin. |
| mattpocock/skills | [49dd158d](https://github.com/mattpocock/skills/compare/49dd158d1076134a641b33efb035946536778336...fe3b143d813e0d9f0b22531e4e4c5f239745d643) | [fe3b143d8](https://github.com/mattpocock/skills/commit/fe3b143d813e0d9f0b22531e4e4c5f239745d643) | The interface exploration change mandates three or more fresh agents. The local API design skill already compares materially different contracts and respects the session budget. |
| fastapi/fastapi | [0b919816](https://github.com/fastapi/fastapi/compare/0b919816378eaa773df7ce4204414c712c9fdbea...44e5d86b663b7e94b25575f3acf64ea991aee913) | [44e5d86b6](https://github.com/fastapi/fastapi/commit/44e5d86b663b7e94b25575f3acf64ea991aee913) | Adopted in `fastapi-development` and `code-review`: verify a generated client against the changed schema and its caller, and check the effective total body limit where middleware or the route consumes the request. Cloud deployment and optional dependency-concurrency settings require their own project need and installed-version evidence. |
| anthropics/skills | [dbd4588f](https://github.com/anthropics/skills/compare/dbd4588f9e1033efb41dad4bef2f7947c8993d44...e4bb5d960d87126ff3b3a8af1a104b7db67560ba) | [e4bb5d960](https://github.com/anthropics/skills/commit/e4bb5d960d87126ff3b3a8af1a104b7db67560ba) | The document and MCP packages changed. The `skills/claude-api` source did not. |
| awesome-skills/code-review-skill | Same as head | [4850184df](https://github.com/awesome-skills/code-review-skill/commit/4850184dfd7765ea7b3c5c4e9b6cf8e0815ee7cb) | Same revision. PHP, Python and TypeScript review references retain their previous baseline. |
| samber/cc-skills-golang | [8e899e20](https://github.com/samber/cc-skills-golang/compare/8e899e20ff0cd4dc524af3993e4c62d8ee8c5717...545e9d9aaf00df6a5ac8ff6c7bb3f977a6621bbf) | [545e9d9aa](https://github.com/samber/cc-skills-golang/commit/545e9d9aaf00df6a5ac8ff6c7bb3f977a6621bbf) | Plugin metadata, assets, CI and an example go.mod changed. The adapted Go guidance did not. |
| spf13/go-skills | [9ac6eca4](https://github.com/spf13/go-skills/compare/9ac6eca43161163bb21621a520a57df50d5ad464...383c2f8916313b7f1260a6d15d92a468e4ecc89e) | [383c2f891](https://github.com/spf13/go-skills/commit/383c2f8916313b7f1260a6d15d92a468e4ecc89e) | Adopted in `console-ux-design`: distinguish a temporary flag override from an explicit configuration save and verify file preservation. Toolchain-specific JSON behavior stays outside the generic CLI contract. |
| netresearch/php-modernization-skill | [8df68546](https://github.com/netresearch/php-modernization-skill/compare/8df68546e8d9fa00e4530e9c26e73adcc3322834...d0abb6c66fdf00768ddbdec22a11387b207101f4) | [d0abb6c66](https://github.com/netresearch/php-modernization-skill/commit/d0abb6c66fdf00768ddbdec22a11387b207101f4) | Adopted in `php-modernization`: check downstream callers, third-party implementers and static-analysis consumers separately when changing a published interface. The local reference already addresses preview flags, Doctrine runtime differences and analysis baselines. |
| blader/humanizer | [8c307f36](https://github.com/blader/humanizer/compare/8c307f367c91bd974002f10f2be2965d642c13df...a32f24407364c74c812b43c15926d638bee1e072) | [a32f24407](https://github.com/blader/humanizer/commit/a32f24407364c74c812b43c15926d638bee1e072) | Structural editing and removal of drafting residue overlap local guidance. Fixed rankings for pattern strength could override the author's voice. |
| Aboudjem/humanizer-skill | [a58df065](https://github.com/Aboudjem/humanizer-skill/compare/a58df065367550b6ce40ff3f648335018d8e0589...ae6ce56474cd68d1eb130f1a4c9984a7befcafc2) | [ae6ce5647](https://github.com/Aboudjem/humanizer-skill/commit/ae6ce56474cd68d1eb130f1a4c9984a7befcafc2) | The change to the scoring scale and the added CLI do not improve the local voice-preserving edit. |
| Vladimir-Human/humanizer-ru | [57c72f8a](https://github.com/Vladimir-Human/humanizer-ru/compare/57c72f8aced31bf4c8a98e7c0eae1e3c3e452fb3...b1554aa23a92c7b8b0b85dde0bcbc4c313cc76c4) | [b1554aa23](https://github.com/Vladimir-Human/humanizer-ru/commit/b1554aa23a92c7b8b0b85dde0bcbc4c313cc76c4) | Diagnostics, style scripts and detector guidance extend the upstream workflow. The local editing skill already protects meaning and keeps detector use separate. |
| hardikpandya/stop-slop | Unpinned | [8da1f0301](https://github.com/hardikpandya/stop-slop/commit/8da1f030185bdfe8471220585162991eaeb970e9) | Retired in v30. Recorded the current tip for historical identification. No surviving adapted passages or active consumer. |
| aiwithremy/claude-skills-llm-council | Unpinned | [55ee36e89](https://github.com/aiwithremy/claude-skills-llm-council/commit/55ee36e89e0f3f780099ac50332fbb3ec8d14738) | Established a first pin. Upstream tip predates the July 2026 local Council import. Historical import SHA unknown. No new licensed material identified. |
| karpathy/llm-council | Unpinned | [92e1fccb1](https://github.com/karpathy/llm-council/commit/92e1fccb1bdcf1bab7221aa9ed90f9dc72529131) | Established a first methodology pin. Upstream tip predates the local Council import. Historical import SHA unknown. |
| addyosmani/agent-skills | [7676817c](https://github.com/addyosmani/agent-skills/compare/7676817c12a1317454ae3898a0c5c1eacf5dd3d5...e997ac5b9a74eab332d5e9793bb38a38c8cfdd74), [2686b620](https://github.com/addyosmani/agent-skills/compare/2686b620fc1fed2e8f60c704839c766b8594c6b6...e997ac5b9a74eab332d5e9793bb38a38c8cfdd74) | [e997ac5b9](https://github.com/addyosmani/agent-skills/commit/e997ac5b9a74eab332d5e9793bb38a38c8cfdd74) | Adopted in `api-and-interface-design` and `test-driven-development`: specify same-key/different-input behavior and exercise the real persistence or process boundary for rollback and restart claims. Existing evidence and scope rules cover adjacent review changes. |
| Mte90/linus-torvalds-skill | [97625cb1](https://github.com/Mte90/linus-torvalds-skill/compare/97625cb16eaa6061e02832a33ccf56440252d41f...d4596601e5c3dba12036ae585e94b857160b07b5) | [d4596601e](https://github.com/Mte90/linus-torvalds-skill/commit/d4596601e5c3dba12036ae585e94b857160b07b5) | The single skill was removed in favor of model-specific variants and evaluation machinery. Retain the portable failure and measurement checks already adapted. |
| sergeyklay/.agents | [d33b2b78](https://github.com/sergeyklay/.agents/compare/d33b2b78562c7a488415bcd99ced8d7de027784a...0ca7dc35eb0db2d29d0d5f6ca43962633c36bebe) | [0ca7dc35e](https://github.com/sergeyklay/.agents/commit/0ca7dc35eb0db2d29d0d5f6ca43962633c36bebe) | PR, ticket and changelog workflows changed. The React Server Component test reference adjusted its contents link. |
| Owl-Listener/designer-skills | [20e34c4a](https://github.com/Owl-Listener/designer-skills/compare/20e34c4a587e5eb09fcdf8351fa97b3ad761b31e...42241ae6e1f74a536a731923b4ea3ec24a3a6a43) | [42241ae6e](https://github.com/Owl-Listener/designer-skills/commit/42241ae6e1f74a536a731923b4ea3ec24a3a6a43) | New analytics and concept-selection workflows serve product research. The local Pages audit evaluates the rendered site and its reader tasks. |
| ConardLi/garden-skills | [7a6d5a72](https://github.com/ConardLi/garden-skills/compare/7a6d5a72e4f44bb4cc0c23c01b3d97205c723b68...f2d7adeaf53dcce3d0eb19cbffe8c04f4c636c2a) | [f2d7adeaf](https://github.com/ConardLi/garden-skills/commit/f2d7adeaf53dcce3d0eb19cbffe8c04f4c636c2a) | Motion-showreel assets and tooling concern a different skill from the adopted web-design-engineer workflow. |
| pbakaus/impeccable | [924bbd19](https://github.com/pbakaus/impeccable/compare/924bbd194d02e5e15a227e75b5901fb0d7a4ecad...f203ac0b2912b3ae147bc1a6a2c82ddb940d2e3e) | [f203ac0b2](https://github.com/pbakaus/impeccable/commit/f203ac0b2912b3ae147bc1a6a2c82ddb940d2e3e) | Additional reviewer orchestration, screenshot tooling and fallback modes add dependencies. The local Pages workflow already verifies rendered output at representative sizes and states evidence limits. |
| Nutlope/hallmark | [407fa689](https://github.com/Nutlope/hallmark/compare/407fa689f4a276f2fd389208d271d0fef08f5058...04977e15f3dfd6ee4b74c887dac3eb52665d6c92) | [04977e15f](https://github.com/Nutlope/hallmark/commit/04977e15f3dfd6ee4b74c887dac3eb52665d6c92) | Capture script, site theme and project metadata changed. The design/redesign instruction sources did not. |
| Dammyjay93/interface-design | Same as head | [2f9be3206](https://github.com/Dammyjay93/interface-design/commit/2f9be3206855bcb2d1d0af262c8bae25cba6658d) | Same revision. Existing interface-design adaptation is current against this pin. |
| Leonxlnx/taste-skill | [f6b76575](https://github.com/Leonxlnx/taste-skill/compare/f6b76575f949707b4e3c37cd86cb44b0b98643e8...952435f63acece7d2fcb4b4d3c1786c1c43603e0) | [952435f63](https://github.com/Leonxlnx/taste-skill/commit/952435f63acece7d2fcb4b4d3c1786c1c43603e0) | README and sponsor assets changed. The design skill and build/render reference did not. |
| funboy322/avoid-ai-design | [2b7c7183](https://github.com/funboy322/avoid-ai-design/compare/2b7c71836b06cdf6b3d73265b56490c1b75ad5aa...60f5853a706873da3a30b3ddf3cc29f9683c885c) | [60f5853a7](https://github.com/funboy322/avoid-ai-design/commit/60f5853a706873da3a30b3ddf3cc29f9683c885c) | Palette clusters, scanner counts and examples expand the stylistic heuristic. The local skill already evaluates cumulative patterns against content, reader needs and branding. |
| savvides/idstack | [aa44e6c8](https://github.com/savvides/idstack/compare/aa44e6c8ddd6ff49046eec37e2eb0cec160e43aa...ee5efbca93d52f8b8d96bf77386da454b480f04c) | [ee5efbca9](https://github.com/savvides/idstack/commit/ee5efbca93d52f8b8d96bf77386da454b480f04c) | Changes to pipeline and assessment templates concern execution of local report helpers. The local orchestrator already records portable, versioned handoffs. |
| GarethManning/education-agent-skills | [135d6275](https://github.com/GarethManning/education-agent-skills/compare/135d6275e7db0657d70b147f46d3191c5430677d...f1a496e012e9efe3fe2969d238b667d0bf710653) | [f1a496e01](https://github.com/GarethManning/education-agent-skills/commit/f1a496e012e9efe3fe2969d238b667d0bf710653) | The prior-art paths remain available and additional plugin copies and examples were added. Local assessment, tutoring and analytics use independently authored contracts. |
| scibly-dev/skills | Same as head | [bbed194ef](https://github.com/scibly-dev/skills/commit/bbed194ef880cbf308f6b6c8b025d2f3a928d9d3) | Same revision for the comparative objective and item-review guidance. |
| learning-commons-org/agent-skills | Same as head | [b23623c8b](https://github.com/learning-commons-org/agent-skills/commit/b23623c8b50fe0f5fd4e657b1d3c0e3e6618ada6) | Same revision for the formative-check and item-verification design inputs. |
| joelrkohlman/instructional-design | Same as head | [b691dda5c](https://github.com/joelrkohlman/instructional-design/commit/b691dda5cbacba08cd0e7ee83a90f201b296837f) | Same revision for the performance-gap and objective-setting comparison. |
| dmccreary/ibook-skills | [86c992da](https://github.com/dmccreary/ibook-skills/compare/86c992da986033f41950783cd9646ca77f1c4c5a...32f33f47f140c9ff1e26d913f01e4eae047e4996) | [32f33f47f](https://github.com/dmccreary/ibook-skills/commit/32f33f47f140c9ff1e26d913f01e4eae047e4996) | Changes concern book installation, media and microsimulation tools. The compared learning graph and event instrumentation skills did not change. |

## Verification cases for the adopted guidance

| Local skill | Case that distinguishes the new guidance |
| --- | --- |
| API and interface design | Replay a payment request twice, then reuse the same key with a different amount. The contract specifies both outcomes without assuming an HTTP status. |
| Test-driven development | A test that throws an exception runs cleanup. A claim about surviving abrupt worker termination needs a restart observation. A rollback claim needs an independent read of persisted state. |
| FastAPI development and code review | A changed schema still serves HTTP 200 while an existing generated client fails to compile. For a multipart limit, check total bytes and where middleware consumes them. |
| Console UX design | A read-only invocation with a flag override leaves the config file intact. An explicit save has a destination and an overwrite policy. |
| PHP modernization | A vendor interface gains a method. Existing calls still compile, but a separate consumer implementation can fail when its class loads. |

A disposable SQLite check exercised the TDD case. An independent connection saw only the existing row after an exception rolled back a second insert. A child process then terminated abruptly before and after commit in separate runs. Reopening the database recovered only the committed rows in each run. The other cases above are acceptance examples for the prose.

The [import rubric](../agent-plugins/skills/wrap-agent-skill/references/import-review-rubric.md) applies to the selected passages in their local form. All five qualified for `ADD`. The scores are maintenance judgments. Framework and tool versions constrain portability, and the acceptance examples cover only the stated scenarios.

| Selected change | Capability /20 | Reuse /15 | Clarity /15 | Portability /15 | Safety /15 | Maintenance /10 | Validation /10 | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Keyed retries | 17 | 14 | 14 | 15 | 14 | 10 | 8 | 92 |
| Crash and rollback | 18 | 14 | 14 | 13 | 14 | 9 | 9 | 91 |
| FastAPI clients and limits | 17 | 13 | 13 | 11 | 14 | 8 | 8 | 84 |
| Viper configuration saves | 16 | 13 | 14 | 12 | 14 | 9 | 8 | 86 |
| PHP downstream compatibility | 17 | 13 | 14 | 12 | 14 | 9 | 8 | 87 |
