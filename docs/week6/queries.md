# Week 6 Query Notes

## Staff dashboard join

The waiting-ticket query is in `modules/queries.py`. It joins each ticket in
the requested page to its driver, service, and item rows. The optional service
filter is a bound parameter; the SQL is not assembled with f-strings.

```sql
WITH page_tickets AS (
    SELECT t.id, t.driver_id, t.service_id, t.status, t.created_at
    FROM tickets t
    WHERE t.status = 'Waiting'
      AND (CAST(:service_id AS bigint) IS NULL OR t.service_id = :service_id)
    ORDER BY t.id
    LIMIT :page_size OFFSET :offset
)
SELECT t.id,
       u.name AS driver_name,
       s.name AS service_name,
       t.status,
       t.created_at,
       t.created_at < now() - (
           SELECT AVG(called_at - created_at)
           FROM tickets
           WHERE called_at IS NOT NULL
       ) AS waiting_long,
       ti.id AS item_id,
       ti.item_name,
       ti.quantity
FROM page_tickets t
JOIN users u ON u.id = t.driver_id
JOIN services s ON s.id = t.service_id
LEFT JOIN ticket_items ti ON ti.ticket_id = t.id
ORDER BY t.id, ti.id
```

With the development database's three active tickets, the previous dashboard
query pattern used **7 SELECT statements**: the ticket list, the service filter
list, and per-ticket loads for driver and item details. This baseline was
measured by running the previous route's ORM query and reading the same
relationships the template displays, with `SQLALCHEMY_ECHO=1`.

After the join, `/staff` used **2 SELECT statements**: one joined query for the
waiting queue and one to populate the service filter. Ticket items are included
in the joined result, so the template can still show the same details.

## Row-count check

| Check | Expected | Actual |
| --- | ---: | ---: |
| Tickets with status `Waiting` or `Processing` in the database | 3 | 3 |
| Unique tickets returned by `waiting_list()` | 3 | 3 |
| Tickets shown in the dashboard queue | 3 | 3 |

The database count and the joined query both returned tickets **#8, #9, and
#10**. The dashboard returned HTTP 200 and displayed all three queue cards.

## Part 4: reports

The report queries are in `modules/queries.py`. They use WarehouseQ's stored
statuses (`Completed`, `No-Show`, and `Left`) and Philippine-local dates.

### Daily summary

```sql
WITH daily AS (
    SELECT (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
           COUNT(*) AS joined,
           COUNT(*) FILTER (WHERE status = 'Completed') AS served,
           COUNT(*) FILTER (WHERE status = 'No-Show') AS no_show,
           COUNT(*) FILTER (WHERE status = 'Left') AS left_queue
    FROM tickets
    GROUP BY 1
)
SELECT day, joined, served, no_show, left_queue,
       ROUND(100.0 * served / joined, 1) AS served_pct
FROM daily
ORDER BY day DESC
LIMIT 7
```

### Today by active service

```sql
SELECT s.name,
       COUNT(t.id) AS tickets,
       AVG(t.called_at - t.created_at) AS avg_wait
FROM services s
LEFT JOIN tickets t
       ON t.service_id = s.id
      AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
          = (now() AT TIME ZONE 'Asia/Manila')::date
WHERE s.is_active IS TRUE
GROUP BY s.id, s.name
ORDER BY tickets DESC, s.name
```

The date condition stays in the `ON` clause so active services with no tickets
today remain in the result. `COUNT(t.id)` gives those services a zero.

### Drivers who left before service

```sql
SELECT (t.created_at AT TIME ZONE 'Asia/Manila')::date AS day,
       s.name AS service_name,
       COUNT(*) AS left_count
FROM tickets t
JOIN services s ON s.id = t.service_id
WHERE t.status = 'Left'
GROUP BY 1, s.id, s.name
ORDER BY day DESC, s.name
```

The staff dashboard's `WAITING_LIST` query above also calculates `waiting_long`
with a scalar subquery that compares each Waiting ticket's age with the average
recorded wait (`AVG(called_at - created_at)`). It returns false for non-Waiting
tickets and null when there are no recorded waits.

### Hand-check results

The database already had three tickets for **2026-12-01**, all Waiting, so the
five-ticket exercise was checked as a delta against that baseline rather than
mistakenly treating the whole day's database as empty. Five temporary fixture
tickets (two Completed, one No-Show, one Left, and one Waiting) were added in a
transaction and rolled back after checking.

| Query | Expected by hand | Actual | Match? |
| --- | --- | --- | --- |
| Daily summary, 2026-12-01 | Baseline 3 joined + 5 fixture tickets = 8 joined; 2 served, 1 No-Show, 1 Left; 2/8 = 25.0% served | 8 joined, 2 served, 1 No-Show, 1 Left, 25.0% served | Yes |
| Today by service | Temporary service A: 4 tickets, 15 min average; service B: 1 ticket, no called wait; empty service: 0 tickets | 4 / 15 min; 1 / —; 0 / — | Yes |
| Left before service by service/day | Temporary service A: 1 Left ticket on 2026-12-01 | 1 on 2026-12-01 | Yes |
| Waiting-long subquery | A Waiting fixture older than the average recorded wait is flagged | `waiting_long` was true | Yes |

The daily totals matched the hand calculation, including the three pre-existing
tickets. All temporary users, services, and tickets were rolled back; no test
data was left in the database. `/staff` and `/staff/reports` both returned HTTP
200.
