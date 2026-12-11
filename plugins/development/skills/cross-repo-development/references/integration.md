# Integration evidence

Agree on what crosses the repository boundary and how to observe it. Use the existing API or interface design workflow when the contract needs design. Give each owner the contract revision, relevant valid and failure cases, and the inputs that allow parallel work. A mock can unblock consumer implementation. Confirm the real boundary against actual candidate builds before reporting integration as passed.

1. Select the affected repositories and name the integration check, contract version, and environment or configuration used. Use the project's existing test and setup commands. Confirm the actual checked-out or built commit for each input. A dirty checkout or artifact with unverifiable source has an unknown revision for this check.
2. Record the observed outcome, exact input SHAs, contract, environment, check and proof pointer such as a test log or CI artifact. Keep repository-only checks in their repository entries. Use a CI run as integration evidence when its job actually exercised the boundary and records the relevant versions.
3. On resume, review or delivery, compare the expected inputs with the saved evidence. Treat a changed input as stale. Preserve the earlier result as history and repeat the affected check on the current inputs. A failure on the current inputs remains a failure. Record missing or unknown inputs as unverified. If a mock was used for development, include a real producer/consumer check in the acceptance evidence.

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
