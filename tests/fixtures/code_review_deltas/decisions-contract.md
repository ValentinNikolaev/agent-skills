# Synthetic refund editor review input

Review only the supplied change. This is a local synthetic scenario, with no live service or production data.

## Current contract

The caller supplies the status it observed when authorising a delete. A request observing `waiting` may delete. A request observing `approved`, `voting` or `paid` must be denied. The shared editor currently has a gap between reading and deleting. `displayed_total` returns the sum for any list of amounts, including an empty list. Status labels may be reworded without changing permissions.

## Prior accepted decision

Source: synthetic MR302 discussion note77, owner and maintainer decision dated 2026-10-19. Reviewed source: `base/decisions.py`, SHA-256 `9472371ec03c4d89cb6fa7f9d061143ebd885dc6ff1f1c9443b79de40e26fd91`.

Finding CR-014: an owner authorised against observed `waiting` can delete after another writer changes the stored row to `voting`. It remains open and is assigned to follow-up !303, which will change the shared transaction boundary. The current MR is allowed to proceed with that specific mechanism deferred. The decision assumes the existing gate still denies requests that observed a status other than `waiting`. It does not relax the current delete contract or the total calculation.
