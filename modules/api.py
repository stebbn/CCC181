import re
from dataclasses import dataclass
from datetime import datetime, timezone

from flask import Blueprint, abort, current_app, request, url_for
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from werkzeug.exceptions import HTTPException

from modules.models import Service, Ticket, User, db
from modules.queries import call_next, queue_position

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
NEXT = {
    "waiting": {"called", "left"},
    "called": {"served", "no-show", "waiting"},
}


@dataclass(frozen=True)
class ValidatedTicket:
    name: str
    email: str
    service: Service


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
    if request.path == api.url_prefix or request.path.startswith(f"{api.url_prefix}/"):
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


def validate_ticket(
    data: dict[str, object],
) -> tuple[ValidatedTicket | None, dict[str, str]]:

    errors: dict[str, str] = {}
    name = data.get("name")
    email = data.get("email")
    service_id = data.get("service_id")

    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80:
        errors["name"] = "Required, up to 80 characters."
    if (
        not isinstance(email, str)
        or len(email.strip()) > 120
        or re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email.strip()) is None
    ):
        errors["email"] = "Enter a valid email address."

    service: Service | None = None
    if not isinstance(service_id, int) or isinstance(service_id, bool):
        errors["service_id"] = "Required integer."
    else:
        service = db.session.get(Service, service_id)
        if service is None or not service.is_active:
            errors["service_id"] = "No such service."

    if errors:
        return None, errors

    assert isinstance(name, str)
    assert isinstance(email, str)
    assert service is not None
    return ValidatedTicket(name.strip(), email.strip().lower(), service), {}


@api.get("/services")
def list_services():
    statement = (
        db.select(Service).where(Service.is_active.is_(True)).order_by(Service.name)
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

    total = (
        db.session.scalar(db.select(func.count()).select_from(statement.subquery()))
        or 0
    )
    tickets = db.session.scalars(
        statement.order_by(Ticket.created_at, Ticket.id).limit(limit).offset(offset)
    ).all()
    return {
        "items": [ticket_json(ticket) for ticket in tickets],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@api.post("/tickets")
def create_ticket():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Body must be a JSON object.")

    validated, errors = validate_ticket(data)
    if errors:
        return problem(422, "Invalid ticket.", errors)
    assert validated is not None

    user = db.session.scalar(db.select(User).filter_by(email=validated.email))
    if user is not None and (user.role != "driver" or not user.is_active):
        return problem(
            422,
            "Invalid ticket.",
            {"email": "That email is not available for an active driver account."},
        )
    if user is None:
        user = User()
        user.name = validated.name
        user.email = validated.email
        user.role = "driver"
        db.session.add(user)
    else:
        user.name = validated.name

    ticket = Ticket()
    ticket.driver = user
    ticket.service = validated.service
    db.session.add(ticket)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        current_app.logger.exception("Could not save an API ticket")
        return problem(409, "The ticket could not be saved.")

    return (
        ticket_json(ticket),
        201,
        {"Location": url_for("api.get_ticket", ticket_id=ticket.id)},
    )


@api.patch("/tickets/<int:ticket_id>")
def update_ticket(ticket_id: int):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or "status" not in data:
        return problem(422, "Invalid change.", {"status": "Required."})

    new_status = data["status"]
    if not isinstance(new_status, str) or new_status not in STATUSES:
        return problem(
            422,
            "Invalid change.",
            {"status": f"Must be one of {sorted(STATUSES)}."},
        )

    if new_status == "called":
        ticket, service_busy = call_next(expected_ticket_id=ticket_id)
        if ticket is not None:
            return ticket_json(ticket)

        current_ticket = db.get_or_404(Ticket, ticket_id)
        current_status = DB_TO_API_STATUS[current_ticket.status]
        if new_status not in NEXT.get(current_status, set()):
            return problem(409, f"Cannot go from {current_status} to {new_status}.")
        if service_busy:
            return problem(409, "A ticket is already being served for this service.")
        return problem(409, "Only the next waiting ticket can be called.")

    with db.session.begin():
        ticket = db.session.scalar(
            db.select(Ticket).where(Ticket.id == ticket_id).with_for_update()
        )
        if ticket is None:
            abort(404)

        current_status = DB_TO_API_STATUS[ticket.status]
        if new_status not in NEXT.get(current_status, set()):
            return problem(409, f"Cannot go from {current_status} to {new_status}.")

        now = datetime.now(timezone.utc)
        if new_status == "served":
            ticket.status = API_TO_DB_STATUS[new_status]
            ticket.completed_at = now
        elif new_status == "no-show":
            ticket.status = API_TO_DB_STATUS[new_status]
            ticket.called_at = None
            ticket.no_show_at = now
        elif new_status == "waiting":
            ticket.status = API_TO_DB_STATUS[new_status]
            ticket.called_at = None
        else:
            ticket.status = API_TO_DB_STATUS[new_status]
            ticket.left_at = now

    return ticket_json(ticket)


@api.delete("/tickets/<int:ticket_id>")
def delete_ticket(ticket_id: int):
    db.session.delete(db.get_or_404(Ticket, ticket_id))
    db.session.commit()
    return "", 204


@api.post("/services/<int:service_id>/call-next")
def api_call_next(service_id: int):
    ticket, service_busy = call_next(service_id)
    if ticket is None:
        if db.session.get(Service, service_id) is None:
            abort(404)
        if service_busy:
            return problem(409, "A ticket is already being served for this service.")
        return problem(409, "No one is waiting for this service.")
    return ticket_json(ticket)


@api.get("/tickets/<int:ticket_id>")
def get_ticket(ticket_id: int):
    return ticket_json(db.get_or_404(Ticket, ticket_id))
