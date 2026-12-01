from flask import Blueprint, current_app, request
from sqlalchemy import func
from werkzeug.exceptions import HTTPException

from modules.models import Service, Ticket, db
from modules.queries import queue_position

api = Blueprint("api", __name__, url_prefix="/api/v1")

API_TO_DB_STATUS = {
    "waiting": "Waiting",
    "called": "Processing",
    "served": "Completed",
    "no-show": "No-Show",
    "left": "Left",
}
DB_TO_API_STATUS = {value: key for key, value in API_TO_DB_STATUS.items()}
STATUSES = frozenset(API_TO_DB_STATUS)


def problem(
    status: int, title: str, errors: dict[str, str] | None = None
) -> tuple[dict[str, object], int]:
    body: dict[str, object] = {"title": title, "status": status}
    if errors:
        body["errors"] = errors
    return body, status


@api.errorhandler(HTTPException)
def http_error(error: HTTPException):
    return problem(error.code or 500, error.name)


@api.app_errorhandler(404)
@api.app_errorhandler(405)
def routing_error(error: HTTPException):
    if request.path == api.url_prefix or request.path.startswith(
        f"{api.url_prefix}/"
    ):
        return problem(error.code or 500, error.name)
    return error


@api.errorhandler(Exception)
def server_error(error: Exception):
    db.session.rollback()
    current_app.logger.exception("Unhandled API exception: %s", error)
    return problem(500, "Something went wrong.")


def service_json(service: Service) -> dict[str, int | str]:
    return {
        "id": service.id,
        "name": service.name,
        "avg_minutes": service.avg_minutes,
    }


def ticket_json(ticket: Ticket) -> dict[str, int | str | None]:
    if ticket.status == "Waiting":
        position, in_line = queue_position(ticket.id)
    else:
        position, in_line = None, None
    return {
        "id": ticket.id,
        "status": DB_TO_API_STATUS[ticket.status],
        "service_id": ticket.service_id,
        "service": ticket.service.name,
        "position": position,
        "in_line": in_line,
        "created_at": ticket.created_at.isoformat(),
        "called_at": ticket.called_at.isoformat() if ticket.called_at else None,
    }


@api.get("/services")
def list_services():
    statement = (
        db.select(Service)
        .where(Service.is_active.is_(True))
        .order_by(Service.name)
    )
    return [service_json(service) for service in db.session.scalars(statement)]


@api.get("/tickets")
def list_tickets():
    status = request.args.get("status", "waiting")
    if status not in STATUSES:
        return problem(400, f"Unknown status '{status}'.")

    try:
        limit = int(request.args.get("limit", "20"))
        offset = int(request.args.get("offset", "0"))
        raw_service_id = request.args.get("service_id")
        service_id = int(raw_service_id) if raw_service_id is not None else None
    except ValueError:
        return problem(400, "limit, offset, and service_id must be integers.")

    limit = min(max(limit, 1), 100)
    offset = max(offset, 0)
    if service_id is not None and service_id < 1:
        return problem(400, "service_id must be a positive integer.")

    statement = db.select(Ticket).where(Ticket.status == API_TO_DB_STATUS[status])
    if service_id is not None:
        statement = statement.where(Ticket.service_id == service_id)

    total = db.session.scalar(
        db.select(func.count()).select_from(statement.subquery())
    ) or 0
    tickets = db.session.scalars(
        statement.order_by(Ticket.created_at, Ticket.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return {
        "items": [ticket_json(ticket) for ticket in tickets],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@api.get("/tickets/<int:ticket_id>")
def get_ticket(ticket_id: int):
    return ticket_json(db.get_or_404(Ticket, ticket_id))
