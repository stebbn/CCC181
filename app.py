import os
import re
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from flask import Flask, abort, flash, redirect, render_template, request, url_for
from flask_migrate import Migrate
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload, selectinload

from modules.api import api
from modules.models import Service, TicketItem, User, db
from modules.models import Ticket as DatabaseTicket
from modules.queries import (
    call_next as call_next_ticket,
)
from modules.queries import (
    daily_summary,
    left_by_service_day,
    processing_service_ids,
    queue_position,
    services_today,
    waiting_counts_by_service,
    waiting_list,
)
from static.queue_types import *

load_dotenv()

app = Flask(__name__)
app.secret_key = "dev-only-change-me"
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ["DATABASE_URL"]
app.config["SQLALCHEMY_ECHO"] = os.environ.get("SQLALCHEMY_ECHO") == "1"

db.init_app(app)
migrate = Migrate(app, db)
app.register_blueprint(api)

PAGE_SIZE = 25


@app.route("/")
def index():
    total_tickets = db.session.scalar(
        db.select(func.count()).select_from(DatabaseTicket)
    )
    total_pages = max((total_tickets + PAGE_SIZE - 1) // PAGE_SIZE, 1)
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    page = min(page, total_pages)
    offset = (page - 1) * PAGE_SIZE
    tickets = db.session.scalars(
        db.select(DatabaseTicket)
        .options(joinedload(DatabaseTicket.driver))
        .order_by(DatabaseTicket.id.desc())
        .limit(PAGE_SIZE)
        .offset(offset)
    ).all()
    return render_template(
        "index.html",
        name="",
        tickets=tickets,
        page=page,
        total_pages=total_pages,
        ticket_count=total_tickets,
        page_start=offset + 1 if tickets else 0,
        page_end=offset + len(tickets),
    )


@app.get("/queue/<int:ticket_id>")
def ticket(ticket_id):
    t = db.session.get(DatabaseTicket, ticket_id)
    if t is None:
        abort(404)
    position, in_line = queue_position(t.id)
    return render_template(
        "ticket.html",
        ticket=t,
        service=t.service,
        position=position,
        in_line=in_line,
    )


@app.post("/queue/<int:ticket_id>/leave")
def leave_queue(ticket_id):
    t = db.session.get(DatabaseTicket, ticket_id)
    if t is None:
        abort(404)
    if t.status != "Waiting":
        abort(409)
    t.status = "Left"
    t.left_at = datetime.now(timezone.utc)
    db.session.commit()
    flash(f"Ticket #{ticket_id} has left the queue.", "success")
    return redirect(url_for("index"))


@app.post("/join")
def join():
    form = request.form
    name = form.get("name", "").strip()
    email = form.get("email", "").strip().lower()
    service_id = form.get("service_id", type=int)
    service: Service | None = (
        db.session.get(Service, service_id) if service_id else None
    )

    item_names = [item.strip() for item in form.getlist("items[]")]
    count_values = form.getlist("counts[]")
    count_values = (count_values + [""] * len(item_names))[: len(item_names)]
    item_quantities = []
    errors = {}

    if not name or len(name) > 120:
        errors["name"] = "Enter your name (up to 120 characters)."
    if (
        not email
        or len(email) > 254
        or re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) is None
    ):
        errors["email"] = "Enter a valid email address."
    if service is None or not service.is_active:
        errors["service_id"] = "Choose an active service."
    if not item_names or any(not item or len(item) > 120 for item in item_names):
        errors["items"] = "Enter an item name of up to 120 characters for each item."

    for value in count_values:
        try:
            quantity = int(value)
        except ValueError:
            quantity = 0
        if quantity < 1:
            errors["counts"] = (
                "Enter a whole-number quantity of at least 1 for each item."
            )
        item_quantities.append(quantity)

    if errors:
        flash("Please fix the highlighted fields.", "danger")
        return (
            render_template(
                "join.html",
                services=active_services(),
                form=form,
                errors=errors,
                item_values=item_names or [""],
                count_values=count_values or ["1"],
            ),
            400,
        )

    if service is None:
        abort(400)

    user: User | None = db.session.scalar(db.select(User).filter_by(email=email))
    if user is not None and (user.role != "driver" or not user.is_active):
        errors["email"] = "That email is not available for an active driver account."
        return (
            render_template(
                "join.html",
                services=active_services(),
                form=form,
                errors=errors,
                item_values=item_names or [""],
                count_values=count_values or ["1"],
            ),
            400,
        )

    if user is None:
        user = User()
        user.name = name
        user.email = email
        user.role = "driver"
        db.session.add(user)
    else:
        user.name = name

    ticket_record: DatabaseTicket = DatabaseTicket()
    ticket_record.driver = user
    ticket_record.service = service
    ticket_record.items = []
    for item_name, quantity in zip(item_names, item_quantities):
        ticket_item = TicketItem()
        ticket_item.item_name = item_name
        ticket_item.quantity = quantity
        ticket_record.items.append(ticket_item)
    db.session.add(ticket_record)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        app.logger.exception("Could not save a queue ticket")
        flash("Something went wrong saving your ticket. Please try again.", "danger")
        return (
            render_template(
                "join.html",
                services=active_services(),
                form=form,
                errors={},
                item_values=item_names or [""],
                count_values=count_values or ["1"],
            ),
            409,
        )
    return redirect(url_for("ticket", ticket_id=ticket_record.id))


