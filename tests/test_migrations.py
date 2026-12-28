from datetime import datetime

import pytest
from alembic import command
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from campusflow.db import make_engine
from campusflow.models import Event, Registration
from campusflow.seed import seed_events

STARTS = datetime(2027, 1, 20, 14, 0)


def test_migration_round_trip_matches_models(migration_config):
    command.upgrade(migration_config, "head")
    command.check(migration_config)
    command.downgrade(migration_config, "base")
    engine = make_engine(migration_config.attributes["db_path"])
    try:
        assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    finally:
        engine.dispose()
    command.upgrade(migration_config, "head")
    command.check(migration_config)


def make_event(**changes) -> Event:
    fields = {
        "organizer_id": "org-ieee-cs", "title": "Workshop", "description": "Demo",
        "category": "Workshop", "venue": "TT 413", "starts_at": STARTS,
        "ends_at": datetime(2027, 1, 20, 17, 0), "capacity": 2, "status": "published",
    }
    return Event(**fields | changes)


@pytest.mark.usefixtures("client")
def test_database_rejects_duplicate_active_registration(app):
    with Session(app.state.engine) as session:
        session.add(make_event(id=1))
        session.flush()
        first = Registration(event_id=1, student_id="22BCE1001", registered_at=STARTS)
        session.add(first)
        session.commit()

        with pytest.raises(IntegrityError) as error:
            session.add(Registration(event_id=1, student_id="22BCE1001", registered_at=STARTS))
            session.flush()
        assert "UNIQUE constraint failed: registrations.event_id, registrations.student_id" in str(
            error.value.orig
        )
        session.rollback()

        first.cancelled_at = STARTS
        session.add(Registration(event_id=1, student_id="22BCE1001", registered_at=STARTS))
        session.commit()


@pytest.mark.usefixtures("client")
@pytest.mark.parametrize("changes", [{"capacity": 0}, {"ends_at": STARTS}, {"status": "live"}])
def test_database_rejects_invalid_events(app, changes):
    with Session(app.state.engine) as session:
        session.add(make_event(**changes))
        with pytest.raises(IntegrityError, match="CHECK constraint failed"):
            session.flush()


def test_seed_events_once(app, client):
    now = datetime(2027, 1, 10, 9, 0)  # matches the clock override in conftest.py
    with Session(app.state.engine) as session:
        assert seed_events(session, now) is True
        assert seed_events(session, now) is False
    events = client.get("/events").json()
    assert len(events) == 5
    assert [event["starts_at"] for event in events] == sorted(event["starts_at"] for event in events)
    workshop = next(event for event in events if event["title"] == "Build APIs with FastAPI")
    assert workshop["seats_left"] == 1
    saved = client.get("/me/saved-events", headers={"X-Demo-User": "22BCE1001"}).json()
    assert [event["title"] for event in saved] == ["Classical Dance Night"]
