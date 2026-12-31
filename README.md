# Appointments API

[![CI](https://github.com/KlebersonDuarte/appointments-api/actions/workflows/ci.yml/badge.svg)](https://github.com/KlebersonDuarte/appointments-api/actions/workflows/ci.yml)

A **scheduling REST API** built with **Python, FastAPI and SQLAlchemy**. Professionals have working hours, clients book appointments, and the API guarantees that **nobody is ever double-booked**.

It is a good example of an API with real business rules, not just CRUD: working hours and days, slot grids, conflict detection for professionals *and* clients, availability calculation, cancellation rules, and protection against two people booking the same slot at the same instant.

Interactive documentation is generated automatically: open <http://localhost:8000/docs> (Swagger UI) or `/redoc`.

## What it does

- **Professionals** with working days, opening/closing times and a slot length (for example Monday-Friday, 09:00-12:00, 30-minute slots)
- **Clients** (unique email)
- **Availability**: which slots are still free on a given day
- **Appointments**: book, list with filters, cancel, complete
- **Ready for Kubernetes**: separate answers for "alive" and "ready", measurements for Prometheus and a published image
- Optional API key, pagination, search, consistent error format

## Run it

### With Docker

```bash
cp .env.example .env          # PowerShell: Copy-Item .env.example .env
# open .env and fill in POSTGRES_PASSWORD
docker compose up --build     # API + PostgreSQL on http://localhost:8000/docs
```

### Published image

Each change on `main` publishes the image that passed the tests, as `sha-<commit>`. Versions are published as `1.1.0`.

```bash
docker run --rm -p 8000:8000 ghcr.io/klebersonduarte/appointments-api:1.1.0
```

### Without Docker (SQLite, nothing else to install)

Requires Python 3.12+.

```bash
python -m venv .venv
source .venv/bin/activate              # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
uvicorn app.main:app --reload          # http://localhost:8000/docs
```

To use a `.env` file: `uvicorn app.main:app --reload --env-file .env`. The tables are created automatically on startup.

## Try it

```bash
# 1. a professional and a client
curl -X POST localhost:8000/professionals -H "Content-Type: application/json" \
  -d '{"name":"Dr. Ana Lima","specialty":"Cardiology","work_start":"09:00","work_end":"12:00"}'
curl -X POST localhost:8000/clients -H "Content-Type: application/json" \
  -d '{"name":"Carlos Souza","email":"carlos@example.com"}'

# 2. free slots on a Monday
curl "localhost:8000/professionals/1/availability?date=2026-10-19"

# 3. book one (local time, no time zone)
curl -X POST localhost:8000/appointments -H "Content-Type: application/json" \
  -d '{"professional_id":1,"client_id":1,"start":"2026-10-19T09:00"}'

# 4. the same slot again -> 409 SLOT_TAKEN
```

## Endpoints

If `API_KEY` is set, send it in the `X-API-Key` header on every route except `/health`, `/livez`, `/readyz` and the docs. In Swagger (`/docs`), click **Authorize** once and paste the key.

| Method | Route                                        | Description                                           |
| ------ | -------------------------------------------- | ----------------------------------------------------- |
| POST   | `/professionals`                             | Create a professional (`201`)                         |
| GET    | `/professionals`                             | List (`search`, `page`, `limit`)                      |
| GET    | `/professionals/{id}`                        | Get one                                               |
| PUT    | `/professionals/{id}`                        | Replace (schedule is locked while future appointments exist) |
| DELETE | `/professionals/{id}`                        | Delete (only if they have no appointments)            |
| GET    | `/professionals/{id}/availability?date=`     | Free slots of a day                                   |
| POST   | `/clients`                                   | Create a client (`409` if the email exists)           |
| GET    | `/clients`                                   | List (`search`, `page`, `limit`)                      |
| GET    | `/clients/{id}`                              | Get one                                               |
| POST   | `/appointments`                              | Book an appointment (`201`)                           |
| GET    | `/appointments`                              | List with filters: `professional_id`, `client_id`, `status`, `date_from`, `date_to`, `page`, `limit` |
| GET    | `/appointments/{id}`                         | Get one                                               |
| POST   | `/appointments/{id}/cancel`                  | Cancel (frees the slot)                               |
| POST   | `/appointments/{id}/complete`                | Mark as completed                                     |
| GET    | `/health`                                    | API and database check                                |
| GET    | `/readyz`                                    | Same check: can this copy receive requests?           |
| GET    | `/livez`                                     | Is the process running? Never asks the database       |

Lists answer `{ "items": [...], "page": 1, "limit": 20, "total": 57, "pages": 3 }`, ordered by name (people) or start time (appointments).

### Booking an appointment

```json
POST /appointments
{ "professional_id": 1, "client_id": 1, "start": "2026-10-19T09:00", "notes": "First visit" }
```

```json
201 Created
{
  "id": 1, "professional_id": 1, "client_id": 1,
  "start": "2026-10-19T09:00:00", "end": "2026-10-19T09:30:00",
  "status": "scheduled", "notes": "First visit",
  "created_at": "2026-10-16T10:00:00", "cancelled_at": null
}
```

`end` is the start plus the professional's slot length. Times are the **local time of the business** (`BUSINESS_TIMEZONE`) and must be sent without a time zone.

## Business rules

Checked in this order when booking:

1. The professional and the client must exist → `404`
2. The time must be in the future → `422 PAST_DATETIME`
3. It must be on a working day and the whole slot must fit inside the working hours → `422 OUTSIDE_WORKING_HOURS`
4. It must start exactly on the slot grid counted from the opening time (09:00, 09:30, 10:00 for 30-minute slots) → `422 INVALID_SLOT`
5. The professional must be free → `409 SLOT_TAKEN`
6. The client must not have another appointment at the same time, with anyone → `409 CLIENT_BUSY`

Other rules:

- Only **scheduled** appointments can be cancelled or completed (`409 INVALID_STATUS`).
- An appointment that already started cannot be cancelled (`422 CANNOT_CANCEL_PAST`), and can only be completed once it started (`422 NOT_STARTED_YET`).
- Cancelling frees the slot immediately, and it shows up in the availability again.
- A professional's schedule cannot change while future appointments exist (`409 HAS_FUTURE_APPOINTMENTS`), because it could leave booked appointments outside their working hours.
- A professional with any appointment cannot be deleted (`409 HAS_APPOINTMENTS`).

### Errors

Every error has the same shape: `{ "error": { "code": "SLOT_TAKEN", "message": "...", "details": [...] } }` (`details` only on validation errors).

| Status | Codes                                                                                   |
| ------ | --------------------------------------------------------------------------------------- |
| 401    | `INVALID_API_KEY`                                                                       |
| 404    | `PROFESSIONAL_NOT_FOUND`, `CLIENT_NOT_FOUND`, `APPOINTMENT_NOT_FOUND`, `NOT_FOUND`      |
| 409    | `SLOT_TAKEN`, `CLIENT_BUSY`, `EMAIL_ALREADY_REGISTERED`, `INVALID_STATUS`, `HAS_FUTURE_APPOINTMENTS`, `HAS_APPOINTMENTS` |
| 422    | `VALIDATION_ERROR`, `PAST_DATETIME`, `OUTSIDE_WORKING_HOURS`, `INVALID_SLOT`, `CANNOT_CANCEL_PAST`, `NOT_STARTED_YET`, `INVALID_DATE_RANGE` |
| 503    | `DATABASE_UNAVAILABLE`                                                                  |

## How it is built

```text
app/
├── main.py              # create_app(): wires everything (a function, so tests get isolated copies)
├── config.py            # Settings read from environment variables
├── database.py          # engine, session per request, SQLite/PostgreSQL support
├── models.py            # SQLAlchemy tables: Professional, Client, Appointment
├── schemas.py           # Pydantic models: what comes in and what goes out
├── errors.py            # ApiError + handlers that give every error the same shape
├── security.py          # optional API key
├── create_tables.py     # waits for the database and creates the tables, one copy at a time
├── metrics.py           # requests, errors and response time for Prometheus
├── clock.py             # "now" as a dependency, so tests can freeze time
├── services/
│   └── scheduling.py    # the business rules: slots, availability, conflicts
└── routers/             # HTTP layer: professionals, clients, appointments, health
tests/                   # 52 tests
```

The layers are kept separate on purpose: **routers** only deal with HTTP, **schemas** validate data, **services** hold the rules, **models** describe the tables.

### Design decisions

- **Two lines of defence against double booking.** The service checks for a conflict first (to give a friendly `409`), and the database enforces it with a *partial unique index* (`professional_id` + `start`, only for `scheduled` appointments). If two requests pass the check together, the database rejects the second one and the API still answers `409`. A test fires 10 simultaneous requests and exactly one wins. Cancelled appointments are outside the index, so the slot can be booked again.
- **Time is injected.** Rules like "not in the past" depend on the current time, so `now` is a dependency that tests replace with a fixed date. No test depends on the day it runs.
- **Overlap check** is the classic rule: two periods overlap when each one starts before the other ends.
- **Alive is not ready.** `/readyz` asks the database, so a copy without it stops receiving requests. `/livez` does not, so a stopped database never makes an orchestrator restart healthy copies.
- **Copies do not race for the tables.** Table creation holds a PostgreSQL advisory lock. CI creates them from five processes at the same time.
- **Measurements have their own port.** They are off by default and never appear on the public one. They count by route, not by address, and ignore the health questions, which would hide real errors.
- **One error format.** Validation, business errors and 404s all look the same, so a frontend needs one error handler.
- **Local time without time zone.** A clinic works in one time zone, so storing "09:00 on the 19th, local time" is simpler and avoids daylight saving surprises. A multi-region product would store UTC instead.

## Libraries

| Library                                                  | What it is used for                                                        |
| -------------------------------------------------------- | -------------------------------------------------------------------------- |
| [FastAPI](https://fastapi.tiangolo.com)                  | The web framework: routes, dependency injection, automatic `/docs`         |
| [Uvicorn](https://www.uvicorn.org)                       | The server that runs FastAPI (`[standard]` also brings `.env` support)     |
| [SQLAlchemy](https://www.sqlalchemy.org) 2               | ORM: Python classes ↔ tables, queries without hand-written SQL             |
| [Pydantic](https://docs.pydantic.dev) 2                  | Validation and serialization of every request and response                 |
| [email-validator](https://github.com/JoshData/python-email-validator) | Validates emails for Pydantic's `EmailStr`                    |
| [psycopg](https://www.psycopg.org) 3                     | PostgreSQL driver (SQLite needs none)                                      |
| [prometheus-client](https://github.com/prometheus/client_python), [prometheus-fastapi-instrumentator](https://github.com/trallnag/prometheus-fastapi-instrumentator) | Measurements in the Prometheus format |
| tzdata                                                   | Time zone database (used for `BUSINESS_TIMEZONE`)                          |
| pytest, httpx *(dev)*                                    | Tests and FastAPI's `TestClient`                                           |
| ruff *(dev)*                                             | Linter and formatter                                                       |

## Tests

```bash
pytest          # 52 tests, a few seconds, no database to install (in-memory SQLite)
ruff check .
```

They cover the business rules (every rejection above), availability, filters and pagination, the API key, and the **race condition** (10 simultaneous bookings of one slot). The same journey was also run against a real PostgreSQL.

## Configuration

| Variable            | Default                         | Description                                                    |
| ------------------- | ------------------------------- | -------------------------------------------------------------- |
| `DATABASE_URL`      | `sqlite:///./appointments.db`   | SQLAlchemy URL, e.g. `postgresql+psycopg://user:pass@host/db`  |
| `API_KEY`           | *(empty = open)*                | When set, required in `X-API-Key`                              |
| `BUSINESS_TIMEZONE` | `America/Sao_Paulo`             | Time zone of "now" and of the appointments                     |
| `METRICS_PORT`      | *(empty = off)*                 | Port of the Prometheus measurements                            |
| `POSTGRES_PASSWORD` | -                               | Only for `docker compose`                                      |

## Limitations and next steps

- Tables are created at startup. A real product would use migrations (Alembic).
- The client-conflict check is not backed by a database constraint (the professional one is), so two simultaneous bookings for the *same client* with *different professionals* could in theory both succeed.
- No user accounts: the optional API key protects the whole API, not individual users.
- Natural next steps: recurring appointments, reminders by email, per-professional days off.

## License

[Apache License 2.0](LICENSE)
