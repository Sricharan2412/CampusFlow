from datetime import date, datetime, time
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from .dependencies import Db, Now, Student
from .models import Category, Event, SavedEvent
from .queries import EventId, Limit, Offset, event_view, registered_count
from .schemas import EventView

router = APIRouter(tags=["Events"])


def visible_event(session: Session, event_id: int) -> Event:
    event = session.get(Event, event_id)
    if event is None or event.status == "draft":
        raise HTTPException(404, "Event not found")
    return event


@router.get("/events")
def list_events(
    session: Db,
    now: Now,
    q: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    category: Category | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    has_seats: bool = False,
    limit: Limit = 25,
    offset: Offset = 0,
) -> list[EventView]:
    """Upcoming published events, soonest first. Dates are inclusive IST calendar dates."""
    if from_date is not None and to_date is not None and from_date > to_date:
        raise HTTPException(422, "from_date must not be after to_date")
    statement = select(Event, registered_count).where(
        Event.status == "published", Event.starts_at > now,
    )
    if q is not None:
        statement = statement.where(or_(
            Event.title.icontains(q, autoescape=True),
            Event.description.icontains(q, autoescape=True),
            Event.venue.icontains(q, autoescape=True),
        ))
    if category is not None:
        statement = statement.where(Event.category == category)
    if from_date is not None:
        statement = statement.where(Event.starts_at >= datetime.combine(from_date, time.min))
    if to_date is not None:
        statement = statement.where(Event.starts_at <= datetime.combine(to_date, time.max))
    if has_seats:
        statement = statement.where(registered_count < Event.capacity)
    rows = session.execute(
        statement.order_by(Event.starts_at, Event.id).limit(limit).offset(offset)
    )
    return [event_view(event, count) for event, count in rows]


@router.get("/events/{event_id}")
def get_event(event_id: EventId, session: Db) -> EventView:
    row = session.execute(
        select(Event, registered_count).where(Event.id == event_id, Event.status != "draft")
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "Event not found")
    event, count = row
    return event_view(event, count)


@router.put("/events/{event_id}/save", status_code=204, tags=["Saved events"])
def save_event(event_id: EventId, session: Db, student: Student, now: Now) -> None:
    """Bookmark an upcoming event. Saving twice is harmless."""
    event = visible_event(session, event_id)
    if event.status != "published" or event.starts_at <= now:
        raise HTTPException(409, "Only upcoming published events can be saved")
    session.execute(
        insert(SavedEvent)
        .values(student_id=student.id, event_id=event_id, saved_at=now)
        .on_conflict_do_nothing()
    )
    session.commit()


@router.delete("/events/{event_id}/save", status_code=204, tags=["Saved events"])
def unsave_event(event_id: EventId, session: Db, student: Student) -> None:
    """Remove a bookmark. Removing a missing bookmark is harmless."""
    session.execute(delete(SavedEvent).where(
        SavedEvent.student_id == student.id, SavedEvent.event_id == event_id,
    ))
    session.commit()


@router.get("/me/saved-events", tags=["Saved events"])
def list_saved_events(
    session: Db, student: Student, limit: Limit = 25, offset: Offset = 0,
) -> list[EventView]:
    """Saved events in start order, including ones cancelled after saving."""
    rows = session.execute(
        select(Event, registered_count)
        .join(SavedEvent, SavedEvent.event_id == Event.id)
        .where(SavedEvent.student_id == student.id)
        .order_by(Event.starts_at, Event.id).limit(limit).offset(offset)
    )
    return [event_view(event, count) for event, count in rows]
