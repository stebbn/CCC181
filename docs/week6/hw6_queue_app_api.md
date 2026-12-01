# Open Your Queue App: Advanced Queries and a REST API

| | |
| --- | --- |
| **Topic** | Advanced database operations, and REST API development |
| **Common application** | Queue Management System |
| **Course learning outcomes** | CLO 2, CLO 3 |
| **Points** | 100 |
| **Format** | Self-paced and asynchronous. Work through Parts 0 to 10 in order, at your own pace. |
| **Lecture notes** | Week 5: Advanced Database Operations, and Week 6: REST API Development and Midterm Demonstration |
| **Released** | Monday, November 23, 2026 |
| **Due** | **TBD** |
| **Initial presentation** | Wednesday, December 2, 2026: web app and API |
| **Final demonstration** | Wednesday, December 16, 2026: web app, API and Flutter app |
| **Type** | Individual |

## Overview

In Week 4 your queue app got a memory: PostgreSQL in Docker, a schema designed from your requirements, and working create, read, update and delete. But it still asks the database simple questions, one table at a time, and only its own HTML pages can use its data.

**This activity covers two weeks of lecture notes in one build.** You make the database answer harder questions (Week 5), then open your app to other programs with a JSON API (Week 6). By the end:

1. **The staff dashboard loads in one query** that joins three tables, instead of one query per ticket.
2. **My place shows the real position in line** ("You are number 2 of 3"), computed by a window function.
3. **A reports page** answers questions your staff persona cares about, using aggregates, a CTE and a subquery.
4. **Call next is safe**: two staff members pressing it at the same moment never get the same ticket.
5. **An index makes the queue query faster**, and you prove it with `EXPLAIN ANALYZE`.
6. **A REST API** at `/api/v1/...` lets other apps join the queue, read tickets and change their status, with clear status codes and one error format.
7. **Tests prove it works**: a Postman collection tests every endpoint, and every endpoint is documented.

Keep these two questions in mind. Your app must answer both correctly, even when ten people tap at once: *the person waiting asks "what number am I?", and the staff member asks "who is next?"*

The API you build here is what your Flutter mobile app talks to in the next activity, so design it carefully. This activity ends with a plan for your **initial presentation on December 2**, which you build on for your **final demonstration on December 16**.

Each part ends with a **Checkpoint**. Do not move on until every box is true, and commit your work at each one. ClinicQ appears in the examples only to show the idea; use your own tables, columns, services and names.

### What you need

- Your Week 4 app, merged into `main` and tagged `week4`, in your **public** GitHub repository
- Your `docs/requirements.md` from Week 4 and your Week 3 personas
- Docker Desktop and your database from Week 4
- **Postman** (new this week), or a free alternative: Bruno, Insomnia, or the Thunder Client extension in VS Code
- About 10 to 12 hours spread across the week

### Before you start: install the software

| Software | Do I need it? | Get it from | Check that it works |
| --- | --- | --- | --- |
| **Postman** | **Yes, new this week** (or Bruno, Insomnia or Thunder Client) | postman.com/downloads | Open it and send `GET https://postman-echo.com/get` |
| Docker Desktop, Python, VS Code, Git, Chrome | Already installed | | `docker compose ps` shows your database as healthy |

Postman asks you to sign in. A free account is enough. If you would rather not make an account, use Bruno or Thunder Client; everything in this activity works the same way.

### Time plan

| Part | What you do | Time |
| --- | --- | --- |
| 0 | Get ready | 20 min |
| 1 | Plan your queries and endpoints | 45 min |
| 2 | Joins: the staff dashboard in one query | 1 h |
| 3 | Window function: position in line | 45 min |
| 4 | Reports: aggregates, a CTE and a subquery | 1.5 h |
| 5 | Transaction: call next safely | 45 min |
| 6 | Indexes and `EXPLAIN ANALYZE` | 1 h |
| 7 | The API: reading and errors | 1.5 h |
| 8 | The API: creating, changing and deleting | 1.5 h |
| 9 | Document and test the API | 1 h |
| 10 | Demo plan, report and submission | 1 h |

---

## Part 0: Get ready

**Goal:** a clean branch, your database running, and your API tool installed.

1. In your repository, create a GitHub issue:
   - **Title:** `Week 6: queries, reports and REST API`
   - **Description:** the requirement IDs from `docs/requirements.md` this activity covers. You will add to the list in Part 1.
   - **Labels:** `feature`, `Must` · **Milestone:** MVP
2. Branch from an up-to-date `main`, and start your database:

   ```
   git switch main
   git pull origin main
   git switch -c feature/week6-api
   docker compose up -d
   ```

3. Install Postman (or your chosen alternative) and send one request to check it works.

**Checkpoint 0**

- [X] The issue exists and you are on `feature/week6-api`.
- [X] `docker compose ps` shows your database as healthy, and your app still runs.
- [X] Postman (or an alternative) is installed.

---

## Part 1: Plan your queries and endpoints

**Goal:** decide what questions your database must answer and what your API will offer, **before** writing code. This plan becomes your documentation and your test list.

Create `docs/week6/plan.md` with two tables.

### 1a. The questions your app asks

List the questions your users need answered, who asks them, and which requirement each one serves. Include at least the ones this activity builds, and **at least one report your staff persona wants** (you named one in your Week 4 reflection):

| Question | Who asks | Requirement | Kind of query |
| --- | --- | --- | --- |
| Who is waiting, with their name and service? | Staff (persona: Nurse Lea) | FR-03 | JOIN of three tables |
| What number am I, out of how many? | Person waiting (Mika) | FR-02 | Window function |
| How many joined, were served, or left each day? | Staff | FR-07 | Aggregate with FILTER, in a CTE |
| Which services had tickets today, including ones with none? | Staff | FR-07 | LEFT JOIN with GROUP BY |
| Who has waited longer than average? | Staff | FR-03 | Scalar subquery |

### 1b. Your API endpoints

