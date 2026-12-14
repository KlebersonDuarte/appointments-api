import threading
from datetime import datetime

import pytest
from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.models import Appointment, AppointmentStatus
from tests.conftest import MONDAY, SATURDAY, make_client


def test_book_an_appointment(book, professional, customer):
    response = book(f"{MONDAY}T09:30", notes="First visit")

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "scheduled"
    assert body["start"] == f"{MONDAY}T09:30:00"
    assert body["end"] == f"{MONDAY}T10:00:00"
    assert body["professional_id"] == professional["id"]
    assert body["client_id"] == customer["id"]
    assert body["notes"] == "First visit"
    assert body["cancelled_at"] is None


def test_unknown_professional_or_client_is_404(client, book, customer, professional):
    assert book(f"{MONDAY}T09:00", professional_id=999).json()["error"]["code"] == "PROFESSIONAL_NOT_FOUND"
    assert book(f"{MONDAY}T09:00", client_id=999).json()["error"]["code"] == "CLIENT_NOT_FOUND"


def test_cannot_book_in_the_past(book):
    for start in ["2026-10-15T09:00", "2026-10-16T10:00"]:
        response = book(start)
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "PAST_DATETIME"


def test_cannot_book_outside_working_hours_or_days(book):
    for start in [f"{MONDAY}T08:30", f"{MONDAY}T12:00", f"{MONDAY}T17:00", f"{SATURDAY}T09:00"]:
        response = book(start)
        assert response.status_code == 422, start
        assert response.json()["error"]["code"] == "OUTSIDE_WORKING_HOURS", start


def test_last_slot_of_the_day_is_bookable(book):
    assert book(f"{MONDAY}T11:30").status_code == 201


def test_start_must_fall_on_the_slot_grid(book):
    for start in [f"{MONDAY}T09:10", f"{MONDAY}T09:45", f"{MONDAY}T09:00:30"]:
        response = book(start)
        assert response.status_code == 422, start
        assert response.json()["error"]["code"] == "INVALID_SLOT", start


def test_send_the_time_without_timezone(book):
    response = book(f"{MONDAY}T09:00:00Z")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_same_slot_twice_is_a_409(client, book):
    assert book(f"{MONDAY}T09:00").status_code == 201

    second = client.post("/clients", json={"name": "Another", "email": "another@example.com"}).json()
    response = book(f"{MONDAY}T09:00", client_id=second["id"])

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "SLOT_TAKEN"


def test_client_cannot_be_in_two_places_at_once(client, book, professional):
    other = client.post("/professionals", json={"name": "Dr. Bruno", "work_start": "09:00", "work_end": "12:00"}).json()
    assert book(f"{MONDAY}T10:00").status_code == 201

    response = book(f"{MONDAY}T10:00", professional_id=other["id"])
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CLIENT_BUSY"

    assert book(f"{MONDAY}T10:30", professional_id=other["id"]).status_code == 201


