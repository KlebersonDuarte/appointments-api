import secrets

from fastapi import Depends, Request, Security
from fastapi.security import APIKeyHeader

from app.errors import ApiError

api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    description="Only needed when the server has API_KEY set",
)


def require_api_key(request: Request, api_key: str | None = Security(api_key_header)) -> None:
    expected = request.app.state.settings.api_key
    if expected is None:
        return

    if api_key is None or not secrets.compare_digest(api_key.encode(), expected.encode()):
        raise ApiError(401, "INVALID_API_KEY", "Missing or invalid X-API-Key header")


ApiKeyRequired = Depends(require_api_key)
