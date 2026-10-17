import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Everything configurable comes from environment variables."""

    database_url: str = "sqlite:///./appointments.db"
    # When set, every request (except /health and the docs) must send it in X-API-Key
    api_key: str | None = None
    # Appointments are stored as local time of the business, in this time zone
    timezone: str = "America/Sao_Paulo"

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.getenv("DATABASE_URL") or cls.database_url,
            api_key=os.getenv("API_KEY") or None,
            timezone=os.getenv("BUSINESS_TIMEZONE") or cls.timezone,
        )
