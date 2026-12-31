from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings
from app.create_tables import create_tables
from app.database import make_engine, make_session_factory
from app.errors import register_error_handlers
from app.metrics import measure_requests, metrics_server
from app.routers import appointments, clients, health, professionals

DESCRIPTION = """
Scheduling API: professionals with working hours, clients, and appointments with
**conflict detection**.

* Times are **local time of the business**, without time zone (`2026-10-19T09:00`).
* If the server has an `API_KEY`, send it in the `X-API-Key` header.
* Every error looks like `{"error": {"code": "...", "message": "..."}}`.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    """Builds the app. A function (not module-level code) so tests can build isolated copies."""
    settings = settings or Settings.from_env()

    engine = make_engine(settings.database_url)
    session_factory = make_session_factory(engine)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        create_tables(engine)
        with metrics_server(settings.metrics_port, registry):
            yield
        engine.dispose()

    app = FastAPI(title="Appointments API", version="1.1.0", description=DESCRIPTION, lifespan=lifespan)
    registry = measure_requests(app)
    app.state.settings = settings
    app.state.session_factory = session_factory

    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(professionals.router)
    app.include_router(clients.router)
    app.include_router(appointments.router)
    return app


app = create_app()
