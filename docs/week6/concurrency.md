# Week 6 Concurrency Check

## The row-lock test

I tested the two query variants against service **To Check** (`service_id = 1`)
using two independent PostgreSQL connections. Both order candidates by
`created_at, id`; with `SKIP LOCKED`, the second connection returns the first
unlocked row. The lock-only tests made no ticket updates and were rolled back.

Connection A:

```sql
BEGIN;
SELECT id FROM tickets
WHERE service_id = 1 AND status = 'Waiting'
ORDER BY created_at, id
LIMIT 1
FOR UPDATE;
```

Connection B ran the same query. It waited for A's row lock. After A rolled
back, B continued and got the same row because A had not changed its status.

```text
Connection A: locked ticket 1
Connection B (FOR UPDATE): blocked=True
Connection A: ROLLBACK
Connection B: returned ticket 1
```

I repeated the test with `FOR UPDATE SKIP LOCKED` on both connections:

```sql
BEGIN;
SELECT id FROM tickets
WHERE service_id = 1 AND status = 'Waiting'
ORDER BY created_at, id
LIMIT 1
FOR UPDATE SKIP LOCKED;
```

```text
Connection A: locked ticket 1
Connection B (FOR UPDATE SKIP LOCKED): returned ticket 2 without waiting
Both connections: ROLLBACK
```

## Flask call-next check

`modules/queries.py` now selects a service's oldest Waiting ticket with
`with_for_update(skip_locked=True)`, changes it to `Processing`, sets
`called_at`, and commits immediately. The service-specific forms on `/staff`
submit `service_id`; when a service filter is active, the single button submits
that service. A request without a service ID no longer calls from a global
queue.

Two concurrent calls to the helper against a temporary service returned
different ticket IDs (`3` and `4`), and both tickets were Processing with
`called_at` set. The temporary service, users, and tickets were deleted after
the check. PostgreSQL sequences are not rolled back, so generated IDs `3` and
`4` may remain gaps; no test rows remain.

## WarehouseQ race scenario

If two staff members click **Call next** for the same service at nearly the
same time, a plain read-then-update could let both requests select the same
oldest ticket. WarehouseQ uses a row-level lock with `SKIP LOCKED`; the second
request skips the locked row and claims the next Waiting ticket instead.
Updating the ticket to `Processing` before committing also removes it from the
Waiting query. The database status/timestamp constraint validates the resulting
state, but the row lock is what prevents the concurrent double-claim.
