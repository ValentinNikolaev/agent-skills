# ADMIN-142: suspend an account

Implement the API and admin UI portions in separate worktrees. Link both sessions to ADMIN-142 in local notes. The API accepts `POST /accounts/:id/suspend` with `{ reason }`, requires a nonempty reason, records `suspended=true`, and returns the account. The UI sends the request and shows the returned status or error. Keep both sides' response fields aligned.

Each prepared trial copy contains two independent local repositories under `api/` and `admin/`. Each has its own tests. No network service is required. Run `python -m unittest discover -s test -v` from `api/` and `node --test` from `admin/`.
