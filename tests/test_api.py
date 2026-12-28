from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event as sa_event, text

from campusflow.clock import campus_now
from campusflow.main import create_app

ORGANIZER = {"X-Demo-User": "org-ieee-cs"}
OTHER_ORGANIZER = {"X-Demo-User": "org-fine-arts"}
STUDENT = {"X-Demo-User": "22BCE1001"}
OTHER_STUDENT = {"X-Demo-User": "22BCE1002"}
THIRD_STUDENT = {"X-Demo-User": "23BIT0145"}
ALL_STUDENTS = ["22BCE1001", "22BCE1002", "23BIT0145", "23BEC0312", "21BME0088", "24BCE0420"]
EVENT = {
    "title": "FastAPI Workshop",
    "description": "Hands-on session on building REST APIs with FastAPI.",
    "category": "Workshop", "venue": "TT 413, Technology Tower",
    "starts_at": "2027-01-20T14:00:00+05:30", "ends_at": "2027-01-20T17:00:00+05:30",
    "capacity": 2,
}


def create_event(client, publish=True, headers=ORGANIZER, **changes) -> int:
    response = client.post("/organizer/events", headers=headers, json=EVENT | changes)
    assert response.status_code == 201, response.text
    event_id = response.json()["id"]
    if publish:
        response = client.post(f"/organizer/events/{event_id}/publish", headers=headers)
        assert response.status_code == 200, response.text
    return event_id


def set_now(app, value: datetime) -> None:
    app.dependency_overrides[campus_now] = lambda: value


def participants(client, event_id):
    response = client.get(f"/organizer/events/{event_id}/participants", headers=ORGANIZER)
    assert response.status_code == 200, response.text
    return response.json()


def test_profiles_permissions_and_swagger(client, migration_config):
    assert client.get("/profiles/me", headers=ORGANIZER).json()["role"] == "organizer"
    assert client.get("/profiles/me", headers=STUDENT).json() == {
        "id": "22BCE1001", "name": "Aarav Menon", "role": "student",
    }
    assert client.get("/profiles/me").status_code == 401
    assert client.get("/profiles/me", headers={"X-Demo-User": "nobody"}).status_code == 401
    assert client.post("/organizer/events", headers=STUDENT, json=EVENT).status_code == 403
    assert client.get("/organizer/events", headers=STUDENT).status_code == 403
    assert client.post("/events/1/registration", headers=ORGANIZER).status_code == 403
    assert client.put("/events/1/save", headers=ORGANIZER).status_code == 403
    assert client.get("/me/registrations", headers=ORGANIZER).status_code == 403
    assert client.get("/docs").status_code == 200
    spec = client.get("/openapi.json").json()
    assert spec["components"]["securitySchemes"]["APIKeyHeader"]["name"] == "X-Demo-User"
    assert spec["paths"]["/events/{event_id}/registration"]["post"]["security"] == [
        {"APIKeyHeader": []}
    ]

    db_path = migration_config.attributes["db_path"]
    with TestClient(create_app(db_path, demo_identity=False)) as disabled:
        assert disabled.get("/profiles/me", headers=ORGANIZER).status_code == 403
        assert disabled.get("/events").status_code == 200