Design the table for your API. Use plural nouns, put the action in the HTTP method, and start every path with `/api/v1`. ClinicQ's version:

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List active services | 200 | | FR-01 |
| `GET /api/v1/tickets?status=waiting` | List tickets, filtered and paged | 200 | 400 | FR-03 |
| `POST /api/v1/tickets` | Join the queue | 201 | 400, 422 | FR-01 |
| `GET /api/v1/tickets/{id}` | One ticket with its position | 200 | 404 | FR-02 |
| `PATCH /api/v1/tickets/{id}` | Change status (call, serve, no-show, leave) | 200 | 404, 409, 422 | FR-04, FR-05 |
| `DELETE /api/v1/tickets/{id}` | Remove a mistaken ticket | 204 | 404 | FR-06 |
| `POST /api/v1/services/{id}/call-next` | Call the oldest waiting ticket for a service | 200 | 404, 409 | FR-03 |

**Make it yours:** add rows for your setting's own resource from your ERD (counters, barbers, priority lanes, staff assignments). It needs at least a list endpoint and one endpoint that changes data.

Update your issue with the requirement IDs, and in `docs/requirements.md` mark the requirements you will build in this activity as *This week*.

**Checkpoint 1**

- [X] `docs/week6/plan.md` has the questions table (including one report for your staff persona) and the endpoint table.
- [X] Every row is linked to a requirement ID.
- [X] Your endpoint table includes your setting's own resource.
- [X] Committed: `git commit -m "Plan Week 6 queries and API (#<issue>)"`

---

## Part 2: Joins: the staff dashboard in one query

**Goal:** the staff dashboard gets every ticket, name and service in **one** round trip to the database.

### 2a. See the problem first

In Week 4 the dashboard loads the tickets, then the template reads `t.user.name` and `t.service.name` for each row. Add `SQLALCHEMY_ECHO=1` to `.env`, restart Flask, join the queue three or four times, and open the dashboard. Count the `SELECT` statements printed in the terminal for **one** page load. With 30 people waiting it would be about 61 queries. This is called the **N+1 problem**.

### 2b. Write the join in SQL

Develop the query in psql first (`docker compose exec db psql -U yourapp`), then move it into Flask. Create `queries.py` next to `app.py`:

```python
"""SQL queries for the queue, written with text() and named parameters."""

from sqlalchemy import text

from models import Ticket, db

WAITING_LIST = text("""
    SELECT t.id,
           u.name  AS person,
           s.name  AS service,
           t.status,
           t.created_at
    FROM tickets t
    JOIN users u    ON u.id = t.user_id
    JOIN services s ON s.id = t.service_id
    WHERE t.status IN ('waiting', 'called')
      AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
    ORDER BY t.created_at, t.id
""")


def waiting_list(service_id=None):
    return db.session.execute(WAITING_LIST, {"service_id": service_id}).mappings().all()
```

What to notice:

- **`text()` with `:service_id`** sends the value separately from the SQL, as a bound parameter. Never build SQL with f-strings.
- **Aliases** (`t`, `u`, `s`) keep the query readable. Both `users` and `services` have a `name` column, so every column is qualified, and the output columns are renamed with `AS`.
- **`CAST(:service_id AS integer) IS NULL OR ...`** makes the service filter optional: pass `None` to get every service.
- **`ORDER BY t.created_at, t.id`**: `id` breaks ties, so the order never changes between page loads.
- **`.mappings().all()`** returns rows you can read like dictionaries, `row.person` in Python and `{{ row.person }}` in Jinja.

### 2c. Use it on the dashboard

Replace the query in your `staff_dashboard` route:

```python
from queries import waiting_list


@app.get("/staff")
def staff_dashboard():
    service_id = request.args.get("service_id", type=int)
    queue = waiting_list(service_id)
    return render_template(
        "staff.html", queue=queue, services=all_services(), selected=service_id
    )
```

In `staff.html`, change `{{ t.user.name }}` to `{{ t.person }}` and `{{ t.service.name }}` to `{{ t.service }}`. The other columns keep their names.

Reload the dashboard and count the `SELECT` statements again: there should be one for the queue (plus one for the service filter). Then check the join did not lose or repeat rows. In psql, `SELECT count(*) FROM tickets WHERE status IN ('waiting', 'called');` must equal the number of rows on the dashboard.

**Checkpoint 2**

- [X] `queries.py` has the join query, with named parameters and no f-strings.
- [X] The dashboard shows the same rows as before, using one query for the queue.
- [X] In `docs/week6/queries.md`, you recorded the number of `SELECT` statements before and after, and the row-count check.
- [X] Committed.

---

## Part 3: Window function: position in line

**Goal:** My place says "You are number 2 of 3", and the number is always right.

In Week 4 you counted the people ahead with `created_at <`. That breaks on ties: tickets created in the same transaction share the same `now()` value. A **window function** numbers the rows of each service's line without collapsing them. Add this to `queries.py`:

```python
POSITION = text("""
    WITH line AS (
        SELECT id,
               ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY created_at, id) AS position,
               COUNT(*)     OVER (PARTITION BY service_id)                         AS in_line
        FROM tickets
        WHERE status = 'waiting'
    )
    SELECT position, in_line FROM line WHERE id = :ticket_id
""")


def queue_position(ticket_id):
    """Return (position, in_line) for a waiting ticket, or (None, None) if it is not waiting."""
    row = db.session.execute(POSITION, {"ticket_id": ticket_id}).first()
    return (row.position, row.in_line) if row else (None, None)
```

What to notice:

- **`PARTITION BY service_id`** restarts the numbering for each service's line.
- **`ORDER BY created_at, id`** is first come, first served; `id` breaks ties.
- **`COUNT(*) OVER (...)`** adds the total in line to every row, without grouping.
- **Why the CTE?** `WHERE` runs before window functions. If you wrote `WHERE id = :ticket_id` in the same query, only one row would be left, and it would always be number 1. The CTE numbers every waiting ticket first, then the outer query picks one.

Now use it. Delete your Week 4 `people_ahead` helper, and update the `ticket` and `ticket_status` routes:

