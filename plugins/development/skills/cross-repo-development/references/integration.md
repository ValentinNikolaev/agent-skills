# Integration evidence

Agree on the observable contract. Use the API or interface design workflow if needed. Share the revision, success and failure cases and inputs for parallel work with each owner. Mocks can unblock development. Only real candidate builds can prove integration.

1. Select affected repositories. Use project setup and test commands. Verify each actual checkout or build commit. Dirty checkouts and artifacts of unverifiable origin have unknown revisions.
2. Record outcome, exact input SHAs, contract version, environment, check and proof (log or artifact). Keep repository-only checks separate. Accept CI evidence only when the job exercises the real boundary and records versions.
3. On resume, review or delivery compare inputs. Retain stale evidence as history and rerun affected checks. Report current failures and mark unknown or missing inputs unverified. Include a real producer/consumer check even after development with mocks.

For partial results send a mixed batch through the provider serializer and consumer decoder. Check per-key outcomes for a hit, confirmed miss and failure, reordered when permitted. Compare any omitted row with the contract. Repeat with the deployed client during version skew. Identify each client build in the environment and each scenario in the check. Save the wire response and caller outcomes with sensitive data removed.

For `ADMIN-142`, the UI can start with the agreed filter response. Verify a real query from the frontend candidate against the backend candidate. If the backend SHA changes, repeat that check against the new backend build. Keep the UI's standalone test results if their own inputs are still current.

## Check saved evidence

Run `python -I "<skill-dir>/scripts/check_task.py" integration OBSERVATION.json` with the current input snapshot and optional saved evidence. Each snapshot uses the following fields. A current revision may be `null` when its clean source cannot be established.

| Field | Example |
|---|---|
| `revisions` | Object keyed by verified repository ID, with complete Git commit SHAs |
| `contract` | `admin-filter-response@2` |
| `environment` | `integration-compose@4` |
| `check` | `admin filter through real API` |
| `outcome` and `proof` | Evidence only. `pass` or `fail`, plus a log, artifact, or run reference |

Set `current` to the input snapshot. Set `evidence` to the saved snapshot with its outcome and proof, or omit it when the run has yet to happen. The helper returns `pass`, `fail`, `stale`, or `unverified`. The coordinator is responsible for observing what the reported check actually exercised.