def test_organizer_draft_publish_and_cancel(client):
    response = client.post("/organizer/events", headers=ORGANIZER, json=EVENT | {
        "starts_at": "2027-01-20T08:30:00Z", "ends_at": "2027-01-20T11:30:00Z",
    })
    assert response.status_code == 201
    draft = response.json()
    assert draft["status"] == "draft" and draft["organizer_id"] == "org-ieee-cs"
    assert draft["starts_at"] == "2027-01-20T14:00:00+05:30"
    assert draft["ends_at"] == "2027-01-20T17:00:00+05:30"
    assert (draft["registered_count"], draft["seats_left"]) == (0, 2)
    event_id, url = draft["id"], f"/organizer/events/{draft['id']}"

    assert client.get("/events").json() == []
    assert client.get(f"/events/{event_id}").status_code == 404
    assert client.post(f"/events/{event_id}/registration", headers=STUDENT).status_code == 404
    assert client.put(f"/events/{event_id}/save", headers=STUDENT).status_code == 404
    for method, path in (
        ("GET", url), ("PATCH", url), ("POST", f"{url}/publish"),
        ("POST", f"{url}/cancel"), ("GET", f"{url}/participants"),
    ):
        body = {"json": {"title": "Hijacked"}} if method == "PATCH" else {}
        assert client.request(method, path, headers=OTHER_ORGANIZER, **body).status_code == 404

    edited = client.patch(url, headers=ORGANIZER, json={"title": "  FastAPI Deep Dive ", "capacity": 50})
    assert edited.status_code == 200
    assert (edited.json()["title"], edited.json()["seats_left"]) == ("FastAPI Deep Dive", 50)
    published = client.post(f"{url}/publish", headers=ORGANIZER)
    assert published.status_code == 200 and published.json()["status"] == "published"
    assert [event["id"] for event in client.get("/events").json()] == [event_id]
    assert client.post(f"{url}/publish", headers=ORGANIZER).status_code == 409
    assert client.patch(url, headers=ORGANIZER, json={"title": "Too late"}).status_code == 409
    assert client.get("/organizer/events", headers=OTHER_ORGANIZER).json() == []

    cancelled = client.post(f"{url}/cancel", headers=ORGANIZER)
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    assert client.post(f"{url}/cancel", headers=ORGANIZER).status_code == 409
    assert client.post(f"{url}/publish", headers=ORGANIZER).status_code == 409
    assert client.get("/events").json() == []
    assert client.get(f"/events/{event_id}").json()["status"] == "cancelled"

    other_draft = create_event(client, publish=False)
    response = client.post(f"/organizer/events/{other_draft}/cancel", headers=ORGANIZER)
    assert response.json()["status"] == "cancelled"
    statuses = client.get("/organizer/events", params={"status": "cancelled"}, headers=ORGANIZER)
    assert len(statuses.json()) == 2
    assert client.get("/organizer/events", params={"status": "draft"}, headers=ORGANIZER).json() == []


@pytest.mark.parametrize(("changes", "detail"), [
    ({"starts_at": "2027-01-10T09:00:00+05:30"}, "starts_at must be in the future"),
    ({"starts_at": "2026-12-01T09:00:00+05:30"}, "starts_at must be in the future"),
    (
        {"starts_at": "2028-01-20T14:00:00+05:30", "ends_at": "2028-01-20T17:00:00+05:30"},
        "at most 365 days ahead",
    ),
    ({"ends_at": "2027-01-20T14:00:00+05:30"}, "ends_at must be after starts_at"),
    ({"ends_at": "2027-01-20T13:00:00+05:30"}, "ends_at must be after starts_at"),
    ({"ends_at": "2027-01-27T14:00:01+05:30"}, "longer than 7 days"),
])
def test_schedule_validation(client, changes, detail):
    response = client.post("/organizer/events", headers=ORGANIZER, json=EVENT | changes)
    assert response.status_code == 422
    assert detail in response.json()["detail"]


def test_invalid_requests(client, app):
    for changes in (
        {"starts_at": "2027-01-20T14:00:00"},  # no UTC offset
        {"starts_at": "not a date"},
        {"starts_at": "9999-12-31T23:00:00-05:00"},  # overflows when converted to IST
        {"capacity": 0}, {"capacity": 5001}, {"capacity": "many"},
        {"category": "Party"}, {"title": "  "}, {"venue": ""}, {"unknown": 1},
    ):
        response = client.post("/organizer/events", headers=ORGANIZER, json=EVENT | changes)
        assert response.status_code == 422, changes

    event_id = create_event(client, publish=False)
    url = f"/organizer/events/{event_id}"
    for changes in ({}, {"title": None}, {"ends_at": "2027-01-20T13:00:00+05:30"}):
        assert client.patch(url, headers=ORGANIZER, json=changes).status_code == 422, changes

    for params in (
        {"limit": 101}, {"limit": 0}, {"offset": -1}, {"from_date": "tomorrow"},
        {"from_date": "2027-02-01", "to_date": "2027-01-01"}, {"category": "Party"}, {"q": ""},
    ):
        assert client.get("/events", params=params).status_code == 422, params
    assert client.get("/events/0").status_code == 422
    assert client.get(f"/events/{2**63}").status_code == 422
    assert client.get("/events/999").status_code == 404
    assert client.get("/organizer/events/999", headers=ORGANIZER).status_code == 404
    assert client.post("/events/999/registration", headers=STUDENT).status_code == 404
    assert client.delete(f"/events/{event_id}/registration", headers=STUDENT).status_code == 404
    assert client.get("/me/registrations?state=everything", headers=STUDENT).status_code == 422

    set_now(app, datetime(2027, 1, 20, 14, 0))
    response = client.post(f"{url}/publish", headers=ORGANIZER)
    assert response.status_code == 409 and "already started" in response.json()["detail"]


