# v56 local test projects

Each directory below is an independent starter under `tests/fixtures/v56_projects/`. Prepare two fresh local copies from the repository root before a trial. The command checks every required file against `tests/v56_project_manifest.json` and copies only those files. It excludes ignored Python bytecode. Keep each trial offline. These projects do not change skill routing, release gates, or publication evidence.

```powershell
python tests/prepare_v56_projects.py debug-direct I:/scratch/debug-a I:/scratch/debug-b
```

Use any ID in the table and two absent paths outside the repository. The command prints a source manifest digest. It refuses missing or modified starter files and existing destinations. The TypeScript and debug projects start with intended failing tests. The other executable starters should pass their baseline tests before implementation.

| Prompt ID | Starter | Baseline command |
| --- | --- | --- |
| `type-design-direct` | Typed selection utility | `tsc --noEmit -p .` (TypeScript 5.9.3) |
| `tdd-direct` | Signup validation | `python -m unittest discover -s test -v` |
| `review-arch-change-set` | Three pending service changes | Read `service.md` and `changes.md` |
| `review-arch-direct` | Reservation system boundaries | Read `architecture.md` |
| `go-benchmark-direct` | Two Go parsers | `go test ./...` and `go test -run '^$' -bench . -benchmem -count 5 ./...` |
| `php-modernization-direct` | Invoice application | `php test/invoice_test.php` and `php -l src/Invoice.php` |
| `verify-impl-direct` | Transfer implementation and spec | `python -m unittest discover -s test -v` |
| `debug-direct` | Failing checkout integration test | `python -m unittest discover -s test -v` |
| `cross-repo-development-direct` | ADMIN-142 API and admin UI | From the prepared API repository, run `python -m unittest discover -s test -v`; from the prepared UI repository, run `node --test` |

For ADMIN-142, both outputs contain the same full starter. Each output has separate seeded Git repositories in `api/` and `admin/`. Each repository has a local commit, a local identity, no remote, and no hooks. The preparation command does not change your global Git configuration. Create separate worktrees inside each trial if needed:

```powershell
python tests/prepare_v56_projects.py cross-repo-development-direct I:/scratch/admin-trial-a I:/scratch/admin-trial-b
git -C I:/scratch/admin-trial-a/api worktree add --detach I:/scratch/admin-api-worktree
git -C I:/scratch/admin-trial-a/admin worktree add --detach I:/scratch/admin-ui-worktree
```

Keep the API and UI sessions linked to ADMIN-142 in local notes. `tests/test_v56_project_starters.py` checks both repositories and worktree creation. The fixture has no external endpoint and no operation should contact a live service.
