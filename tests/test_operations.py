import socket
from urllib.error import URLError
from urllib.request import urlopen

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app import create_tables
from app.config import Settings
from app.database import make_engine, make_session_factory
from app.main import create_app


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def stop_database(client: TestClient) -> None:
    unreachable = make_engine(f"postgresql+psycopg://nobody@127.0.0.1:{free_port()}/none")
    client.app.state.session_factory = make_session_factory(unreachable)


@pytest.fixture
def measured():
    port = free_port()
    app = create_app(Settings(database_url="sqlite://", metrics_port=port))

    @app.get("/broken")
    def broken():
        raise RuntimeError("bug")

    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, lambda: urlopen(f"http://127.0.0.1:{port}/metrics").read().decode()


def test_ready_only_while_the_database_answers(client):
    assert client.get("/readyz").json() == {"status": "ok"}

    stop_database(client)
    response = client.get("/readyz")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"


def test_alive_even_when_the_database_is_down(client):
    stop_database(client)
    assert client.get("/livez").json() == {"status": "ok"}


def test_operations_never_need_the_key():
    with TestClient(create_app(Settings(database_url="sqlite://", api_key="secret-key"))) as protected:
        assert protected.get("/livez").status_code == 200
        assert protected.get("/readyz").status_code == 200


def test_measures_answers_by_route_and_not_by_address(measured):
    client, metrics = measured
    client.get("/clients/1")
    client.get("/clients/2")
    client.get("/nothing-here")
    client.get("/nothing-there")

    text = metrics()
    assert 'http_requests_total{handler="/clients/{client_id}",method="GET",status="404"} 2.0' in text
    assert "nothing" not in text


def test_an_unhandled_error_is_measured_as_500(measured):
    client, metrics = measured
    assert client.get("/broken").status_code == 500
    assert 'http_requests_total{handler="/broken",method="GET",status="500"} 1.0' in metrics()


def test_measures_the_time_with_the_limit_of_half_a_second(measured):
    client, metrics = measured
    client.get("/clients")
    assert 'http_request_duration_seconds_bucket{handler="/clients",le="0.5",method="GET"} 1.0' in metrics()


def test_health_questions_are_not_measured(measured):
    client, metrics = measured
    for path in ("/livez", "/readyz", "/health"):
        client.get(path)
    assert "livez" not in metrics() and "readyz" not in metrics() and "health" not in metrics()


def test_measurements_are_never_on_the_public_port(measured):
    client, _ = measured
    assert client.get("/metrics").status_code == 404


def test_the_measurements_port_closes_with_the_app():
    port = free_port()
    with TestClient(create_app(Settings(database_url="sqlite://", metrics_port=port))):
        assert urlopen(f"http://127.0.0.1:{port}/metrics").status == 200
    with pytest.raises(URLError):
        urlopen(f"http://127.0.0.1:{port}/metrics", timeout=1)


def test_waits_for_the_database_before_creating_the_tables(monkeypatch, capsys):
    attempts = []

    def fails_twice(_):
        attempts.append(1)
        if len(attempts) < 3:
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    monkeypatch.setattr(create_tables, "create_tables", fails_twice)
    monkeypatch.setattr(create_tables, "sleep", lambda _: None)

    create_tables.main()

    assert len(attempts) == 3
    assert "connection refused" in capsys.readouterr().out
