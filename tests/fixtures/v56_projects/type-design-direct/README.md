# Typed selection utility

Implement `select` so callers can choose fields from a record and receive their exact value types. Preserve literal keys in the result. Reject missing keys and mismatched value assignments at compile time. Do not use `any` or a type assertion in the public signature.

Run `tsc --noEmit -p .` with TypeScript 5.9.3.
