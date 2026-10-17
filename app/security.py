import secrets
from typing import Annotated

from fastapi import Depends, Header, Request

from app.errors import ApiError


def require_api_key(
    request: Request,
    x_api_key: Annotated[str | None, Header()] = None,
) -> None:
    """If API_KEY is configured, the caller must send the same value in X-API-Key."""
    expected = request.app.state.settings.api_key
    if expected is None:
        return  # protection is off (development)

    # compare_digest takes the same time wherever the strings differ (no timing leak)
    if x_api_key is None or not secrets.compare_digest(x_api_key, expected):
        raise ApiError(401, "INVALID_API_KEY", "Missing or invalid X-API-Key header")


ApiKeyRequired = Depends(require_api_key)
