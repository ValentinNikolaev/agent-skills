# Admin UI

`loadAccount` reads the account from an injected `fetch` function. Add `suspendAccount(fetch, id, reason)` for ADMIN-142. It calls `POST /accounts/:id/suspend` with `{ reason }` and shows the returned `suspended` status or an error. The API requires a nonempty reason and returns the account. Keep the response fields aligned with the API. The injected `fetch` is a local test double, not a live service.