```python
@app.get("/queue/<int:ticket_id>")
def ticket(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    position, in_line = queue_position(t.id)
    return render_template(
        "ticket.html", ticket=t, service=t.service, position=position, in_line=in_line
    )


@app.get("/queue/<int:ticket_id>/status.json")
def ticket_status(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    position, in_line = queue_position(t.id)
    return {"status": t.status, "position": position, "in_line": in_line}
```

In `ticket.html`, show *"You are number {{ position }} of {{ in_line }} in line"* while the ticket is waiting, and *"You're next!"* when `position` is 1. **Update your Week 3 JavaScript** that refreshes My place every 10 seconds: it now reads `data.position` and `data.in_line` instead of `data.ahead`.

**Test it by hand** in two browser windows: join three times for the same service, open the third ticket's My place, then serve the first ticket from the dashboard. Within 10 seconds the third ticket should change from *3 of 3* to *2 of 2*.

**Checkpoint 3**

- [X] My place shows the position and the number in line, from the window function.
- [X] Positions are counted per service, and served or left tickets are not counted.
- [X] The auto-refresh still works with the new JSON fields.
- [X] Committed.

---

## Part 4: Reports: aggregates, a CTE and a subquery

**Goal:** a **Reports** page for staff that turns rows into answers.

### 4a. Daily summary: GROUP BY, FILTER and a CTE

```python
DAILY_SUMMARY = text("""
    WITH daily AS (
        SELECT (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
               COUNT(*)                                     AS joined,
               COUNT(*) FILTER (WHERE status = 'served')    AS served,
               COUNT(*) FILTER (WHERE status = 'no-show')   AS no_show,
               COUNT(*) FILTER (WHERE status = 'left')      AS left_queue
        FROM tickets
        GROUP BY 1
    )
    SELECT day, joined, served, no_show, left_queue,
           ROUND(100.0 * served / joined, 1) AS served_pct
    FROM daily
    ORDER BY day DESC
    LIMIT 7
""")


def daily_summary():
    return db.session.execute(DAILY_SUMMARY).mappings().all()
```

What to notice:

- **`GROUP BY`** collapses many rows into one row per day; **`COUNT(*) FILTER (WHERE ...)`** counts only matching rows, so one pass gives several numbers.
- **`AT TIME ZONE 'Asia/Manila'`** groups by the Philippine date. Times are stored in UTC, so without it a ticket at 7:30 AM Manila time would count as the day before.
- **The CTE** (`WITH daily AS (...)`) names the first step, and the outer query computes a percentage from it.
- **`100.0`, not `100`**: integer division in SQL truncates, so `55 / 64` would be `0`.

### 4b. Today by service: LEFT JOIN and an interval average

```python
SERVICES_TODAY = text("""
    SELECT s.name,
           COUNT(t.id) AS tickets,
           AVG(t.called_at - t.created_at) AS avg_wait
    FROM services s
    LEFT JOIN tickets t
           ON t.service_id = s.id
          AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
              = (now() AT TIME ZONE 'Asia/Manila')::date
    GROUP BY s.name
    ORDER BY tickets DESC, s.name
""")


def services_today():
    return db.session.execute(SERVICES_TODAY).mappings().all()
```

- **LEFT JOIN** keeps every service, even one with no tickets today, which an inner join would silently drop.
- **The date condition is in `ON`, not `WHERE`.** In `WHERE` it would remove the empty services and turn the left join back into an inner join. This is the most common report bug.
- **`COUNT(t.id)`** counts only real tickets (it skips the NULLs from the left join), while `COUNT(*)` would count 1 for an empty service.
- **`called_at - created_at`** is an interval, and `AVG` works on intervals directly. Services with no called tickets get `None`.

### 4c. A subquery: who has waited longer than average?

Add a column to your `WAITING_LIST` query from Part 2, right after `t.created_at`:

```sql
           t.created_at,
           t.created_at < now() - (
               SELECT AVG(called_at - created_at)
               FROM tickets
               WHERE called_at IS NOT NULL
           ) AS waiting_long
```

The inner query returns one value, the average wait, and the outer query compares each ticket with it. On the dashboard, show a **Waiting long** badge on rows where `t.waiting_long` is true. Until someone has been called, the average is NULL and no row is flagged.

### 4d. The Reports page

Add a route and a template:

```python
from queries import daily_summary, services_today


@app.get("/staff/reports")
def staff_reports():
    return render_template(
        "reports.html", days=daily_summary(), services=services_today()
    )
```

In `reports.html`, show two Bootstrap tables with captions: the last 7 days (day, joined, served, no-show, left, served %) and today by service (name, tickets, average wait in minutes, such as `{{ (s.avg_wait.total_seconds() // 60)|int }} min`, or a dash when it is `None`). Add **Reports** to the staff navigation, and show a friendly message when there are no tickets yet.

**Make it yours:** build the report your staff persona wants, from Part 1a. Use at least one of GROUP BY, HAVING, a CTE, or a subquery, and put it on the Reports page.

### 4e. Check the numbers by hand

A query that returns plausible numbers is not necessarily correct. Use a tiny dataset you can count: with your app, create **five tickets today**, serve two, and let one leave. Work out the expected numbers on paper first, then compare them with the Reports page. Record both in `docs/week6/queries.md`:

| Query | Expected (by hand) | Actual | Match? |
| --- | --- | --- | --- |
| Daily summary, today | joined 5, served 2, left 1, 40.0% | | |
| Today by service | Consultation 4, Dental 1, Records 0 | | |

**Checkpoint 4**

- [X] The Reports page shows the daily summary and today by service, and lists services with zero tickets.
- [X] The dashboard flags tickets waiting longer than average.
- [X] Your staff persona's own report is on the Reports page.
- [X] `docs/week6/queries.md` has the SQL of each query and the expected-versus-actual table, and every row matches.
- [X] Committed.

---

## Part 5: Transaction: call next safely

**Goal:** two staff members pressing **Call next** at the same moment get two different tickets.

### 5a. See the race

