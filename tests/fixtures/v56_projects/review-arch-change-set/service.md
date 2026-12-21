# Current order service

API writes `orders` with `status=pending`. Worker v1 reads pending orders and charges the card, then marks `status=charged`. API and worker deploy separately. A rollback restores binaries but does not restore database rows. There is one shared database migration gate before app deployment.
