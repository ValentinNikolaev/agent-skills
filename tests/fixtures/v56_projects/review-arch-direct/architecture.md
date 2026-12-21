# Reservation system

The API accepts reservations and writes `reservations` and `inventory` in one shared database transaction. A billing worker reads `reservations` directly to issue invoices. The inventory worker reads the same rows to release expired holds. Both workers update reservation status. The API publishes `ReservationCreated` after commit, but consumers also query the database for details. Each component deploys separately. No service owns the status transition rules.

## Interface sketch

`POST /reservations` returns reservation ID. Billing expects `customer_id`, `amount`, and `status` columns. Inventory expects `item_id`, `expires_at`, and `status` columns. There is no versioned event schema. A schema migration can deploy before or after either worker.