Your Week 4 Call next reads the oldest waiting ticket, then updates it. If two requests read before either one writes, both call the same person, and the next person is skipped. You can see it with two psql windows. Open psql in **two terminals** and run this in the first, one line at a time:

```sql
BEGIN;
SELECT id FROM tickets WHERE service_id = 1 AND status = 'waiting'
ORDER BY created_at, id LIMIT 1 FOR UPDATE;
```

Run the same two lines in the second terminal. It **waits**, because the first transaction has locked that row. Type `COMMIT;` in the first terminal and watch the second one continue. Run `COMMIT;` in the second terminal too.

Now repeat it with `FOR UPDATE SKIP LOCKED` at the end of the `SELECT` in both terminals. This time the second terminal does not wait: it **skips** the locked row and returns the **next** ticket. That is exactly what Call next needs.

### 5b. Use it in Flask

Add this to `queries.py`:

```python
def call_next(service_id):
    """Call the oldest waiting ticket for a service. Two staff can never get the same one."""
    stmt = (
        db.select(Ticket)
        .filter_by(service_id=service_id, status="waiting")
        .order_by(Ticket.created_at, Ticket.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    t = db.session.scalars(stmt).first()
    if t is None:
        return None
    t.status = "called"
    t.called_at = db.func.now()
    db.session.commit()
    return t
```

`with_for_update(skip_locked=True)` adds `FOR UPDATE SKIP LOCKED`, and `commit()` releases the lock. If anything fails before the commit, the transaction is rolled back and nothing changes.

Replace your Week 4 Call next route so it calls the next person **for one service**:

```python
from queries import call_next as call_next_ticket


@app.post("/staff/call-next")
def call_next():
    service_id = request.form.get("service_id", type=int)
    t = call_next_ticket(service_id) if service_id else None
    if t is None:
        flash("No one is waiting for that service.", "info")
    else:
        flash(f"Ticket #{t.id} called.", "info")
    return redirect(url_for("staff_dashboard", service_id=service_id))
```

On the dashboard, the Call next form sends the selected service in a hidden input: `<input type="hidden" name="service_id" value="{{ selected }}">`. When no service is selected, show one Call next button per service instead.

Keep transactions **short**: locks are held until `commit()`, so never wait for user input or call a slow outside service inside one.

**Make it yours:** find the same kind of race in your own setting, such as two people booking the last slot, two staff claiming the same counter, or two requests creating the same user. Describe it, and say which protects it: a row lock, a UNIQUE constraint, or both.

**Checkpoint 5**

- [X] Call next uses `with_for_update(skip_locked=True)` and calls the oldest waiting ticket for the chosen service.
- [X] `docs/week6/concurrency.md` shows the two-terminal test: what happened with `FOR UPDATE`, and what happened with `SKIP LOCKED`, with screenshots or copied output.
- [X] `concurrency.md` describes the race in your own setting and how your app prevents it.
- [X] Committed.

---

## Part 6: Indexes and `EXPLAIN ANALYZE`

**Goal:** add an index for the query your app runs most, and **measure** that it helps.

With 20 rows every query is instant, so you need realistic data first. **Do this part in your development database only**, and reset it at the end.

### 6a. Make enough data to measure

In psql, add 50 test users, then 200,000 tickets spread over 90 days across your services and users:

```sql
INSERT INTO users (name, email)
SELECT 'Test ' || n, 'test' || n || '@example.com'
FROM generate_series(1, 50) AS n
ON CONFLICT (email) DO NOTHING;

INSERT INTO tickets (user_id, service_id, status, created_at)
SELECT u.ids[1 + floor(random() * array_length(u.ids, 1))::int],
       s.ids[1 + floor(random() * array_length(s.ids, 1))::int],
       (ARRAY['waiting', 'served', 'served', 'served', 'served', 'served',
              'served', 'no-show', 'left', 'left'])[1 + floor(random() * 10)::int],
       now() - random() * INTERVAL '90 days'
FROM generate_series(1, 200000),
     (SELECT array_agg(id) AS ids FROM users) AS u,
     (SELECT array_agg(id) AS ids FROM services) AS s;

ANALYZE tickets;
```

This picks a random existing user and service for each ticket, so it works whatever your ids are. If your `tickets` table has other NOT NULL columns, add them to the `INSERT`. `ANALYZE` refreshes the statistics PostgreSQL uses to plan queries. Open your Reports page: it now has 90 days of data.

### 6b. Measure before

Run the query behind your waiting line with `EXPLAIN ANALYZE`, which runs it and shows the plan and the real time:

```sql
EXPLAIN ANALYZE
SELECT id FROM tickets
WHERE service_id = 2 AND status = 'waiting'
ORDER BY created_at, id;
```

Look for **`Seq Scan on tickets`** (PostgreSQL reads every row) and the **Execution Time**. Copy the whole output into `docs/week6/performance.md`.

### 6c. Add indexes with a migration

Primary keys and UNIQUE columns get an index automatically. **Foreign keys do not.** Add indexes for the queries you actually run. In `models.py`, add `Index` and `text` to the `sqlalchemy` import, then:

```python
user_id: Mapped[int] = mapped_column(
    ForeignKey("users.id", ondelete="RESTRICT"), index=True
)
```

and add two entries to the end of `Ticket.__table_args__`, after the CheckConstraint:

```python
(
    Index(
        "ix_tickets_waiting",
        "service_id",
        "created_at",
        postgresql_where=text("status = 'waiting'"),
    ),
)
(Index("ix_tickets_created_at", "created_at"),)
```

| Index | For which query | Why this shape |
| --- | --- | --- |
| `ix_tickets_user_id` | Joining tickets to users | Foreign keys are not indexed automatically |
| `ix_tickets_waiting` | The waiting line per service, and position in line | **Partial** (only waiting rows, so it stays small) and **composite** (equality column first, then the sort column) |
| `ix_tickets_created_at` | The daily summary | A range or grouping on a date |

Generate, **review**, and apply the migration, as in Week 4:

```
flask --app app db migrate -m "add ticket indexes"
flask --app app db upgrade
```