@app.get("/join")
def join_form():
    return render_template(
        "join.html",
        services=active_services(),
        form={},
        item_values=[""],
        count_values=["1"],
    )


@app.get("/queue/<int:ticket_id>/status.json")
def ticket_status(ticket_id):
    t = db.session.get(DatabaseTicket, ticket_id)
    if t is None:
        abort(404)

    position, in_line = queue_position(t.id)
    return {
        "status": t.status,
        "position": position,
        "in_line": in_line,
        "completion_message": t.service.completed_message,
    }


# Staff ------------------------------------------------------------------------------------------------------------------------------------------


@app.get("/staff")
def staff_dashboard():
    service_id = request.args.get("service_id", type=int)
    counts_by_service = waiting_counts_by_service()
    waiting_count = (
        counts_by_service.get(service_id, 0)
        if service_id is not None
        else sum(counts_by_service.values())
    )
    processing_services = processing_service_ids()
    total_pages = max((waiting_count + PAGE_SIZE - 1) // PAGE_SIZE, 1)
    page = max(request.args.get("page", 1, type=int) or 1, 1)
    page = min(page, total_pages)
    offset = (page - 1) * PAGE_SIZE
    queue = waiting_list(service_id, PAGE_SIZE, offset)
    services = db.session.scalars(db.select(Service).order_by(Service.name)).all()
    waiting_by_service = {
        service.name: counts_by_service.get(service.id, 0) for service in services
    }

    current_ticket_query = db.select(DatabaseTicket).where(
        DatabaseTicket.status == "Processing"
    )
    if service_id is not None:
        current_ticket_query = current_ticket_query.where(
            DatabaseTicket.service_id == service_id
        )
    current_ticket = db.session.scalars(
        current_ticket_query.options(
            joinedload(DatabaseTicket.driver),
            joinedload(DatabaseTicket.service),
            selectinload(DatabaseTicket.items),
        )
        .order_by(DatabaseTicket.id)
        .limit(1)
    ).first()

    return render_template(
        "staff.html",
        queue=queue,
        services=services,
        selected=service_id,
        waiting_count=waiting_count,
        waiting_by_service=waiting_by_service,
        processing_services=processing_services,
        current_ticket=current_ticket,
        page=page,
        total_pages=total_pages,
        queue_offset=offset,
        page_start=offset + 1 if waiting_count else 0,
        page_end=min(offset + len(queue), waiting_count),
    )


@app.get("/staff/reports")
def staff_reports():
    return render_template(
        "reports.html",
        days=daily_summary(),
        services=services_today(),
        left_by_service=left_by_service_day(),
    )


@app.post("/staff/call-next")
def staff_call_next():
    service_id = request.form.get("service_id", type=int)
    if service_id is None:
        flash("Choose a service before calling next.", "warning")
        return redirect(url_for("staff_dashboard"))

    next_ticket, service_busy = call_next_ticket(service_id)
    if service_busy:
        flash("A ticket is already being served for this service.", "warning")
    elif next_ticket is None:
        flash("There are no waiting tickets for this service.", "info")
    else:
        flash(f"Ticket #{next_ticket.id} has been called.", "success")

    return redirect(url_for("staff_dashboard", service_id=service_id))


@app.post("/staff/tickets/<int:ticket_id>/<action>")
def staff_action(ticket_id, action):
    t = db.session.get(DatabaseTicket, ticket_id)
    if t is None:
        abort(404)

    now = datetime.now(timezone.utc)
    if action == "serve" and t.status == "Processing":
        t.status = "Completed"
        t.completed_at = now
    elif action == "no-show" and t.status == "Waiting":
        t.status = "No-Show"
        t.no_show_at = now
    else:
        abort(404)

    db.session.commit()
    flash(f"Ticket #{ticket_id} marked {t.status}.", "info")
    service_id = request.form.get("service_id", type=int)
    return redirect(url_for("staff_dashboard", service_id=service_id))


@app.post("/staff/tickets/<int:ticket_id>/delete")
def delete_ticket(ticket_id):
    t = db.session.get(DatabaseTicket, ticket_id)
    if t is None:
        abort(404)

    db.session.delete(t)
    db.session.commit()
    flash(f"Ticket #{ticket_id} was deleted.", "warning")
    return redirect(url_for("staff_dashboard"))


@app.get("/staff/services")
def services_list():
    return render_template("services.html", services=all_services())


@app.post("/staff/services")
def service_create():
    name = request.form.get("name", "").strip()
    completed_message = request.form.get("completed_message", "").strip()
    minutes = request.form.get("avg_minutes", type=int)
    if (
        not name
        or len(name) > 80
        or not completed_message
        or len(completed_message) > 250
        or not minutes
        or minutes <= 0
    ):
        flash(
            "Enter a service name (up to 80 characters), completion message "
            "(up to 250 characters), and positive average minutes.",
            "danger",
        )
        return redirect(url_for("services_list"))

    service = Service()
    service.name = name
    service.completed_message = completed_message
    service.avg_minutes = minutes
    db.session.add(service)
    try:
        db.session.commit()
        flash(f"Service “{name}” added.", "success")
    except IntegrityError:
        db.session.rollback()
        flash(f"A service named “{name}” already exists.", "danger")
    return redirect(url_for("services_list"))


@app.post("/staff/services/<int:service_id>/edit")
def service_edit(service_id):
    service = db.session.get(Service, service_id)
    if service is None:
        abort(404)

    name = request.form.get("name", "").strip()
    completed_message = request.form.get("completed_message", "").strip()
    minutes = request.form.get("avg_minutes", type=int)
    if (
        not name
        or len(name) > 80
        or not completed_message
        or len(completed_message) > 250
        or not minutes
        or minutes <= 0
    ):
        flash(
            "Enter a service name (up to 80 characters), completion message "
            "(up to 250 characters), and positive average minutes.",
            "danger",
        )
        return redirect(url_for("services_list"))

    service.name = name
    service.completed_message = completed_message
    service.avg_minutes = minutes
    service.is_active = request.form.get("active") == "on"
    try:
        db.session.commit()
        flash(f"Service “{name}” updated.", "success")
    except IntegrityError:
        db.session.rollback()
        flash(f"A service named “{name}” already exists.", "danger")
    return redirect(url_for("services_list"))


@app.post("/staff/services/<int:service_id>/delete")
def service_delete(service_id):
    service = db.session.get(Service, service_id)
    if service is None:
        abort(404)
    if service.tickets:
        flash(
            f"“{service.name}” has tickets, so it cannot be deleted. "
            "Turn it off instead.",
            "danger",
        )
        return redirect(url_for("services_list"))

    name = service.name
    db.session.delete(service)
    try:
        db.session.commit()
        flash(f"Service “{name}” deleted.", "warning")
    except IntegrityError:
        db.session.rollback()
        flash(
            f"“{name}” now has tickets, so it could not be deleted. "
            "Turn it off instead.",
            "danger",
        )
    return redirect(url_for("services_list"))


# Utils plz ---------------------------------------------------------------------------------------------------------------------------------------------------------
PH_TIME = timezone(timedelta(hours=8))


@app.template_filter("local")
def local_time(value: datetime | None) -> str:
    return value.astimezone(PH_TIME).strftime("%b %d, %I:%M %p") if value else ""


@app.cli.command("seed")
def seed():
    """Add the starting services if they are not there yet."""

    for name, completed_message in (
        (
            "To Check",
            "Your items have been checked and are ready for the next action.",
        ),
        ("To Ship", "Your items are ready to deliver."),
    ):
        exists = db.session.scalar(db.select(Service).filter_by(name=name))

        if exists is None:
            new_service = Service()
            new_service.name = name
            new_service.completed_message = completed_message
            db.session.add(new_service)

    db.session.commit()
    print("Services are ready.")


def all_services():
    return db.session.scalars(db.select(Service).order_by(Service.name)).all()


def active_services():
    statement = (
        db.select(Service).where(Service.is_active.is_(True)).order_by(Service.name)
    )
    return db.session.scalars(statement).all()


if __name__ == "__main__":
    app.run(debug=True)
