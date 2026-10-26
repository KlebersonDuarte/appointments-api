from app.config import Settings
from tests.conftest import make_client


def test_everything_is_open_when_no_api_key_is_configured(client):
    assert client.get("/professionals").status_code == 200


def test_requests_need_the_api_key_when_one_is_configured():
    with make_client(Settings(database_url="sqlite://", api_key="secret-key")) as protected:
        assert protected.get("/professionals").status_code == 401
        assert protected.get("/professionals").json()["error"]["code"] == "INVALID_API_KEY"

        assert protected.get("/professionals", headers={"X-API-Key": "wrong"}).status_code == 401
        assert protected.get("/professionals", headers={"X-API-Key": "secret-key"}).status_code == 200

        assert protected.get("/clients").status_code == 401
        assert protected.post("/appointments", json={}).status_code == 401


def test_health_and_docs_never_need_the_key():
    with make_client(Settings(database_url="sqlite://", api_key="secret-key")) as protected:
        assert protected.get("/health").json() == {"status": "ok"}
        assert protected.get("/openapi.json").status_code == 200
        assert protected.get("/docs").status_code == 200


def test_unknown_route_has_the_standard_error_shape(client):
    response = client.get("/nothing-here")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_swagger_gets_an_authorize_button_instead_of_a_header_on_every_route():
    with make_client(Settings(database_url="sqlite://", api_key="secret-key")) as protected:
        schemes = protected.get("/openapi.json").json()["components"]["securitySchemes"]
        assert any(scheme.get("name") == "X-API-Key" for scheme in schemes.values())