Check the script creates the three indexes, and that `ix_tickets_waiting` has `postgresql_where`. Never create indexes by hand in psql: a migration makes sure every copy of your app gets them.

### 6d. Measure after

Run the same `EXPLAIN ANALYZE` again. You should now see **`ix_tickets_waiting`** in the plan (an *Index Scan* or *Bitmap Index Scan*) and a lower execution time. Copy the output into `performance.md`, and write two or three sentences comparing the two plans. If the plan still says `Seq Scan`, the index is not helping that query: check the column order and the `WHERE` condition.

Indexes are not free. Each one takes disk space and makes every `INSERT` and `UPDATE` a little slower, so add them for queries you run, not for every column.

### 6e. Reset your development database

The 200,000 practice tickets have served their purpose. Rebuild your database from your migrations, as you practised in Week 4:

```
docker compose down -v
docker compose up -d
flask --app app db upgrade
flask --app app seed
```

**Checkpoint 6**

- [X] `docs/week6/performance.md` has the full `EXPLAIN ANALYZE` output before and after, and your comparison.
- [X] The after plan uses your index.
- [X] The indexes are in a committed migration, and the rebuild from scratch works.
- [X] Committed.

---

## Part 7: The API: reading and errors

**Goal:** other programs can read your services and tickets as JSON, and every error comes back in the same JSON shape.

So far Flask has returned HTML, which only a browser can use well. An API returns data instead. The rules (validation, queue order, allowed status changes) live **once** on the server, and every client gets the same behavior: your web pages, your Flutter app from the next activity, or a screen in the waiting room.

### 7a. A blueprint, one error format, and serializers

Create `api.py`. A **blueprint** groups the API routes under `/api/v1`, while sharing your models and queries:

```python
from flask import Blueprint, current_app, request, url_for
from sqlalchemy import func
from werkzeug.exceptions import HTTPException

from models import Service, Ticket, User, db
from queries import call_next, queue_position

api = Blueprint("api", __name__, url_prefix="/api/v1")


def problem(status, title, errors=None):
    """Every API error has the same shape: {"title": ..., "status": ..., "errors": {...}}."""
    body = {"title": title, "status": status}
    if errors:
        body["errors"] = errors
    return body, status


@api.errorhandler(HTTPException)
def http_error(e):
    return problem(e.code, e.name)


@api.app_errorhandler(404)
@api.app_errorhandler(405)
def routing_error(e):
    # A wrong URL or method never reaches the blueprint, so catch it app-wide
    # and answer in JSON only for API paths. Other pages keep Flask's HTML page.
    if request.path.startswith(api.url_prefix):
        return problem(e.code, e.name)
    return e


@api.errorhandler(Exception)
def server_error(e):
    db.session.rollback()
    current_app.logger.exception(e)
    return problem(500, "Something went wrong.")


def service_json(s):
    return {"id": s.id, "name": s.name, "avg_minutes": s.avg_minutes}


def ticket_json(t):
    position, in_line = queue_position(t.id)
    return {
        "id": t.id,
        "status": t.status,
        "service_id": t.service_id,
        "service": t.service.name,
        "position": position,
        "in_line": in_line,
        "created_at": t.created_at.isoformat(),
        "called_at": t.called_at.isoformat() if t.called_at else None,
    }
```

Register it in `app.py`, right after `migrate = Migrate(app, db)`:

```python
from api import api

app.register_blueprint(api)
```

What to notice:

- **One error format.** Without these handlers, a missing ticket in the API returns Flask's HTML error page, which a mobile app cannot read. The `500` handler logs the real error for you and sends the client a short message, never a stack trace or SQL.
- **One serializer per resource.** `ticket_json` decides exactly which fields leave the server. Never return a model object or every column: later you might add a column, such as a password hash, that must never be shared.
- **Dates as ISO 8601 strings** with a time zone (`2026-11-03T00:15:02+00:00`), because JSON has no date type.
- **snake_case keys** everywhere, matching Python and PostgreSQL.

### 7b. Read endpoints

```python
@api.get("/services")
def list_services():
    stmt = db.select(Service).filter_by(active=True).order_by(Service.name)
    return [service_json(s) for s in db.session.scalars(stmt)]


STATUSES = {"waiting", "called", "served", "no-show", "left"}


@api.get("/tickets")
def list_tickets():
    status = request.args.get("status", "waiting")
    if status not in STATUSES:
        return problem(400, f"Unknown status '{status}'.")
    limit = min(max(request.args.get("limit", 20, type=int), 1), 100)
    offset = max(request.args.get("offset", 0, type=int), 0)
    base = db.select(Ticket).filter_by(status=status)
    service_id = request.args.get("service_id", type=int)
    if service_id:
        base = base.filter_by(service_id=service_id)
    total = db.session.scalar(db.select(func.count()).select_from(base.subquery()))
    items = db.session.scalars(
        base.order_by(Ticket.created_at, Ticket.id).limit(limit).offset(offset)
    ).all()
    return {
        "items": [ticket_json(t) for t in items],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@api.get("/tickets/<int:ticket_id>")
def get_ticket(ticket_id):
    return ticket_json(db.get_or_404(Ticket, ticket_id))
```

- Returning a **dict or a list** from a view makes Flask send JSON with the right `Content-Type`.
- **Lists are always limited** (20 by default, 100 at most) and in a **stable order**, so paging never returns random pages. `total` lets an app show "page 2 of 5".
- The list wraps the items in an object, which leaves room to add fields later without breaking apps.
- Calling `queue_position` once per ticket in a list is another N+1 pattern. It is fine for a queue of this size; the window function from Part 3 could compute every position in one query if your lists grow.

Try them in your browser: `http://127.0.0.1:5000/api/v1/services`, `/api/v1/tickets`, `/api/v1/tickets/1`, `/api/v1/tickets/99999` (a JSON 404), and `/api/v1/tickets?status=nope` (a JSON 400).

**Checkpoint 7**

- [X] The three read endpoints return JSON, with the list filtered, limited and in a stable order.
- [X] A missing ticket, a wrong URL under `/api/v1`, and a wrong method all return JSON errors in the same shape.
- [X] Your HTML pages still show Flask's normal error pages.
- [X] Committed.

