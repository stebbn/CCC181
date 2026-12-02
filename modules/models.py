from datetime import datetime

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    func,
    text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

db = SQLAlchemy()


class User(db.Model):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str | None] = mapped_column(String(254), unique=True)
    role: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true()
    )

    driver_tickets: Mapped[list["Ticket"]] = relationship(back_populates="driver")

    __table_args__ = (
        CheckConstraint("role IN ('driver', 'staff')", name="ck_users_role"),
    )


class Service(db.Model):
    __tablename__ = "services"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    completed_message: Mapped[str] = mapped_column(String(250))
    avg_minutes: Mapped[int] = mapped_column(
        Integer,
        default=10,
        server_default="10",
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true()
    )

    tickets: Mapped[list["Ticket"]] = relationship(back_populates="service")

    __table_args__ = (
        CheckConstraint("avg_minutes > 0", name="ck_services_avg_minutes"),
    )


class Ticket(db.Model):
    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    driver_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="RESTRICT"),
        index=True,
    )
    service_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("services.id", ondelete="RESTRICT"),
    )
    status: Mapped[str] = mapped_column(
        String(20),
        default="Waiting",
        server_default="Waiting",
    )
    is_priority: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    called_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    no_show_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    driver: Mapped["User"] = relationship(back_populates="driver_tickets")
    service: Mapped["Service"] = relationship(back_populates="tickets")
    items: Mapped[list["TicketItem"]] = relationship(
        back_populates="ticket",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('Waiting', 'Processing', 'Completed', 'No-Show', 'Left')",
            name="ck_tickets_status",
        ),
        CheckConstraint(
            """
            (status = 'Waiting'
                AND called_at IS NULL AND completed_at IS NULL
                AND no_show_at IS NULL AND left_at IS NULL)
            OR (status = 'Processing'
                AND called_at IS NOT NULL AND completed_at IS NULL
                AND no_show_at IS NULL AND left_at IS NULL)
            OR (status = 'Completed'
                AND called_at IS NOT NULL AND completed_at IS NOT NULL
                AND no_show_at IS NULL AND left_at IS NULL)
            OR (status = 'No-Show'
                AND called_at IS NULL AND completed_at IS NULL
                AND no_show_at IS NOT NULL AND left_at IS NULL)
            OR (status = 'Left'
                AND called_at IS NULL AND completed_at IS NULL
                AND no_show_at IS NULL AND left_at IS NOT NULL)
            """,
            name="tickets_status_timestamps_check",
        ),
        Index(
            "ix_tickets_waiting",
            "service_id",
            "created_at",
            "id",
            postgresql_where=text("status = 'Waiting'"),
        ),
        Index("ix_tickets_created_at", "created_at"),
    )


class TicketItem(db.Model):
    __tablename__ = "ticket_items"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    ticket_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tickets.id", ondelete="CASCADE"),
    )
    item_name: Mapped[str] = mapped_column(String(120))
    quantity: Mapped[int] = mapped_column(Integer)

    ticket: Mapped["Ticket"] = relationship(back_populates="items")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_ticket_items_quantity_positive"),
    )


""" el notas
CREATE TABLE users (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(254) UNIQUE,
    role VARCHAR(20) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT ck_users_role CHECK (role IN ('driver', 'staff'))
);

CREATE TABLE services (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(80) NOT NULL UNIQUE,
    completed_message VARCHAR(250) NOT NULL,
    avg_minutes INTEGER NOT NULL DEFAULT 10,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT ck_services_avg_minutes CHECK (avg_minutes > 0)
);

CREATE TABLE tickets (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    driver_id BIGINT NOT NULL
        REFERENCES users (id) ON DELETE RESTRICT,
    service_id BIGINT NOT NULL
        REFERENCES services (id) ON DELETE RESTRICT,
    status VARCHAR(20) NOT NULL DEFAULT 'Waiting',
    is_priority BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    called_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    no_show_at TIMESTAMPTZ,
    left_at TIMESTAMPTZ,
    CONSTRAINT ck_tickets_status
        CHECK (status IN ('Waiting', 'Processing', 'Completed', 'No-Show', 'Left')),
    CONSTRAINT tickets_status_timestamps_check CHECK (
        (status = 'Waiting'
            AND called_at IS NULL AND completed_at IS NULL
            AND no_show_at IS NULL AND left_at IS NULL)
        OR (status = 'Processing'
            AND called_at IS NOT NULL AND completed_at IS NULL
            AND no_show_at IS NULL AND left_at IS NULL)
        OR (status = 'Completed'
            AND called_at IS NOT NULL AND completed_at IS NOT NULL
            AND no_show_at IS NULL AND left_at IS NULL)
        OR (status = 'No-Show'
            AND called_at IS NULL AND completed_at IS NULL
            AND no_show_at IS NOT NULL AND left_at IS NULL)
        OR (status = 'Left'
            AND called_at IS NULL AND completed_at IS NULL
            AND no_show_at IS NULL AND left_at IS NOT NULL)
    )
);

CREATE TABLE ticket_items (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    ticket_id BIGINT NOT NULL
        REFERENCES tickets (id) ON DELETE CASCADE,
    item_name VARCHAR(120) NOT NULL,
    quantity INTEGER NOT NULL,
    CONSTRAINT ck_ticket_items_quantity_positive CHECK (quantity > 0)
);

CREATE INDEX ix_tickets_driver_id ON tickets (driver_id);
CREATE INDEX ix_tickets_created_at ON tickets (created_at);
CREATE INDEX ix_tickets_waiting
    ON tickets (service_id, created_at, id)
    WHERE status = 'Waiting';
"""
