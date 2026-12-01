# WarehouseQ Initial Demo Plan

**Presentation:** Wednesday, December 2, 2026  
**Duration:** 7 minutes  
**Feature branch:** `feature/week6-api`  
**Issue:** [#7 — Week 6: queries, reports and REST API](https://github.com/stebbn/CCC181/issues/7)  
**Pull request:** .[Pull Request](https://github.com/stebbn/CCC181/pull/8)

## Run of show

| Time | Part | What I will show |
| --- | --- | --- |
| 1 min | Problem | Warehouse receiving and loading bay; Alex is a driver and Jade is warehouse staff. Explain the problem of paper slips and interruptions, then state the queue-and-status MVP. |
| 2 min | User flow | At phone width, join To Check or To Ship with an item and quantity. Show My place and its live position. In the staff dashboard, call the next ticket and update its status. |
| 1 min | Data | Show the ERD, one joined ticket row in PostgreSQL, and the Reports page's daily, service-today, and left-before-service results. |
| 2 min | API | Run the WarehouseQ Postman collection. Show ticket creation and a failure response such as invalid-ticket `422` or disallowed-transition `409`. |
| 1 min | Code | Explain `call_next()` in `modules/queries.py`: it locks the service, refuses an already-processing service, and claims the oldest waiting ticket with `SKIP LOCKED`. |

## Failure plan

- Start Docker and confirm the database is healthy before presenting. Apply migrations and seed the services before my turn.
- Start Flask and check the join, staff, Reports, and Postman base URL while there is time to recover.
- Use a disposable demo ticket and clean it up after the presentation.
- Do not use a service that already has an active ticket for the Postman call-next demonstration.

## Questions to practise

### Data

**Why these tables and keys?** `users` represents drivers and staff, `services` represents To Check and To Ship, `tickets` connects a driver to a service, and `ticket_items` stores the item names and quantities for a ticket. Each table has its own primary key; tickets use foreign keys to users and services, and ticket items use a foreign key to tickets.

**What happens on delete?** Ticket items are deleted with their ticket. Deleting a user or service that still has tickets is restricted by the foreign keys, so the app does not silently orphan queue history.

### Queries

**Walk me through the staff join.** It joins tickets to users and services, and left-joins ticket items so tickets with no matching item row are not dropped. It uses bound parameters for the optional service filter.

**Where is your index used?** The partial `ix_tickets_waiting` index orders Waiting tickets by service, creation time, and ID. The benchmark's after-plan used it in an index-only scan.

### Concurrency

**What if two staff members call next at the same moment?** The service row lock serializes calls for that service. The ticket query uses `FOR UPDATE SKIP LOCKED`, so a competing request cannot claim the same Waiting ticket.

### API design and validation

**Why these status codes? Why PATCH instead of PUT?** `201` means a ticket was created; `204` means deletion succeeded without a response body; `404` means the resource does not exist; `409` means the requested state conflicts with the ticket or service's current state; `422` means the supplied fields are invalid. PATCH is used because a request changes only a ticket status or selected service fields rather than replacing the whole resource.

**What stops bad data if someone skips the form?** The API validates JSON shape, required values, email, service activity, item names and quantities, and allowed status transitions. Database constraints independently enforce valid statuses, timestamps, and positive item quantities.

### Process

**Show the issue, branch, and pull request.** Show issue #7 and `feature/week6-api`. The pull request is not open yet; add its link here after creating it.

- [ ] Rehearse once with a 7-minute timer.