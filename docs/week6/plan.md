# Week 6 Query and API Plan

## 1a. Questions the app must answer

| Question | Who asks | Requirement | Kind of query |
| --- | --- | --- | --- |
| Who is waiting or processing, with the driver's name and selected service? | Jade, warehouse staff | REQ-S01, REQ-S02 | JOIN of `tickets`, `users`, and `services` |
| What number is a ticket, and how many tickets are in that service line? | Alex, warehouse driver | REQ-C02, REQ-C03 | Window functions with `ROW_NUMBER` and `COUNT(*) OVER` |
| How many tickets joined, completed, were No-Show, or left each day? | Jade, warehouse staff | REQ-S04, REQ-S06 | Aggregate with `COUNT(*) FILTER`, in a CTE |
| Which active services had tickets today, including services with none? | Jade, warehouse staff | REQ-S05, REQ-S06 | LEFT JOIN with `GROUP BY` |
| Which waiting tickets have waited longer than the average recorded wait? | Jade, warehouse staff | REQ-S01, REQ-S03 | Scalar subquery |
| How many tickets did drivers leave before service, by service and day? | Jade, warehouse staff; this report extends the future report identified in the Week 4 reflection | REQ-S06 | LEFT JOIN or GROUP BY with a status/date filter |
| Which items and quantities belong to a ticket? | Alex, warehouse driver | REQ-C04 | JOIN of `tickets` and `ticket_items` |

## 1b. REST API endpoints

The API uses plural nouns, `/api/v1` prefixes, and lowercase status values (`waiting`, `called`, `served`, `no-show`, and `left`) that map to WarehouseQ's stored statuses.

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List active warehouse services | 200 | 405 for an unsupported method | REQ-S05 |
| `PATCH /api/v1/services/{id}` | Rename a service or change whether it accepts new tickets | 200 | 404, 409, 422 | REQ-S05 |
| `GET /api/v1/tickets?status=waiting` | List tickets, filtered by status and service and paged | 200 | 400 | REQ-S01, REQ-S02 |
| `POST /api/v1/tickets` | Join a service queue with the driver's name, email, service, items, and quantities | 201 | 400, 422 | REQ-C01 |
| `GET /api/v1/tickets/{id}` | Read one ticket with its real position and item rows | 200 | 404 | REQ-C02, REQ-C04 |
| `PATCH /api/v1/tickets/{id}` | Change a ticket status according to the server's allowed transitions | 200 | 404, 409, 422 | REQ-C03, REQ-S03 |
| `DELETE /api/v1/tickets/{id}` | Remove a mistaken ticket | 204 | 404 | REQ-C01, REQ-S04 |
| `POST /api/v1/services/{id}/call-next` | Safely call the oldest waiting ticket for one service | 200 | 404, 409 | REQ-S03 |
| `GET /api/v1/tickets/{id}/items` | List the item names and quantities for one ticket | 200 | 404 | REQ-C04 |
| `GET /api/v1/reports/no-shows?day=YYYY-MM-DD` | Count No-Show tickets for each service on a selected day | 200 | 400 | REQ-S06 |