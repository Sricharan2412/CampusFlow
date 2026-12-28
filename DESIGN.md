# CampusFlow design

## Architecture

- `main.py` creates the FastAPI app, wires routers, and owns the database engine.
- `dependencies.py` provides request-scoped sessions, demo role checks, the
  current IST time, and `begin_write` for SQLite write transactions.
- `events.py` serves public discovery and student saved events.
  `registrations.py` handles registering, cancelling, and a student's registrations.
  `organizer.py` handles draft editing, publishing, cancelling, and participant lists.
- `queries.py` holds shared query pieces (registration counts, ID and paging
  parameters). `clock.py` converts between client datetimes and stored IST.
- `models.py` defines SQLAlchemy tables, `schemas.py` defines Pydantic API
  contracts, and `migrations/` versions the database independently of startup.
- `seed.py` loads demo profiles and events.

A **profile** is a student or organizer. An **event** belongs to one organizer and
moves through `draft → published → cancelled` (a draft can also be cancelled
directly; nothing moves backwards). A **saved event** is a student bookmark with a
composite primary key, so saving twice is a no-op. A **registration** links a
student to an event; cancelling sets `cancelled_at` instead of deleting it, which
keeps history and cancellation counts.

## Time

Clients must send datetimes with an offset. They are converted to IST and stored
without tzinfo, because SQLite has no timezone-aware datetime type and every
user is in Vellore. Responses add the `+05:30` offset back. The current time
comes from a FastAPI dependency so tests can freeze or advance the clock.
Schedule rules are checked in one function, `check_schedule`, on create and on
edit (using the merged old and new values).

## Registration safety

There is no stored seat counter that can drift; seats left is capacity minus the
count of registrations with no `cancelled_at`.

Every route that reads state and then changes it starts with SQLite's
`BEGIN IMMEDIATE`, which takes the database's single writer lock before the
reads. Two students racing for the last seat therefore run one after another:
the second sees the first registration, gets `409 Event is full`, or receives a
retryable `503` if it waits past the 5-second busy timeout. The same ordering
prevents a registration from slipping in while an organizer cancels the event.
The checks run in a fixed order: event exists, not cancelled, not started, not
already registered, not full.

The database also enforces rules independently of the API: a partial unique
index allows only one active registration per student and event (re-registering
after cancelling is allowed), and check constraints require a positive capacity,
a valid status, and an end after the start. Capacity itself is enforced by the
serialized transaction rather than a database constraint; any code that inserts
registrations must use the same pattern. Foreign keys are enabled on every
connection.

## Demo boundaries

SQLite serializes writers, which keeps the demo simple but limits write
throughput. Search is a case-insensitive substring match on title, description,
and venue, not full-text search. Participant lists are not paginated (capacity is
capped at 5000). There is no real authentication, waitlist, email notification,
or attendance check-in, and organizers cannot transfer events or edit published
ones. A production rollout would need institutional login, real accounts and
permissions, and a review of privacy, auditing, and deployment.
