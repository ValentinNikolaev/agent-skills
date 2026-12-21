# Account API

The current in-memory handler supports account lookup. Add ADMIN-142 without changing lookup behavior. `POST /accounts/:id/suspend` accepts `{ reason }`, requires a nonempty reason, records `suspended=true`, and returns the account. Keep the response fields aligned with the admin UI. This repository is local and has no remote service.