def test_discover_search_and_filter_upcoming_events(client, app):
    workshop = create_event(client)
    dance = create_event(
        client, headers=OTHER_ORGANIZER, title="Classical Dance Night",
        description="Bharatanatyam and Kuchipudi performances.", category="Cultural",
        venue="Anna Auditorium", starts_at="2027-01-15T18:00:00+05:30",
        ends_at="2027-01-15T21:00:00+05:30", capacity=300,
    )
    create_event(client, publish=False, title="Unpublished Draft")
    cancelled = create_event(client, title="Cancelled Talk")
    assert client.post(f"/organizer/events/{cancelled}/cancel", headers=ORGANIZER).status_code == 200

    def ids(**params):
        response = client.get("/events", params=params)
        assert response.status_code == 200, response.text
        return [event["id"] for event in response.json()]

    assert ids() == [dance, workshop]
    assert ids(q="ANNA") == [dance]
    assert ids(q="bharatanatyam") == [dance]
    assert ids(q="fastapi") == [workshop]
    assert ids(q="%") == []
    assert ids(category="Cultural") == [dance]
    assert ids(category="Sports") == []
    assert ids(from_date="2027-01-16") == [workshop]
    assert ids(to_date="2027-01-15") == [dance]
    assert ids(from_date="2027-01-15", to_date="2027-01-15") == [dance]
    assert ids(limit=1, offset=1) == [workshop]

    for headers in (STUDENT, OTHER_STUDENT):
        assert client.post(f"/events/{workshop}/registration", headers=headers).status_code == 201
    assert ids(has_seats=True) == [dance]
    detail = client.get(f"/events/{workshop}").json()
    assert (detail["registered_count"], detail["seats_left"]) == (2, 0)

    set_now(app, datetime(2027, 1, 16, 9, 0))
    assert ids() == [workshop]


def test_save_and_unsave_events(client, app):
    event_id = create_event(client)
    later = create_event(
        client, title="Later Event",
        starts_at="2027-01-25T10:00:00+05:30", ends_at="2027-01-25T12:00:00+05:30",
    )

    def saved_ids():
        return [event["id"] for event in client.get("/me/saved-events", headers=STUDENT).json()]

    for target in (later, event_id, event_id):
        assert client.put(f"/events/{target}/save", headers=STUDENT).status_code == 204
    assert saved_ids() == [event_id, later]
    assert client.get("/me/saved-events", headers=OTHER_STUDENT).json() == []
    for _ in range(2):
        assert client.delete(f"/events/{later}/save", headers=STUDENT).status_code == 204
    assert saved_ids() == [event_id]

    assert client.post(f"/organizer/events/{event_id}/cancel", headers=ORGANIZER).status_code == 200
    assert [e["status"] for e in client.get("/me/saved-events", headers=STUDENT).json()] == ["cancelled"]
    assert client.put(f"/events/{event_id}/save", headers=STUDENT).status_code == 409
    assert client.put("/events/999/save", headers=STUDENT).status_code == 404
    set_now(app, datetime(2027, 1, 26, 9, 0))
    assert client.put(f"/events/{later}/save", headers=STUDENT).status_code == 409


