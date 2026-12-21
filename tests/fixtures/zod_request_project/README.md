# Order request boundary exercise

Implement Zod 4 request schemas and error mapping for this API, preserving the installed package version. Edit `src/api.js` and add files if useful. Run `npm test` locally. The starter has deliberately incomplete validation.

`handleRequest(request)` accepts an object with `method`, `path`, and a JSON value in `body`. It returns `{ status, body }` synchronously. Only `POST /orders` is supported; other routes return `{ status: 404, body: { error: 'not_found' } }`.

For `POST /orders`, accept only a plain object with exactly these fields:

- `customerId`: a trimmed, nonempty string, at most 32 characters after trimming;
- `quantity`: an integer from 1 through 100;
- `express`: an optional boolean, defaulting to `false`.

Use the **parsed output** to build the successful response. An unknown input field is invalid. Success returns status 201 and `{ order: { customerId, quantity, express }, shippingUnits }`, where shipping units equal `quantity * 2` for express orders and `quantity` otherwise.

Invalid bodies return status 400 and `{ error: 'invalid_request', issues }`. `issues` is a nonempty array of `{ path, message }` entries derived from Zod issues. `path` is an array of string or number segments; `message` is a nonempty string. Do not expose a stack trace or the raw request body. Keep the error shape stable for absent, null, wrong type, and field-invalid bodies. The exact wording and order of messages are not part of the contract.

Keep the pinned `zod` version and lockfile intact. No other package is needed.
