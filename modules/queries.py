from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import text

from modules.models import db

WAITING_LIST = text("""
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
    items: list[QueueItem] = field(default_factory=list)


def waiting_list(service_id: int | None = None) -> list[QueueTicket]:
    rows = db.session.execute(WAITING_LIST, {"service_id": service_id}).mappings()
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
            )
            tickets[ticket.id] = ticket
        if row.item_id is not None:
            ticket.items.append(
                QueueItem(item_name=row.item_name, quantity=row.quantity)
            )
    return list(tickets.values())


def queue_position(ticket_id):
    row = db.session.execute(POSITION, {"ticket_id": ticket_id}).first()
    return (row.position, row.in_line) if row else (None, None)