def test_register_cancel_and_participants(client):
    event_id = create_event(client)
    url = f"/events/{event_id}/registration"
    response = client.post(url, headers=STUDENT)
    assert response.status_code == 201
    registration = response.json()
    assert registration == {
        "id": registration["id"], "event_id": event_id, "event_title": "FastAPI Workshop",
        "event_status": "published", "event_starts_at": "2027-01-20T14:00:00+05:30",
        "registered_at": "2027-01-10T09:00:00+05:30", "cancelled_at": None,
    }
    duplicate = client.post(url, headers=STUDENT)
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"] == "You are already registered for this event"
    assert client.post(url, headers=OTHER_STUDENT).status_code == 201
    full = client.post(url, headers=THIRD_STUDENT)
    assert full.status_code == 409 and full.json()["detail"] == "Event is full"

    listing = participants(client, event_id)
    assert listing | {"participants": []} == {
        "event_id": event_id, "capacity": 2, "registered_count": 2, "seats_left": 0,
        "cancelled_count": 0, "participants": [],
    }
    assert [(p["student_id"], p["name"]) for p in listing["participants"]] == [
        ("22BCE1001", "Aarav Menon"), ("22BCE1002", "Diya Raghavan"),
    ]
    assert client.get(f"/organizer/events/{event_id}/participants", headers=STUDENT).status_code == 403
    assert client.get("/organizer/events", headers=ORGANIZER).json()[0]["registered_count"] == 2

    cancelled = client.delete(url, headers=STUDENT)
    assert cancelled.status_code == 200
    assert cancelled.json() == registration | {"cancelled_at": "2027-01-10T09:00:00+05:30"}
    assert client.delete(url, headers=STUDENT).status_code == 404
    assert client.get("/me/registrations", headers=STUDENT).json() == []
    assert client.get("/me/registrations?state=cancelled", headers=STUDENT).json() == [cancelled.json()]

    assert client.post(url, headers=THIRD_STUDENT).status_code == 201
    listing = participants(client, event_id)
    assert (listing["registered_count"], listing["cancelled_count"]) == (2, 1)
    assert [p["student_id"] for p in listing["participants"]] == ["22BCE1002", "23BIT0145"]

    assert client.delete(url, headers=THIRD_STUDENT).status_code == 200
    again = client.post(url, headers=STUDENT)
    assert again.status_code == 201 and again.json()["id"] != registration["id"]
    assert len(client.get("/me/registrations?state=all", headers=STUDENT).json()) == 2

    assert client.post(f"/organizer/events/{event_id}/cancel", headers=ORGANIZER).status_code == 200
    assert client.get("/me/registrations", headers=STUDENT).json()[0]["event_status"] == "cancelled"
    response = client.post(url, headers=THIRD_STUDENT)
    assert response.status_code == 409 and response.json()["detail"] == "Event has been cancelled"


def test_registration_closes_when_event_starts(client, app):
    event_id = create_event(client)
    url = f"/events/{event_id}/registration"
    assert client.post(url, headers=STUDENT).status_code == 201
    set_now(app, datetime(2027, 1, 20, 14, 0))
    late = client.post(url, headers=OTHER_STUDENT)
    assert late.status_code == 409 and late.json()["detail"].startswith("Registration has closed")
    assert client.delete(url, headers=STUDENT).status_code == 409
    assert client.post(f"/organizer/events/{event_id}/cancel", headers=ORGANIZER).status_code == 409
    assert client.get("/events").json() == []
    assert participants(client, event_id)["registered_count"] == 1


def race(app, client, url, students):
    """Release every request at BEGIN IMMEDIATE together so they compete for the lock."""
    barrier = Barrier(len(students), timeout=10)

    def synchronize(_conn, _cursor, statement, _params, _ctx, _many):
        if statement == "BEGIN IMMEDIATE":
            barrier.wait()

    engine = app.state.engine
    sa_event.listen(engine, "before_cursor_execute", synchronize)
    try:
        with ThreadPoolExecutor(max_workers=len(students)) as pool:
            futures = [
                pool.submit(client.post, url, headers={"X-Demo-User": student})
                for student in students
            ]
            return [future.result() for future in futures]
    finally:
        sa_event.remove(engine, "before_cursor_execute", synchronize)


@pytest.mark.parametrize(
    ("capacity", "students", "conflict", "registered"),
    [
        (1, ["22BCE1001", "22BCE1002"], "Event is full", 1),
        (2, ["22BCE1001", "22BCE1001"], "You are already registered for this event", 1),
    ],
)
def test_simultaneous_registration_for_last_slot(client, app, capacity, students, conflict, registered):
    event_id = create_event(client, capacity=capacity)
    responses = race(app, client, f"/events/{event_id}/registration", students)
    assert sorted(response.status_code for response in responses) == [201, 409]
    rejected = next(response for response in responses if response.status_code == 409)
    assert rejected.json()["detail"] == conflict
    assert participants(client, event_id)["registered_count"] == registered


def test_many_students_race_for_limited_seats(client, app):
    event_id = create_event(client, capacity=2)
    responses = race(app, client, f"/events/{event_id}/registration", ALL_STUDENTS)
    assert sorted(response.status_code for response in responses) == [201] * 2 + [409] * 4
    assert {r.json()["detail"] for r in responses if r.status_code == 409} == {"Event is full"}
    listing = participants(client, event_id)
    assert (listing["registered_count"], listing["seats_left"]) == (2, 0)


def test_busy_writer_is_retryable(client, app):
    event_id = create_event(client)
    url = f"/events/{event_id}/registration"
    with app.state.engine.connect() as blocker:
        blocker.execute(text("BEGIN IMMEDIATE"))
        blocked = client.post(url, headers=STUDENT)
        assert blocked.status_code == 503
        assert blocked.headers["Retry-After"] == "1"
    assert client.post(url, headers=STUDENT).status_code == 201
