from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.clock import get_now
from app.config import Settings
from app.main import create_app

# "Now" in every test: Friday, 16 Oct 2026, 10:00 (local time of the business).
# Next Monday is 19 Oct 2026.
FIXED_NOW = datetime(2026, 10, 16, 10, 0)
MONDAY = "2026-10-19"
SATURDAY = "2026-10-17"


def make_client(settings: Settings | None = None) -> TestClient:
    app = create_app(settings or Settings(database_url="sqlite://", api_key=None))
    app.dependency_overrides[get_now] = lambda: FIXED_NOW
    # `with` runs the startup code, which creates the tables
    return TestClient(app)


@pytest.fixture
def client():
    with make_client() as test_client:
        yield test_client


@pytest.fixture
def professional(client):
    """Dr. Ana: Monday to Friday, 09:00-12:00, 30-minute slots (6 slots a day)."""
    response = client.post(
        "/professionals",
        json={
            "name": "Dr. Ana Lima",
            "specialty": "Cardiology",
            "work_days": [0, 1, 2, 3, 4],
            "work_start": "09:00",
            "work_end": "12:00",
            "slot_minutes": 30,
        },
    )
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def customer(client):
    response = client.post("/clients", json={"name": "Carlos Souza", "email": "carlos@example.com"})
    assert response.status_code == 201
    return response.json()


@pytest.fixture
def book(client, professional, customer):
    """Helper: book(start) -> response, with the default professional and client."""

    def _book(start: str, **overrides):
        payload = {"professional_id": professional["id"], "client_id": customer["id"], "start": start}
        return client.post("/appointments", json={**payload, **overrides})

    return _book