def test_cancel_frees_the_slot_for_someone_else(client, book):
    first = book(f"{MONDAY}T09:00").json()

    cancelled = client.post(f"/appointments/{first['id']}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["cancelled_at"] is not None

    assert book(f"{MONDAY}T09:00").status_code == 201


def test_cancel_rules(client, book):
    appointment = book(f"{MONDAY}T09:00").json()
    client.post(f"/appointments/{appointment['id']}/cancel")

    again = client.post(f"/appointments/{appointment['id']}/cancel")
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "INVALID_STATUS"

    assert client.post("/appointments/999/cancel").status_code == 404


def test_complete_only_after_it_started(client, book):
    appointment = book(f"{MONDAY}T09:00").json()

    too_early = client.post(f"/appointments/{appointment['id']}/complete")
    assert too_early.status_code == 422
    assert too_early.json()["error"]["code"] == "NOT_STARTED_YET"


def test_complete_and_cancel_a_past_appointment(client, professional, customer):
    """Inserts an appointment that already happened, directly in the database."""
    session = client.app.state.session_factory()
    past = Appointment(
        professional_id=professional["id"],
        client_id=customer["id"],
        start=datetime(2026, 10, 15, 9, 0),
        end=datetime(2026, 10, 15, 9, 30),
        status=AppointmentStatus.SCHEDULED,
        created_at=datetime(2026, 10, 1, 9, 0),
    )
    session.add(past)
    session.commit()
    appointment_id = past.id
    session.close()

    cannot_cancel = client.post(f"/appointments/{appointment_id}/cancel")
    assert cannot_cancel.status_code == 422
    assert cannot_cancel.json()["error"]["code"] == "CANNOT_CANCEL_PAST"

    done = client.post(f"/appointments/{appointment_id}/complete")
    assert done.status_code == 200
    assert done.json()["status"] == "completed"

    assert client.post(f"/appointments/{appointment_id}/complete").status_code == 409


def test_filters_pagination_and_order(client, book, professional, customer):
    for start in [f"{MONDAY}T10:00", f"{MONDAY}T09:00", "2026-10-20T09:00", "2026-10-21T09:00"]:
        assert book(start).status_code == 201
    cancelled = client.get("/appointments", params={"limit": 1}).json()["items"][0]
    client.post(f"/appointments/{cancelled['id']}/cancel")

    everything = client.get("/appointments").json()
    assert everything["total"] == 4
    starts = [a["start"] for a in everything["items"]]
    assert starts == sorted(starts)

    assert client.get("/appointments", params={"status": "cancelled"}).json()["total"] == 1
    assert client.get("/appointments", params={"status": "scheduled"}).json()["total"] == 3
    assert client.get("/appointments", params={"professional_id": professional["id"]}).json()["total"] == 4
    assert client.get("/appointments", params={"client_id": 999}).json()["total"] == 0

    in_range = client.get("/appointments", params={"date_from": "2026-10-20", "date_to": "2026-10-20"}).json()
    assert [a["start"] for a in in_range["items"]] == ["2026-10-20T09:00:00"]

    page = client.get("/appointments", params={"limit": 3, "page": 2}).json()
    assert (len(page["items"]), page["pages"]) == (1, 2)

    bad_range = client.get("/appointments", params={"date_from": "2026-10-21", "date_to": "2026-10-20"})
    assert bad_range.status_code == 422
    assert bad_range.json()["error"]["code"] == "INVALID_DATE_RANGE"


def test_get_one_appointment(client, book):
    created = book(f"{MONDAY}T09:00").json()

    assert client.get(f"/appointments/{created['id']}").json()["id"] == created["id"]
    assert client.get("/appointments/999").json()["error"]["code"] == "APPOINTMENT_NOT_FOUND"


def test_database_prevents_double_booking_even_without_the_application_check(client, professional, customer):
    """The partial unique index is the real guarantee when two requests arrive together."""

    def new(status):
        return Appointment(
            professional_id=professional["id"],
            client_id=customer["id"],
            start=datetime(2026, 10, 19, 9, 0),
            end=datetime(2026, 10, 19, 9, 30),
            status=status,
            created_at=datetime(2026, 10, 16, 10, 0),
        )

    session = client.app.state.session_factory()
    session.add(new(AppointmentStatus.SCHEDULED))
    session.commit()

    session.add(new(AppointmentStatus.SCHEDULED))
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()

    session.add(new(AppointmentStatus.CANCELLED))
    session.commit()
    session.close()


def test_simultaneous_requests_book_the_slot_only_once(tmp_path):
    """10 clients try to book the same slot at the same moment: exactly one wins."""
    with make_client(Settings(database_url=f"sqlite:///{tmp_path / 'race.db'}")) as client:
        professional = client.post(
            "/professionals", json={"name": "Dr. Race", "work_start": "09:00", "work_end": "12:00"}
        ).json()
        clients = [
            client.post("/clients", json={"name": f"C{i}", "email": f"c{i}@example.com"}).json() for i in range(10)
        ]

        results: list[int] = []
        gate = threading.Barrier(len(clients))

        def attempt(customer):
            gate.wait()
            response = client.post(
                "/appointments",
                json={"professional_id": professional["id"], "client_id": customer["id"], "start": f"{MONDAY}T09:00"},
            )
            results.append(response.status_code)

        threads = [threading.Thread(target=attempt, args=(c,)) for c in clients]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert sorted(results) == [201] + [409] * 9
        assert client.get("/appointments", params={"status": "scheduled"}).json()["total"] == 1


def test_database_prevents_booking_the_same_client_twice_at_once(client, professional, customer):
    """Two professionals, one client, same start: the client index rejects the second row."""
    other = client.post(
        "/professionals",
        json={
            "name": "Dr. Bruno Reis",
            "specialty": "Dermatology",
            "work_days": [0, 1, 2, 3, 4],
            "work_start": "09:00",
            "work_end": "12:00",
            "slot_minutes": 30,
        },
    )
    assert other.status_code == 201, other.text

    session = client.app.state.session_factory()
    for professional_id in (professional["id"], other.json()["id"]):
        session.add(
            Appointment(
                professional_id=professional_id,
                client_id=customer["id"],
                start=datetime(2026, 10, 19, 9, 0),
                end=datetime(2026, 10, 19, 9, 30),
                status=AppointmentStatus.SCHEDULED,
                created_at=datetime(2026, 10, 16, 10, 0),
            )
        )
    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()
    session.close()
