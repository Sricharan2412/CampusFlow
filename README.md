# CampusFlow | VIT Vellore Student Events

CampusFlow is a local university project for discovering, saving, and registering
for student events, and for clubs to manage those events. It uses FastAPI,
SQLAlchemy, SQLite, Alembic, and Pytest. It is not connected to VIT's live
systems; the seeded people are fictional and it should not hold real student data.

## Setup

Use Python 3.15 (tested with 3.15.0). Run the following in PowerShell from the project
directory. If VS Code already created and selected `.venv`, skip the first command.
The commands invoke that environment directly; activation is not required.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m campusflow.seed
.\.venv\Scripts\python.exe -m uvicorn campusflow.main:app --host 127.0.0.1 --port 8000
```

For running without tests, install `requirements.txt` instead. Keep the SQLite
database on a local disk; if this project is in a synced directory, set
`CAMPUSFLOW_DB_PATH` to an unsynced local path with an existing parent directory.

| Environment variable | Default | Meaning |
|---|---|---|
| `CAMPUSFLOW_DB_PATH` | `campusflow.db` | SQLite file, relative to the working directory unless absolute. The API, Alembic, and seeder share this setting. |
| `CAMPUSFLOW_DEMO_IDENTITY` | disabled | Set to `true` to enable the demo identity header on protected routes. The example environment enables it. |

Process environment variables take precedence over `.env`. Run `alembic upgrade head`
before starting the API after any schema change.

The seed command always ensures the demo profiles exist. It adds seven demo events
(five upcoming published, one draft, one cancelled) only when the events table is
empty, so it can be run repeatedly. Event dates are relative to the day you seed.

## Try it in Swagger

Open [Swagger UI](http://127.0.0.1:8000/docs) or the
[OpenAPI schema](http://127.0.0.1:8000/openapi.json).

Click **Authorize** and enter a seeded profile ID as the value for `X-Demo-User`.
Roles come from the stored profile, not from a role header.

| Profile ID | Name | Role |
|---|---|---|
| `22BCE1001` | Aarav Menon | Student (no registrations; one saved event) |
| `22BCE1002` | Diya Raghavan | Student |
| `23BIT0145` | Karthik Subramanian | Student |
| `23BEC0312` | Sneha Iyer | Student |
| `21BME0088` | Rohan Gupta | Student |
| `24BCE0420` | Ananya Reddy | Student |
| `org-ieee-cs` | IEEE Computer Society, VIT Chapter | Organizer |
| `org-fine-arts` | Fine Arts Club, VIT | Organizer |
| `org-sports` | VIT Sports Council | Organizer |

Suggested walkthrough:

1. Without authorizing, `GET /events` lists upcoming published events, soonest first.
   Try `q=anna`, `category=Workshop`, `from_date`/`to_date` (inclusive dates), or
   `has_seats=true`. The seeded "Build APIs with FastAPI" workshop has one seat left.
2. As `22BCE1001`, `PUT /events/{event_id}/save`, then `GET /me/saved-events`.
   `DELETE /events/{event_id}/save` unsaves. Both are safe to repeat.
3. `POST /events/{event_id}/registration` registers; repeat it to see `409`.
   `GET /me/registrations` shows active registrations (`state=cancelled` or `all`
   for history); `DELETE /events/{event_id}/registration` cancels.
4. As `org-ieee-cs`, `POST /organizer/events` creates a draft, for example:
   `{"title":"Git Basics","description":"Branches and pull requests.","category":"Workshop","venue":"SJT 304","starts_at":"2027-02-05T15:00:00+05:30","ends_at":"2027-02-05T17:00:00+05:30","capacity":40}`
   (pick a start date in the future). `PATCH` edits it while it is a draft.
5. `POST /organizer/events/{event_id}/publish` makes it visible to students;
   `POST /organizer/events/{event_id}/cancel` cancels it.
6. `GET /organizer/events` shows your events with registration counts, and
   `GET /organizer/events/{event_id}/participants` lists registered students.

### Rules

- Datetimes must include an offset (`+05:30` or `Z`); they are stored and returned
  in IST. An event must start in the future, at most 365 days ahead, end after it
  starts, and last no more than 7 days.
- Only drafts can be edited. Only drafts can be published. Events can be cancelled
  until they start. Organizers see only their own events; others' are `404`.
- Students can register for and save only upcoming published events. Registration
  and registration cancellation close when the event starts.
- Categories: `Technical`, `Cultural`, `Sports`, `Workshop`, `Seminar`, `Hackathon`.
- List endpoints accept `limit` (default 25, max 100) and `offset`.

Invalid input returns `422`; missing or unknown demo profiles return `401`; role
violations return `403`; duplicate registrations, full events, and invalid state
changes return `409`. Under sustained SQLite write contention the API can return
`503` with `Retry-After: 1`.

**Local demo only:** The header is not authentication. Anyone with access can
impersonate a demo profile. Keep the API on loopback; do not expose it on a
network or enable demo identity in a deployed service.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Tests use temporary SQLite databases created through Alembic and a fixed clock
(10 January 2027, 09:00 IST). They do not use your demo database. See
[DESIGN.md](DESIGN.md) for the architecture and [AI_USE.md](AI_USE.md) for the
AI assistance disclosure.
