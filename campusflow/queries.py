from typing import Annotated

from fastapi import Path, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .clock import from_campus_time
from .models import Event, Registration
from .schemas import EventView

SQLITE_MAX_INT = 2**63 - 1
EventId = Annotated[int, Path(gt=0, le=SQLITE_MAX_INT)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=SQLITE_MAX_INT)]

is_active = Registration.cancelled_at.is_(None)
registered_count = (
    select(func.count(Registration.id))
    .where(Registration.event_id == Event.id, is_active)
    .scalar_subquery()
)


def count_registrations(session: Session, event_id: int) -> int:
    return session.scalar(
        select(func.count(Registration.id)).where(Registration.event_id == event_id, is_active)
    ) or 0


def event_view(event: Event, registered: int) -> EventView:
    return EventView(
        id=event.id, organizer_id=event.organizer_id, title=event.title,
        description=event.description, category=event.category, venue=event.venue,
        starts_at=from_campus_time(event.starts_at), ends_at=from_campus_time(event.ends_at),
        capacity=event.capacity, status=event.status,
        registered_count=registered, seats_left=max(event.capacity - registered, 0),
    )
