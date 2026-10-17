from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import Request


def get_now(request: Request) -> datetime:
    """Current local time of the business (naive). A dependency so tests can freeze it."""
    return datetime.now(ZoneInfo(request.app.state.settings.timezone)).replace(tzinfo=None)
