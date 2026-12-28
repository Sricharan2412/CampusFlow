"""Load demo profiles and realistic VIT events. Safe to run repeatedly."""

from datetime import datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from .clock import campus_now
from .db import database_path, make_engine
from .models import Event, Profile, Registration, SavedEvent

# Fictional people; club and venue names follow VIT Vellore campus naming.
PROFILES = [
    {"id": "22BCE1001", "name": "Aarav Menon", "role": "student"},
    {"id": "22BCE1002", "name": "Diya Raghavan", "role": "student"},
    {"id": "23BIT0145", "name": "Karthik Subramanian", "role": "student"},
    {"id": "23BEC0312", "name": "Sneha Iyer", "role": "student"},
    {"id": "21BME0088", "name": "Rohan Gupta", "role": "student"},
    {"id": "24BCE0420", "name": "Ananya Reddy", "role": "student"},
    {"id": "org-ieee-cs", "name": "IEEE Computer Society, VIT Chapter", "role": "organizer"},
    {"id": "org-fine-arts", "name": "Fine Arts Club, VIT", "role": "organizer"},
    {"id": "org-sports", "name": "VIT Sports Council", "role": "organizer"},
]

# days_ahead/start are relative to the seeding date so seeded events stay upcoming.
EVENTS = [
    {
        "organizer_id": "org-ieee-cs", "title": "Build APIs with FastAPI",
        "description": "Hands-on workshop on routing, validation, SQLAlchemy and testing. "
                       "Bring a laptop with Python installed.",
        "category": "Workshop", "venue": "TT 413, Technology Tower",
        "days_ahead": 5, "start": time(14, 0), "hours": 3, "capacity": 3, "status": "published",
        "registrations": ["22BCE1002", "23BIT0145"],
    },
    {
        "organizer_id": "org-sports", "title": "Inter-Hostel Badminton Tournament",
        "description": "Singles and doubles knockout rounds. Players must carry their VIT ID card.",
        "category": "Sports", "venue": "Indoor Sports Complex",
        "days_ahead": 3, "start": time(16, 0), "hours": 4, "capacity": 64, "status": "published",
        "registrations": ["21BME0088"],
    },
    {
        "organizer_id": "org-fine-arts", "title": "Classical Dance Night",
        "description": "Bharatanatyam, Kuchipudi and Kathak performances by Fine Arts Club members.",
        "category": "Cultural", "venue": "Anna Auditorium",
        "days_ahead": 9, "start": time(18, 30), "hours": 2.5, "capacity": 400,
        "status": "published", "registrations": ["23BEC0312"],
    },
    {
        "organizer_id": "org-ieee-cs", "title": "CodeSprint: 24-Hour Hackathon",
        "description": "Build a working prototype in teams of up to four. "
                       "Faculty mentors judge the demos on the final morning.",
        "category": "Hackathon", "venue": "SJT 701, Silver Jubilee Tower",
        "days_ahead": 12, "start": time(9, 0), "hours": 24, "capacity": 120,
        "status": "published", "registrations": ["22BCE1002", "24BCE0420"],
    },
    {
        "organizer_id": "org-ieee-cs", "title": "Research Paper Writing Seminar",
        "description": "How to structure, cite and submit a first IEEE conference paper.",
        "category": "Seminar", "venue": "Channa Reddy Auditorium",
        "days_ahead": 20, "start": time(10, 0), "hours": 2.5, "capacity": 250,
        "status": "published", "registrations": [],
    },
    {
        "organizer_id": "org-ieee-cs", "title": "Machine Learning Bootcamp",
        "description": "Draft: a full-day introduction to scikit-learn and model evaluation.",
        "category": "Technical", "venue": "SJT 512, Silver Jubilee Tower",
        "days_ahead": 30, "start": time(9, 30), "hours": 6, "capacity": 60,
        "status": "draft", "registrations": [],
    },
    {
        "organizer_id": "org-fine-arts", "title": "Open Mic Evening",
        "description": "Poetry, stand-up and acoustic sets. Cancelled due to venue maintenance.",
        "category": "Cultural", "venue": "Anna Auditorium Lawn",
        "days_ahead": 7, "start": time(18, 0), "hours": 2, "capacity": 150,
        "status": "cancelled", "registrations": [],
    },
]


def seed_profiles(session: Session) -> None:
    statement = insert(Profile).values(PROFILES)
    session.execute(statement.on_conflict_do_nothing(index_elements=[Profile.id]))
    session.commit()


def seed_events(session: Session, now: datetime) -> bool:
    """Add demo events once; returns False if any events already exist."""
    if session.scalar(select(func.count(Event.id))):
        return False
    for spec in EVENTS:
        starts_at = datetime.combine(now.date() + timedelta(days=spec["days_ahead"]), spec["start"])
        event = Event(
            organizer_id=spec["organizer_id"], title=spec["title"],
            description=spec["description"], category=spec["category"], venue=spec["venue"],
            starts_at=starts_at, ends_at=starts_at + timedelta(hours=spec["hours"]),
            capacity=spec["capacity"], status=spec["status"],
        )
        session.add(event)
        session.flush()
        session.add_all(
            Registration(event_id=event.id, student_id=student_id, registered_at=now)
            for student_id in spec["registrations"]
        )
        if spec["title"] == "Classical Dance Night":
            session.add(SavedEvent(student_id="22BCE1001", event_id=event.id, saved_at=now))
    session.commit()
    return True


def main() -> None:
    engine = make_engine(database_path())
    try:
        with Session(engine) as session:
            seed_profiles(session)
            added = seed_events(session, campus_now())
    finally:
        engine.dispose()
    print("Demo profiles ready: " + ", ".join(profile["id"] for profile in PROFILES))
    print("Demo events added." if added else "Events already exist; demo events not added.")


if __name__ == "__main__":
    main()