---

## Part 8: The API: creating, changing and deleting

**Goal:** apps can join the queue, change a ticket's status and delete a ticket through the API, with the same rules as your web pages.

### 8a. Create: POST returns 201 and Location

```python
def validate_ticket(data):
    errors = {}
    name = data.get("name")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
        errors["name"] = "Required, up to 80 characters."
    email = data.get("email")
    if not isinstance(email, str) or "@" not in email or len(email.strip()) > 120:
        errors["email"] = "Enter a valid email address."
    sid = data.get("service_id")
    if not isinstance(sid, int) or isinstance(sid, bool):
        errors["service_id"] = "Required integer."
    else:
        s = db.session.get(Service, sid)
        if s is None or not s.active:
            errors["service_id"] = "No such service."
    return errors


@api.post("/tickets")
def create_ticket():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")
    errors = validate_ticket(data)
    if errors:
        return problem(422, "Invalid ticket.", errors)
    email = data["email"].strip().lower()
    user = db.session.scalar(db.select(User).filter_by(email=email))
    if user is None:
        user = User(name=data["name"].strip(), email=email)
    t = Ticket(user=user, service_id=data["service_id"])
    db.session.add(t)
    db.session.commit()
    return ticket_json(t), 201, {"Location": url_for("api.get_ticket", ticket_id=t.id)}
```

- **`get_json(silent=True)`** returns `None` instead of crashing on a body that is not JSON, so you can answer **400**.
- **400 versus 422:** 400 when the request cannot be read at all; 422 when it is valid JSON but the values are wrong.
- **Collect every error** and return them keyed by field name, so an app can show each message next to the right input.
- `isinstance(sid, bool)` matters because in Python `True` is also an `int`.
- A service that does not exist is a **422** from your validator, never a **500** from the foreign key.
- The response is **(body, status, headers)**: the new ticket, `201 Created`, and a `Location` header pointing to it.

### 8b. Change: PATCH with the allowed status changes

```python
NEXT = {"waiting": {"called", "left"}, "called": {"served", "no-show", "waiting"}}


@api.patch("/tickets/<int:ticket_id>")
def update_ticket(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or "status" not in data:
        return problem(422, "Invalid change.", {"status": "Required."})
    new = data["status"]
    if new not in STATUSES:
        return problem(
            422, "Invalid change.", {"status": f"Must be one of {sorted(STATUSES)}."}
        )
    if new not in NEXT.get(t.status, set()):
        return problem(409, f"Cannot go from {t.status} to {new}.")
    t.status = new
    if new == "called":
        t.called_at = func.now()
    db.session.commit()
    return ticket_json(t)
```

`NEXT` is a small **state machine**: a waiting ticket can be called or leave; a called ticket can be served, marked no-show, or put back to waiting. Anything else is **409 Conflict**: the request is valid, but it contradicts the ticket's current state, such as serving a ticket that already left. This rule must live on the server, because anyone can skip your web page and send a request with Postman. Use the statuses and changes **your** setting needs.

### 8c. Delete, and call next

```python
@api.delete("/tickets/<int:ticket_id>")
def delete_ticket(ticket_id):
    db.session.delete(db.get_or_404(Ticket, ticket_id))
    db.session.commit()
    return "", 204


@api.post("/services/<int:service_id>/call-next")
def api_call_next(service_id):
    db.get_or_404(Service, service_id)
    t = call_next(service_id)
    if t is None:
        return problem(409, "No one is waiting for this service.")
    return ticket_json(t)
```

- **204 No Content** means success with an empty body.
- Call next is an **action**, not a field you set, so it gets its own `POST` path. It reuses the locking `call_next` from Part 5, so the API is just as safe as the web page.

**Make it yours:** add the endpoints for your setting's own resource from your Part 1 table, with a serializer, validation that returns 422, and the right status codes.

**Checkpoint 8**

- [X] `POST /api/v1/tickets` returns 201 with a `Location` header, 422 with field errors for bad values, and 400 for a body that is not JSON.
- [X] `PATCH` follows your allowed status changes and returns 409 for a change that is not allowed.
- [X] `DELETE` returns 204, then 404 if you try again.
- [X] Call next through the API uses the same locking query as the web page.
- [X] Your setting's own resource has a list endpoint and at least one endpoint that changes data.
- [X] Committed.

---

## Part 9: Document and test the API

**Goal:** anyone, including you when you build your Flutter app next, can use your API from its documentation, and tests prove it works.

### 9a. Document every endpoint

Create `docs/api.md` (not inside `week6`: you will keep it up to date all semester). Start with your endpoint table from Part 1, then add **one section per endpoint** with:

- the method and path, and what it does
- the parameters (path and query) and the request body, if any
- **one example request and response** for success, and one for an error

````markdown
### POST /api/v1/tickets

Join the queue.

**Body**

```json
{ "name": "Ana", "email": "ana@school.edu", "service_id": 1 }
```

**201 Created** · `Location: /api/v1/tickets/57`

```json
{ "id": 57, "status": "waiting", "service_id": 1, "service": "Consultation",
  "position": 4, "in_line": 4, "created_at": "2026-11-03T00:15:02+00:00", "called_at": null }
```

**422 Unprocessable**

```json
{ "title": "Invalid ticket.", "status": 422, "errors": { "service_id": "No such service." } }
```
````

Copy real responses from Postman, so the examples are exactly what your API returns. Add a link to `docs/api.md` in your `README.md`.

### 9b. A Postman collection with tests

In Postman:

