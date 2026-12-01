# Week 6 Query Notes

## Staff dashboard join

The waiting-ticket query is in `modules/queries.py`. It joins each ticket in
the requested page to its driver, service, and item rows. The optional service
filter matches the selected service. Passing `None` shows every service.

```sql
WITH page_tickets AS (
    SELECT tickets.id, tickets.driver_id, tickets.service_id, tickets.status, tickets.created_at
    FROM tickets
    WHERE tickets.status = 'Waiting'
      AND (tickets.service_id = :service_id OR :service_id IS NULL)
    ORDER BY tickets.id
    LIMIT :page_size OFFSET :offset
)
SELECT page_tickets.id,
       users.name AS driver_name,
       services.name AS service_name,
       page_tickets.status,
       page_tickets.created_at,
       now() - page_tickets.created_at > (
           SELECT AVG(called_at - created_at)
           FROM tickets
       ) AS waiting_long,
       ticket_items.id AS item_id,
       ticket_items.item_name,
       ticket_items.quantity
FROM page_tickets
JOIN users ON users.id = page_tickets.driver_id
JOIN services ON services.id = page_tickets.service_id
LEFT JOIN ticket_items ON ticket_items.ticket_id = page_tickets.id
ORDER BY page_tickets.id, ticket_items.id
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
WITH daily_counts AS (
    SELECT DATE(created_at AT TIME ZONE 'Asia/Manila') AS day,
           COUNT(*) AS joined,
           COUNT(*) FILTER (WHERE status = 'Completed') AS served,
           COUNT(*) FILTER (WHERE status = 'No-Show') AS no_show,
           COUNT(*) FILTER (WHERE status = 'Left') AS left_queue
    FROM tickets
    GROUP BY day
)
SELECT day, joined, served, no_show, left_queue,
       ROUND(100.0 * served / joined, 1) AS served_percentage
FROM daily_counts
ORDER BY day DESC
LIMIT 7
```

### Today by active service

```sql
SELECT services.name,
       COUNT(tickets.id) AS tickets,
       AVG(tickets.called_at - tickets.created_at) AS average_wait
FROM services
LEFT JOIN tickets
       ON tickets.service_id = services.id
      AND DATE(tickets.created_at AT TIME ZONE 'Asia/Manila')
          = DATE(now() AT TIME ZONE 'Asia/Manila')
WHERE services.is_active
GROUP BY services.name
ORDER BY tickets DESC, services.name
```

The date condition stays in the `ON` clause so active services with no tickets
today remain in the result. `COUNT(tickets.id)` gives those services a zero.

### Drivers who left before service

```sql
SELECT DATE(tickets.created_at AT TIME ZONE 'Asia/Manila') AS day,
       services.name AS service_name,
       COUNT(*) AS left_count
FROM tickets
JOIN services ON services.id = tickets.service_id
WHERE tickets.status = 'Left'
GROUP BY day, services.name
ORDER BY day DESC, services.name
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
