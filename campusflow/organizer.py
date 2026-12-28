from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .clock import from_campus_time
from .dependencies import Db, Now, Organizer, begin_write
from .models import Event, Profile, Registration, Status
from .queries import (
    EventId, Limit, Offset, count_registrations, event_view, is_active, registered_count,
)
from .schemas import EventCreate, EventUpdate, EventView, Participant, ParticipantList

router = APIRouter(prefix="/organizer/events", tags=["Organizer"])
MAX_EVENT_LENGTH = timedelta(days=7)
MAX_DAYS_AHEAD = timedelta(days=365)


def check_schedule(starts_at: datetime, ends_at: datetime, now: datetime) -> None:
    if starts_at <= now:
        raise HTTPException(422, "starts_at must be in the future")
    if starts_at > now + MAX_DAYS_AHEAD:
        raise HTTPException(422, "Events can be scheduled at most 365 days ahead")
    if ends_at <= starts_at:
        raise HTTPException(422, "ends_at must be after starts_at")
    if ends_at - starts_at > MAX_EVENT_LENGTH:
        raise HTTPException(422, "An event cannot last longer than 7 days")


def owned_event(session: Session, event_id: int, organizer: Profile) -> Event:
    event = session.get(Event, event_id)
    # Other organizers' events are reported as missing rather than forbidden.
    if event is None or event.organizer_id != organizer.id:
        raise HTTPException(404, "Event not found")
    return event


@router.post("", status_code=201)
def create_event(payload: EventCreate, session: Db, organizer: Organizer, now: Now) -> EventView:
    """Create a draft. Drafts are hidden from students until published."""
    check_schedule(payload.starts_at, payload.ends_at, now)
    event = Event(organizer_id=organizer.id, status="draft", **payload.model_dump())
    session.add(event)
    session.commit()
    return event_view(event, 0)


@router.get("")
def list_my_events(
    session: Db,
    organizer: Organizer,
    status: Status | None = None,
    limit: Limit = 25,
    offset: Offset = 0,
) -> list[EventView]:
    statement = select(Event, registered_count).where(Event.organizer_id == organizer.id)
    if status is not None:
        statement = statement.where(Event.status == status)
    rows = session.execute(
        statement.order_by(Event.starts_at, Event.id).limit(limit).offset(offset)
    )
    return [event_view(event, count) for event, count in rows]


@router.get("/{event_id}")
def get_my_event(event_id: EventId, session: Db, organizer: Organizer) -> EventView:
    event = owned_event(session, event_id, organizer)
    return event_view(event, count_registrations(session, event_id))


@router.patch("/{event_id}")
def update_event(
    event_id: EventId, payload: EventUpdate, session: Db, organizer: Organizer, now: Now,
) -> EventView:
    """Edit a draft. Published and cancelled events are read-only."""
    begin_write(session)
    event = owned_event(session, event_id, organizer)
    if event.status != "draft":
        raise HTTPException(409, "Only draft events can be edited")
    changes = payload.model_dump(exclude_unset=True)
    check_schedule(
        changes.get("starts_at", event.starts_at), changes.get("ends_at", event.ends_at), now,
    )
    for field, value in changes.items():
        setattr(event, field, value)
    session.commit()
    return event_view(event, 0)


@router.post("/{event_id}/publish")
def publish_event(event_id: EventId, session: Db, organizer: Organizer, now: Now) -> EventView:
    begin_write(session)
    event = owned_event(session, event_id, organizer)
    if event.status != "draft":
        raise HTTPException(409, "Only draft events can be published")
    if event.starts_at <= now:
        raise HTTPException(409, "Cannot publish an event that has already started")
    event.status = "published"
    session.commit()
    return event_view(event, 0)


@router.post("/{event_id}/cancel")
def cancel_event(event_id: EventId, session: Db, organizer: Organizer, now: Now) -> EventView:
    """Cancel a draft or published event. Registrations are kept for the record."""
    begin_write(session)
    event = owned_event(session, event_id, organizer)
    if event.status == "cancelled":
        raise HTTPException(409, "Event is already cancelled")
    if event.starts_at <= now:
        raise HTTPException(409, "Cannot cancel an event that has already started")
    event.status = "cancelled"
    session.commit()
    return event_view(event, count_registrations(session, event_id))


@router.get("/{event_id}/participants")
def list_participants(event_id: EventId, session: Db, organizer: Organizer) -> ParticipantList:
    event = owned_event(session, event_id, organizer)
    rows = session.execute(
        select(Registration, Profile.name)
        .join(Profile, Profile.id == Registration.student_id)
        .where(Registration.event_id == event_id, is_active)
        .order_by(Registration.registered_at, Registration.id)
    ).all()
    cancelled = session.scalar(select(func.count(Registration.id)).where(
        Registration.event_id == event_id, Registration.cancelled_at.is_not(None),
    )) or 0
    return ParticipantList(
        event_id=event.id, capacity=event.capacity, registered_count=len(rows),
        seats_left=max(event.capacity - len(rows), 0), cancelled_count=cancelled,
        participants=[
            Participant(
                registration_id=registration.id, student_id=registration.student_id,
                name=name, registered_at=from_campus_time(registration.registered_at),
            )
            for registration, name in rows
        ],
    )
