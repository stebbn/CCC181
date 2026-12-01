# WarehouseQ Week 6 Report

## Title details

| Field | Details |
| --- | --- |
| App | WarehouseQ |
| Setting | Warehouse receiving and loading bay during weekday business hours |
| Full name | Steve Nash H. Llamed |
| Student ID | 2024-1070 |
| Section | CS3A |
| Date | December 1, 2026 |
| Branch | `feature/week6-api` |
| Issue | [#7 — Week 6: queries, reports and REST API](https://github.com/stebbn/CCC181/issues/7) |
| Pull request | [Pull Request](https://github.com/stebbn/CCC181/pull/8) |

## Plan

The app's Week 6 work reduces repeated dashboard reads, computes queue positions per service, adds staff reports, protects call-next from concurrent claims, adds a waiting-ticket index, and exposes the queue through a versioned API.

- [Week 6 plan](plan.md)
- [API documentation](../api.md)
- [Query notes and hand-checks](queries.md)
- [Concurrency check](concurrency.md)
- [Index benchmark](performance.md)

## Queries

The screenshots below show the query results in the app.

### Staff dashboard join | REQ-S01 and REQ-S02

The query pages Waiting tickets and joins them to drivers and services, then left-joins ticket items. The service filter is a bound parameter.

```sql
WITH page_tickets AS (
    SELECT tickets.id, tickets.driver_id, tickets.service_id, tickets.status, tickets.created_at
    FROM tickets
    WHERE tickets.status = 'Waiting'
      AND (tickets.service_id = :service_id OR :service_id IS NULL)
    ORDER BY tickets.id
    LIMIT :page_size OFFSET :offset
)
SELECT page_tickets.id, users.name AS driver_name, services.name AS service_name,
       page_tickets.status, page_tickets.created_at,
       now() - page_tickets.created_at > (
           SELECT AVG(called_at - created_at)
           FROM tickets
       ) AS waiting_long,
       ticket_items.id AS item_id, ticket_items.item_name, ticket_items.quantity
FROM page_tickets
JOIN users ON users.id = page_tickets.driver_id
JOIN services ON services.id = page_tickets.service_id
LEFT JOIN ticket_items ON ticket_items.ticket_id = page_tickets.id
ORDER BY page_tickets.id, ticket_items.id
```

![Staff dashboard join and waiting-long indicator](screenshots/staff-dashboard-join.png)

### Window-function queue position | REQ-C02 and REQ-C03

```sql
WITH queue_positions AS (
    SELECT id,
           ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY created_at, id) AS position,
           COUNT(*) OVER (PARTITION BY service_id) AS in_line
    FROM tickets
    WHERE status = 'Waiting'
)
SELECT position, in_line
FROM queue_positions
WHERE id = :ticket_id
```

Partitioning by service keeps each service's queue separate; ordering by `created_at, id` gives tied timestamps a stable order.

![My place queue position](screenshots/my-place-positon.png)

### Daily summary report | REQ-S04 and REQ-S06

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

### Active services today | REQ-S05 and REQ-S06

```sql
SELECT services.name, COUNT(tickets.id) AS tickets,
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

The date predicate stays in the `LEFT JOIN` condition so services with no tickets today remain visible.

### Waiting-long scalar subquery | REQ-S01 and REQ-S03

```sql
now() - page_tickets.created_at > (
    SELECT AVG(called_at - created_at)
    FROM tickets
)
```

This marks a waiting ticket as long-waiting when its age exceeds the average recorded wait.

### Persona report: drivers who left before service | REQ-S06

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

The persona's report answers how many drivers left before service, grouped by service and day.

![Daily summary, service totals, and drivers who left before service](screenshots/reports.png)

The separate API report for REQ-S06 returns no-show counts for every service on a selected Manila calendar day. Its response is described in the [API documentation](../api.md#reports).

## Correctness

The query checks in [queries.md](queries.md) were run before the screenshot demo data was added. They use the then-existing three-ticket baseline plus five temporary fixtures, which were rolled back after checking.

| Query | Expected by hand | Actual | Match? |
| --- | --- | --- | --- |
| Daily summary, 2026-12-01 | 8 joined; 2 served, 1 No-Show, 1 Left; 25.0% served | 8 joined, 2 served, 1 No-Show, 1 Left, 25.0% served | Yes |
| Today by service | Service A: 4 tickets, 15 min average; B: 1 ticket; empty service: 0 | 4 / 15 min; 1 / no wait; 0 / no wait | Yes |
| Left before service by service/day | 1 Left ticket for service A on 2026-12-01 | 1 on 2026-12-01 | Yes |
| Waiting-long subquery | An older Waiting fixture is flagged | `waiting_long` was true | Yes |

## Concurrency

In the two-connection test, connection B blocked on the same row with plain `FOR UPDATE`; after connection A rolled back, both selected ticket 1. With `FOR UPDATE SKIP LOCKED`, connection B immediately selected ticket 2 while A held ticket 1.

The WarehouseQ race is two staff calling next for the same service at nearly the same time. `call_next()` locks the service row, refuses a service with an existing Processing ticket, and claims a Waiting ticket with `SKIP LOCKED`. The concurrent helper test returned distinct ticket IDs 3 and 4; both became Processing. Full details are in [concurrency.md](concurrency.md).

## Performance

The waiting-line query was measured on 200,002 tickets, including 9,981 waiting tickets for service 2.

**Before the index:**

```text
Sort (actual time=38.602..39.240 rows=9981 loops=1)
  -> Seq Scan on tickets
       Rows Removed by Filter: 190021
Execution Time: 39.964 ms
```

**After the index:**

```text
Index Only Scan using ix_tickets_waiting on tickets
  Heap Fetches: 5
Execution Time: 2.393 ms
```

The index removed the separate sort and reduced execution time by about 94% (approximately 16.7× for this run). Full plans are in [performance.md](performance.md).

## API

| Method and path | Purpose | Success | Errors |
| --- | --- | --- | --- |
| `GET /api/v1/services` | List active services | 200 | 405 |
| `PATCH /api/v1/services/{id}` | Rename or activate/deactivate service | 200 | 404, 409, 422 |
| `GET /api/v1/tickets` | List filtered, paged tickets | 200 | 400 |
| `POST /api/v1/tickets` | Create a ticket with items | 201 | 400, 422 |
| `GET /api/v1/tickets/{id}` | Read ticket and its items | 200 | 404 |
| `GET /api/v1/tickets/{id}/items` | Read item names and quantities | 200 | 404 |
| `PATCH /api/v1/tickets/{id}` | Change ticket status | 200 | 404, 409, 422 |
| `DELETE /api/v1/tickets/{id}` | Delete ticket | 204 | 404 |
| `POST /api/v1/services/{id}/call-next` | Call next ticket for service | 200 | 404, 409 |
| `GET /api/v1/reports/no-shows?day=YYYY-MM-DD` | Count no-shows by service/day | 200 | 400 |

The API uses lowercase statuses and a consistent JSON error object. `GET /api/v1/tickets/{id}` returns the ticket's item names and quantities for REQ-C04; `GET /api/v1/reports/no-shows?day=YYYY-MM-DD` returns the per-service counts for REQ-S06. These are currently API capabilities; the HTML ticket page does not display its item list, and the Reports page does not yet provide a selected-day, per-service no-show table. The exported collection is [warehouseq.postman_collection.json](warehouseq.postman_collection.json).

![Postman ticket creation success](screenshots/api-success.png)

![Postman ticket validation error](screenshots/api-failure.png)

## Tests

Focused Flask test-client checks covered ticket creation and validation, ticket-item responses, status transitions, call-next success/conflict, deletion, and no-show report output. The Postman collection JSON and scripts were checked for valid syntax.

The complete Postman Collection Runner run completed on December 2, 2026: **62 tests passed, 0 failed, and 0 errors**. It used the isolated Postman Test service (ID 3); temporary ticket 32 was deleted successfully.

![Postman Collection Runner: 62 tests passed](screenshots/postman-runner.png)

## Reflection

This week's work was challenging because I had never used Postman before, and I also found Flask's API routes confusing at first. I had to learn how collection requests, variables, expected status codes, and test assertions work together. The final run took the most time because I kept checking whether Postman was reaching my local Flask app and testing the service I intended. I learned to read the response and Runner results carefully instead of relying on a request's name alone. Once I corrected the service selection, seeing all 62 tests pass was satisfying. The process was frustrating at times, but it was also fun, and I learned a lot about testing an API systematically. Before the Flutter app uses this API, I would add authentication and authorization to staff-only endpoints so only authorized staff can make queue changes.

## Declaration

Gemini was used to assist with finding faults in the logic of the api checks and used to ask for on hand documentation with flask's api routing.