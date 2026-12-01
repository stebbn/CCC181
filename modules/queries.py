from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import text

from modules.models import Service, Ticket, db

WAITING_LIST = text("""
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
""")

WAITING_COUNTS = text("""
    SELECT service_id, COUNT(*) AS waiting_count
    FROM tickets
    WHERE status = 'Waiting'
    GROUP BY service_id
""")

POSITION = text("""
    WITH line AS (
        SELECT id,
               ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY created_at, id) AS position,
               COUNT(*)     OVER (PARTITION BY service_id)                         AS in_line
        FROM tickets
        WHERE status = 'Waiting'
    )
    SELECT position, in_line FROM line WHERE id = :ticket_id
""")

DAILY_SUMMARY = text("""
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
""")

SERVICES_TODAY = text("""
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
""")

LEFT_BY_SERVICE_DAY = text("""
    SELECT (t.created_at AT TIME ZONE 'Asia/Manila')::date AS day,
           s.name AS service_name,
           COUNT(*) AS left_count
    FROM tickets t
    JOIN services s ON s.id = t.service_id
    WHERE t.status = 'Left'
    GROUP BY 1, s.id, s.name
    ORDER BY day DESC, s.name
""")


@dataclass
class QueuePerson:
    name: str


@dataclass
class QueueService:
    name: str


@dataclass
class QueueItem:
    item_name: str
    quantity: int


@dataclass
class QueueTicket:
    id: int
    driver: QueuePerson
    service: QueueService
    status: str
    created_at: datetime
    waiting_long: bool | None
    items: list[QueueItem] = field(default_factory=list)


def waiting_list(
    service_id: int | None = None, page_size: int = 25, offset: int = 0
) -> list[QueueTicket]:
    rows = db.session.execute(
        WAITING_LIST,
        {"service_id": service_id, "page_size": page_size, "offset": offset},
    ).mappings()
    tickets: dict[int, QueueTicket] = {}
    for row in rows:
        ticket = tickets.get(row.id)
        if ticket is None:
            ticket = QueueTicket(
                id=row.id,
                driver=QueuePerson(name=row.driver_name),
                service=QueueService(name=row.service_name),
                status=row.status,
                created_at=row.created_at,
                waiting_long=row.waiting_long,
            )
            tickets[ticket.id] = ticket
        if row.item_id is not None:
            ticket.items.append(
                QueueItem(item_name=row.item_name, quantity=row.quantity)
            )
    return list(tickets.values())


def waiting_counts_by_service() -> dict[int, int]:
    rows = db.session.execute(WAITING_COUNTS).mappings()
    return {row.service_id: row.waiting_count for row in rows}


def processing_service_ids() -> set[int]:
    return set(
        db.session.scalars(
            db.select(Ticket.service_id)
            .where(Ticket.status == "Processing")
            .distinct()
        ).all()
    )


def queue_position(ticket_id):
    row = db.session.execute(POSITION, {"ticket_id": ticket_id}).first()
    return (row.position, row.in_line) if row else (None, None)


def call_next(
    service_id: int | None = None, expected_ticket_id: int | None = None
) -> tuple[Ticket | None, bool]:
    with db.session.begin():
        if expected_ticket_id is not None:
            requested_service_id = db.session.scalar(
                db.select(Ticket.service_id).where(Ticket.id == expected_ticket_id)
            )
            if requested_service_id is None:
                return None, False
            if service_id is not None and service_id != requested_service_id:
                return None, False
            service_id = requested_service_id

        if service_id is None:
            return None, False

        service_id_found = db.session.scalar(
            db.select(Service.id)
            .where(Service.id == service_id)
            .with_for_update()
        )
        if service_id_found is None:
            return None, False

        processing_ticket_id = db.session.scalar(
            db.select(Ticket.id)
            .where(Ticket.service_id == service_id, Ticket.status == "Processing")
            .limit(1)
        )
        if processing_ticket_id is not None:
            return None, True

        ticket = db.session.scalars(
            db.select(Ticket)
            .where(Ticket.service_id == service_id, Ticket.status == "Waiting")
            .order_by(Ticket.created_at, Ticket.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).first()
        if ticket is None:
            return None, False
        if expected_ticket_id is not None and ticket.id != expected_ticket_id:
            return None, False
        ticket.status = "Processing"
        ticket.called_at = datetime.now(timezone.utc)
    return ticket, False


def daily_summary():
    return db.session.execute(DAILY_SUMMARY).mappings().all()


def services_today():
    return db.session.execute(SERVICES_TODAY).mappings().all()


def left_by_service_day():
    return db.session.execute(LEFT_BY_SERVICE_DAY).mappings().all()
