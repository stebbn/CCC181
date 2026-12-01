from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import text

from modules.models import Service, Ticket, db

WAITING_LIST = text("""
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
""")

WAITING_COUNTS = text("""
    SELECT service_id, COUNT(*) AS waiting_count
    FROM tickets
    WHERE status = 'Waiting'
    GROUP BY service_id
""")

POSITION = text("""
    WITH queue_positions AS (
        SELECT id,
               ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY created_at, id) AS position,
               COUNT(*)     OVER (PARTITION BY service_id)                         AS in_line
        FROM tickets
        WHERE status = 'Waiting'
    )
    SELECT position, in_line FROM queue_positions WHERE id = :ticket_id
""")

DAILY_SUMMARY = text("""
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
""")

SERVICES_TODAY = text("""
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
""")

LEFT_BY_SERVICE_DAY = text("""
    SELECT DATE(tickets.created_at AT TIME ZONE 'Asia/Manila') AS day,
           services.name AS service_name,
           COUNT(*) AS left_count
    FROM tickets
    JOIN services ON services.id = tickets.service_id
    WHERE tickets.status = 'Left'
    GROUP BY day, services.name
    ORDER BY day DESC, services.name
""")


@dataclass
class QueueItem:
    item_name: str
    quantity: int


@dataclass
class QueueTicket:
    id: int
    driver_name: str
    service_name: str
    status: str
    created_at: datetime
    waiting_long: bool | None
    items: list[QueueItem] = field(default_factory=list)


def waiting_list(
    service_id: int | None = None, page_size: int = 25, offset: int = 0
) -> list[QueueTicket]:

    rows = db.session.execute(
        WAITING_LIST,
        {
            "service_id": service_id,
            "page_size": page_size,
            "offset": offset,
        },
    ).mappings()
    tickets: dict[int, QueueTicket] = {}

    for row in rows:
        ticket = tickets.get(row.id)
        if ticket is None:
            ticket = QueueTicket(
                id=row.id,
                driver_name=row.driver_name,
                service_name=row.service_name,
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
            db.select(Ticket.service_id).where(Ticket.status == "Processing").distinct()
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
            db.select(Service.id).where(Service.id == service_id).with_for_update()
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