1. Create a collection named after your app, and a collection variable `base_url` = `http://127.0.0.1:5000`. Use `{{base_url}}/api/v1/...` in every request.
2. Add **at least one success request and one failure request for every endpoint**, such as a 404, 409 or 422.
3. In each request's **Scripts → Post-response** tab (called **Tests** in older Postman versions), check the response. For example, for *Create ticket*:

   ```javascript
   pm.test("status is 201", () => pm.response.to.have.status(201));
   pm.test("returns a waiting ticket", () => {
     const body = pm.response.json();
     pm.expect(body.status).to.eql("waiting");
     pm.collectionVariables.set("ticket_id", body.id);
   });
   pm.test("has a Location header", () => pm.response.to.have.header("Location"));
   ```

   Saving the new id in `ticket_id` lets the next requests use `{{ticket_id}}`, so the collection runs as a story: create, read, call, serve, delete, then check the 404. For a failure request:

   ```javascript
   pm.test("status is 422", () => pm.response.to.have.status(422));
   pm.test("names the bad fields", () => {
     const errors = pm.response.json().errors;
     pm.expect(errors).to.have.property("email");
   });
   ```

4. Order the requests so they work from top to bottom, then run the whole collection with **Run collection** (the Collection Runner). Every test must pass. Take a screenshot of the results.
5. **Export** the collection (⋯ → Export → Collection v2.1) and commit it as `docs/week6/<yourapp>.postman_collection.json`, so your instructor can import and run it.

If you use Bruno, Insomnia or Thunder Client, do the same steps with its own test feature, and commit its export.

**Checkpoint 9**

- [X] `docs/api.md` documents every endpoint with a success and an error example, and `README.md` links to it.
- [X] The exported Postman collection is committed, has a success and a failure request for every endpoint, and every test passes in the Collection Runner.
- [X] Committed.

---

## Part 10: Demo plan, report and submission

### 10a. Plan your initial presentation

You present twice:

- On **Wednesday, December 2**, your **initial presentation** shows the web app and API from this activity.
- On **Wednesday, December 16**, your **final demonstration** shows everything you have built: the web app, the API, and the small Flutter app from the next activity.

In `docs/week6/demo-plan.md`, write a plan for your **7-minute** initial presentation. For December 16 you add 2 to 3 minutes for your Flutter app, plus any fixes from the feedback you get on December 2:

| Time | Part | What you will show |
| --- | --- | --- |
| 1 min | **Problem** | Your setting, your personas, the problem, and your MVP |
| 2 min | **User flow** | Join the queue on a phone-width screen, see My place, then call and serve as staff |
| 1 min | **Data** | Your ERD, a row in psql, and your Reports page |
| 2 min | **API** | Run your Postman collection, then send one request that must fail (a 422 or 409) |
| 1 min | **Code** | One route or query, explained in your own words |

Under the table, write:

- **Your failure plan:** start Docker and seed your data **before** your turn, and keep screenshots ready in case the network fails.
- **Your answers** to the questions you are most likely to get. Practise saying them aloud:
  - *Data:* Why these tables and keys? What happens on delete?
  - *Queries:* Walk me through this join. Where is your index used?
  - *Concurrency:* What if two users do this at the same moment?
  - *API design:* Why this status code? Why PATCH and not PUT?
  - *Validation:* What stops bad data if someone skips your form?
  - *Process:* Show the issue, branch and pull request for this feature.

Rehearse it at least once with a timer.

### 10b. Write your report in your repository

Write a short report in Markdown at `docs/week6/report.md` on your `feature/week6-api` branch. Put screenshots in `docs/week6/screenshots/` and show them with relative links, such as `![Reports page](screenshots/reports.png)`.

Report sections, using `##` headings:

1. **Title details:** your app's name, setting, full name, student ID, section, date, and the **link to your pull request**
2. **Plan:** a short summary of `plan.md`, with links to it and to `docs/api.md`
3. **Queries:** for the join, the window function, the two reports, the subquery and your persona's report: the SQL, a screenshot of where it appears in the app, and the requirement it serves
4. **Correctness:** the expected-versus-actual table from Part 4
5. **Concurrency:** the two-terminal test, and the race in your own setting
6. **Performance:** the before and after `EXPLAIN ANALYZE` plans, the times, and what changed
7. **API:** your endpoint table, and a screenshot of one success and one error response
8. **Tests:** a screenshot of the Postman Collection Runner results
9. **Reflection:** what was hardest, and one thing you would change in your API before your Flutter app starts using it in the next activity
10. **Declaration:** any AI tools or outside sources you used and what for. Write "None" if you used none.

Commit it: `git commit -m "Add Week 6 report (#<issue>)"`. Then open your branch on GitHub and check that every heading, table, code block and screenshot displays correctly.

### 10c. Open and merge your pull request, then submit the link

1. Push your branch: `git push -u origin feature/week6-api`
2. Open a pull request into `main`.
   - **Title:** `Week 6: queries, reports and REST API for <YourApp>`
   - **Description:** `Closes #<issue>`, the requirement IDs covered, a screenshot of the Reports page, and the Postman Collection Runner results.
3. Review your own diff on GitHub. Make sure there is **no `.env`**, no `.venv/` and no `__pycache__/`, and that the new migration, `docs/api.md` and the Postman collection **are** there.
4. **Merge** the pull request into `main`, then tag it:

   ```
   git switch main
   git pull origin main
   git tag week6
   git push origin week6
   ```

5. **Submit on MOLE.** In the **Week 6 assignment on MOLE**, submit the link to your report at the `week6` tag:

   ```
   https://github.com/<your-username>/<your-repo>/blob/week6/docs/week6/report.md
   ```

   Open the link in a private (incognito) browser window first. If it shows a 404 there, your repository is still private.

**Checkpoint 10 (submission)**

- [X] `docs/week6/demo-plan.md` has your 7-minute plan for the web and API part, your failure plan and practised answers.
- [X] `docs/week6/report.md` is in your repository and displays correctly on GitHub.
- [X] The requirements you built are marked *Built (Week 6)* in `docs/requirements.md`.
- [X] Your pull request is **merged** into `main` and tagged `week6`.
- [X] Your repository is public, and the report link opens in a private browser window.
- [X] The link to your report at the `week6` tag is submitted to the **Week 6 assignment on MOLE** before the due date.

---

## Five mistakes to avoid this week

