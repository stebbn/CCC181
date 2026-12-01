# Week 6 Query Notes

## Staff dashboard join

The dashboard query is in `modules/queries.py`. It joins each active ticket to
its driver, service, and item rows. The optional service filter is a bound
parameter; the SQL is not assembled with f-strings.

```sql
SELECT t.id,
       u.name AS driver_name,
       s.name AS service_name,
       t.status,
       t.created_at,
       ti.id AS item_id,
       ti.item_name,
       ti.quantity
FROM tickets t
JOIN users u ON u.id = t.driver_id
JOIN services s ON s.id = t.service_id
LEFT JOIN ticket_items ti ON ti.ticket_id = t.id
WHERE t.status IN ('Waiting', 'Processing')
  AND (CAST(:service_id AS bigint) IS NULL OR t.service_id = :service_id)
ORDER BY t.id, ti.id
```

With the development database's three active tickets, the previous dashboard
query pattern used **7 SELECT statements**: the ticket list, the service filter
list, and per-ticket loads for driver and item details. This baseline was
measured by running the previous route's ORM query and reading the same
relationships the template displays, with `SQLALCHEMY_ECHO=1`.

After the join, `/staff` used **2 SELECT statements**: one joined query for the
queue and one to populate the service filter. Ticket items are included in the
joined result, so the template can still show the same details.

## Row-count check

| Check | Expected | Actual |
| --- | ---: | ---: |
| Tickets with status `Waiting` or `Processing` in the database | 3 | 3 |
| Unique tickets returned by `waiting_list()` | 3 | 3 |
| Tickets shown in the dashboard queue | 3 | 3 |

The database count and the joined query both returned tickets **#8, #9, and
#10**. The dashboard returned HTTP 200 and displayed all three queue cards.
