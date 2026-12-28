from typing import Literal

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from .clock import from_campus_time
from .dependencies import Db, Now, Student, begin_write
from .models import Event, Registration
from .queries import EventId, Limit, Offset, count_registrations, is_active
from .schemas import RegistrationView

router = APIRouter(tags=["Registrations"])


def registration_view(registration: Registration, event: Event) -> RegistrationView:
    cancelled_at = registration.cancelled_at
    return RegistrationView(
        id=registration.id, event_id=event.id, event_title=event.title,
        event_status=event.status, event_starts_at=from_campus_time(event.starts_at),
        registered_at=from_campus_time(registration.registered_at),
        cancelled_at=None if cancelled_at is None else from_campus_time(cancelled_at),
    )


@router.post("/events/{event_id}/registration", status_code=201)
def register(event_id: EventId, session: Db, student: Student, now: Now) -> RegistrationView:
    begin_write(session)
    event = session.get(Event, event_id)
    if event is None or event.status == "draft":
        raise HTTPException(404, "Event not found")
    if event.status == "cancelled":
        raise HTTPException(409, "Event has been cancelled")
    if event.starts_at <= now:
        raise HTTPException(409, "Registration has closed; the event has started")
    duplicate = session.scalar(select(Registration.id).where(
        Registration.event_id == event_id, Registration.student_id == student.id, is_active,
    ))
    if duplicate is not None:
        raise HTTPException(409, "You are already registered for this event")
    if count_registrations(session, event_id) >= event.capacity:
        raise HTTPException(409, "Event is full")

    registration = Registration(event_id=event_id, student_id=student.id, registered_at=now)
    session.add(registration)
    session.commit()
    return registration_view(registration, event)


@router.delete("/events/{event_id}/registration")
def cancel_registration(
    event_id: EventId, session: Db, student: Student, now: Now,
) -> RegistrationView:
    begin_write(session)
    row = session.execute(
        select(Registration, Event)
        .join(Event, Event.id == Registration.event_id)
        .where(
            Registration.event_id == event_id, Registration.student_id == student.id, is_active,
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "You are not registered for this event")
    registration, event = row
    if event.status != "cancelled" and event.starts_at <= now:
        raise HTTPException(409, "The event has already started")
    registration.cancelled_at = now
    session.commit()
    return registration_view(registration, event)


@router.get("/me/registrations")
def list_my_registrations(
    session: Db,
    student: Student,
    state: Literal["active", "cancelled", "all"] = "active",
    limit: Limit = 25,
    offset: Offset = 0,
) -> list[RegistrationView]:
    statement = (
        select(Registration, Event)
        .join(Event, Event.id == Registration.event_id)
        .where(Registration.student_id == student.id)
    )
    if state == "active":
        statement = statement.where(is_active)
    if state == "cancelled":
        statement = statement.where(Registration.cancelled_at.is_not(None))
    rows = session.execute(
        statement.order_by(Event.starts_at, Registration.id).limit(limit).offset(offset)
    )
    return [registration_view(registration, event) for registration, event in rows]
