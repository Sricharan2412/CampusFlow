from datetime import datetime
from typing import Literal

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base

Role = Literal["student", "organizer"]
Status = Literal["draft", "published", "cancelled"]
Category = Literal["Technical", "Cultural", "Sports", "Workshop", "Seminar", "Hackathon"]


class Profile(Base):
    __tablename__ = "profiles"
    __table_args__ = (CheckConstraint("role IN ('student', 'organizer')", name="ck_profile_role"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[Role] = mapped_column(String(10))


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'published', 'cancelled')", name="ck_event_status"),
        CheckConstraint("capacity > 0", name="ck_event_capacity"),
        CheckConstraint("ends_at > starts_at", name="ck_event_schedule"),
        Index("ix_events_status_starts_at", "status", "starts_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    organizer_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(String(2000))
    category: Mapped[Category] = mapped_column(String(20))
    venue: Mapped[str] = mapped_column(String(120))
    # Stored as Vellore (IST) wall-clock time without tzinfo.
    starts_at: Mapped[datetime]
    ends_at: Mapped[datetime]
    capacity: Mapped[int]
    status: Mapped[Status] = mapped_column(String(10))


class SavedEvent(Base):
    __tablename__ = "saved_events"

    student_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), primary_key=True)
    saved_at: Mapped[datetime]


class Registration(Base):
    __tablename__ = "registrations"
    __table_args__ = (
        Index(
            "uq_registration_active", "event_id", "student_id",
            unique=True, sqlite_where=text("cancelled_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("profiles.id"), index=True)
    registered_at: Mapped[datetime]
    cancelled_at: Mapped[datetime | None]