| Mistake | What happens | Fix |
| --- | --- | --- |
| A condition on the right table of a LEFT JOIN in `WHERE` | Rows with no match disappear; it acts like an INNER JOIN | Move the condition into `ON` |
| Integer division | `55 / 64` returns `0` | `100.0 * served / joined` |
| No tiebreaker in `ORDER BY` | Positions change between page loads | Add `id` as the last sort key |
| Read, then write, without a lock | Two staff call the same person | `FOR UPDATE SKIP LOCKED`, or a constraint |
| Returning 200 with an error message, or an HTML error page from the API | Apps think it worked, or cannot read the error | The right 4xx or 5xx code, in your one JSON error format |

## What your repository should look like

```
your-repo/
├── app.py
├── api.py                    # new: the REST API blueprint
├── queries.py                # new: SQL queries with text()
├── models.py                 # now with indexes
├── compose.yaml
├── .env.example
├── requirements.txt
├── README.md                 # links to docs/requirements.md and docs/api.md
├── migrations/versions/
│   ├── …_initial_tables.py
│   ├── …_add_services_active.py
│   └── …_add_ticket_indexes.py
├── templates/                # now with reports.html
├── static/
└── docs/
    ├── requirements.md
    ├── api.md                # new: kept up to date all semester
    ├── week3/ …
    ├── week4/ …
    └── week6/
        ├── plan.md
        ├── queries.md
        ├── concurrency.md
        ├── performance.md
        ├── <yourapp>.postman_collection.json
        ├── test-output.txt
        ├── demo-plan.md
        ├── screenshots/
        └── report.md
```

## Rubric (100 points)

Each criterion is scored at one of four levels: **Exemplary** (100% of the points), **Proficient** (80%), **Developing** (60%), or **Beginning** (30% or less).

| Criterion | CLO | Points | Exemplary | Developing |
| --- | --- | --- | --- | --- |
| Queries and reports | 2 | 20 | Dashboard join in one query; window-function position per service with a tiebreaker; daily summary with FILTER and a CTE; LEFT JOIN report that keeps empty services; a subquery; the staff persona's own report; all in the app and checked by hand | Missing query types, wrong results, a LEFT JOIN that drops rows, or SQL built with f-strings |
| Transaction safety | 2 | 10 | Call next uses `FOR UPDATE SKIP LOCKED`; two-terminal test documented; the race in your own setting identified and prevented | No lock, or the test is missing |
| Indexes and performance | 2 | 10 | Realistic data; indexes added through a reviewed migration; before and after plans show the index used, with a clear comparison | No measurement, indexes created by hand, or plans missing |
| API endpoints | 3 | 20 | Blueprint under `/api/v1` with list, read, create, change, delete and call-next; correct methods and status codes; one serializer per resource; limited, stable lists; setting's own resource included | Missing endpoints, wrong methods or codes, whole models returned, or unlimited lists |
| Validation and error handling | 3 | 10 | Every input validated on the server; field-level 422 errors; 409 for disallowed status changes; one JSON error format for 400, 404, 405 and 500 | Errors returned with 200, HTML error pages from the API, or 500s from bad input |
| API documentation | 3 | 10 | `docs/api.md` documents every endpoint with parameters and real success and error examples; linked from the README | Endpoints missing, or no examples |
| Tests | 2 | 10 | Exported Postman collection with a success and a failure request for every endpoint, each with tests that check the status code and the response body, all passing in the Collection Runner | Tests missing or failing, or requests with no tests |
| GitHub workflow, report and demo plan | 2 | 10 | Public repository; issue, branch, regular commits, merged PR, `week6` tag; complete report and a rehearsed 7-minute demo plan; link submitted | Single commit, unmerged PR, missing report or demo plan, a private repository, or a broken link |
| **Total** | | **100** | | |

**Proficient** work is complete with minor gaps. **Beginning** work is missing, not working, or not your own.

## Initial presentation (December 2) and final demonstration (December 16)

**Every student** presents live twice, following the plan from Part 10a:

- **Wednesday, December 2, initial presentation:** your web app and API.
- **Wednesday, December 16, final demonstration:** your web app, API and Flutter app, with the feedback from December 2 addressed.

Your instructor will post the schedule and the rubric on MOLE. Both are graded separately from this activity.

For the part you build in this activity, both must show:

| Component | Evidence in the demo |
| --- | --- |
| Flask web application | Your main user flow, live, on the responsive pages from Week 3 |
| PostgreSQL database | Data that survives a restart, your ERD, and your migration history |
| CRUD features | Create, read, update and delete for your main entity, with validation errors |
| Documented REST endpoints | `docs/api.md`, and your Postman collection run with every test passing |
| Individual technical explanation | You explain your own code and answer questions about it |

The explanation is graded on **understanding**, not only on whether the app works. A smaller app you can explain well scores better than a large one you cannot.

## Academic integrity

This is **individual work**. You may discuss ideas with classmates, but your queries, API, tests, documentation and report must be your own. Code copied from ClinicQ without changing it for your setting, or from a classmate, will be scored as Beginning. The code snippets in this activity are a starting point you are expected to adapt. Declare any AI tool or outside source you used in your report.

## Checklist before you submit

- [X] `docs/week6/plan.md` has my questions and endpoint tables, linked to requirement IDs.
- [X] The staff dashboard uses one join query, and My place shows the position from a window function.
- [X] The Reports page has the daily summary, today by service, and my staff persona's report, checked by hand.
- [X] Call next uses `FOR UPDATE SKIP LOCKED`, and `concurrency.md` shows the test.
- [X] `performance.md` shows my index being used, before and after.
- [X] My API has list, read, create, change, delete and call-next endpoints, plus my setting's own resource.
- [X] Every API error is JSON in one format, with the right status code.
- [X] `docs/api.md` documents every endpoint with examples.
- [X] My Postman collection is exported and committed, and every test passes.
- [X] `demo-plan.md` has my 7-minute plan, and I have rehearsed it.
- [X] My pull request is merged into `main` and tagged `week6`.
- [X] `docs/week6/report.md` is in my repository with my PR link at the top, and I submitted its `week6` link on MOLE.
