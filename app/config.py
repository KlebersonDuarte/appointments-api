import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Everything configurable comes from environment variables."""

    database_url: str = "sqlite:///./appointments.db"
    api_key: str | None = None
    timezone: str = "America/Sao_Paulo"
    metrics_port: int | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            database_url=os.getenv("DATABASE_URL") or cls.database_url,
            api_key=os.getenv("API_KEY") or None,
            timezone=os.getenv("BUSINESS_TIMEZONE") or cls.timezone,
            metrics_port=int(port) if (port := os.getenv("METRICS_PORT")) else None,
        )
