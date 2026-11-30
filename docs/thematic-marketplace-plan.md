# Split the skills into one marketplace with thematic plugins

The baseline is [v37.0.0](https://github.com/ValentinNikolaev/agent-skills/releases/tag/v37.0.0). At that version both clients install one root plugin from the marketplace `valentin-agent-plugins`. Keep that marketplace in this repository. Independent installation is the reason for the split. The discovery budget of a profile still includes all the plugins it enables.

## Ownership

The [package map](../agent-plugins/marketplace-layout.json) lists every public skill exactly once. The existing `agent-plugins` plugin keeps the review workflows and its marketplace identity. Both the installed plugin ID `agent-plugins@valentin-agent-plugins` and the invocation `agent-plugins:code-review` stay valid. A similarly named re-export would give a different plugin ownership chain.

| Plugin | Skills | Scope |
|---|---:|---|
| `agent-plugins` | 9 | Review and verification |
| `architecture` | 5 | Architecture and planning |
| `development` | 14 | Engineering implementation |
| `docs-and-pages` | 6 | Documentation and GitHub Pages |
| `education` | 10 | Education |
| `writing-and-career` | 7 | Writing and career |
| `project-tools` | 7 | Project memory, decisions and skill maintenance |

`plan-review` and `review-spec` evaluate existing proposals and belong to review. `review-arch`, `write-spec`, `write-adr` and implementation planning share the architecture package. The Pages family and the education coordinator stay with the workflows and data they consume. The four project-memory skills retain the validator that their existing generator overlays.

## Links and runtime behaviour

Keep one editable copy of each skill under `agent-plugins/skills/` and one copy of shared source data under `agent-plugins/shared/`. Each standalone plugin must work after its directory has been copied away from the marketplace checkout. Clients can cache each installed plugin in a different location or install only one of them.

The generator exposes owned skills under the manifest's `skills/` root. It places any foreign skill needed by a relative document link under `support/`, outside discovery. Follow links transitively, once per source skill, including cycles. Keep complete required packages there initially, with their scripts, assets and license notices, so a linked procedure can resolve its own relative resources. Rebase only file destinations crossing the two roots. Keep link labels, titles and fragments. Include both clients' manifests at the same plugin root. Measure the extra disk footprint before deciding whether to narrow these copies.

For example, the architecture package needs the operator walkthrough from `plan-review` and the run-record contract from `review-retrospective`. The latter links to `ai-detector` for prose and back again. A private copy makes that procedure readable offline. It registers no second command. A textual instruction to *invoke* a different skill is a separate dependency. Audit those handoffs against each intended profile: name the public owner for a required invocation, resolve it through the client, and retain an optional handoff's existing condition. An external authoring workflow that explicitly invokes `council` needs the project-tools plugin in its profile.


The normal generator builds both catalogs and all seven installation roots. See the [migration guide](marketplace-migration.md) for plugin membership, client commands and rollback.
