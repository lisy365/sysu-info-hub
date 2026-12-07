from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

from app.auth.schemas import TokenPayload
from app.auth.service import (
    InvalidTokenError,
    decode_access_token,
    verify_api_key,
)

api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    scheme_name="AgentApiKey",
    description="API key configured in AGENT_API_KEYS.",
)

bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="JWT",
    description="Device token issued by POST /auth/device.",
)

unauthorized = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Invalid or missing bearer token",
    headers={"WWW-Authenticate": "Bearer"},
)


async def require_api_key(
    api_key: Annotated[str | None, Depends(api_key_header)],
) -> str:
    """Authenticate an agent request and return the validated key."""

    if api_key is None or not verify_api_key(api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
            headers={"WWW-Authenticate": "X-API-Key"},
        )
    return api_key


def _decode_bearer(credentials: HTTPAuthorizationCredentials) -> TokenPayload:
    if credentials.scheme.lower() != "bearer":
        raise unauthorized
    try:
        return decode_access_token(credentials.credentials)
    except InvalidTokenError as exc:
        raise unauthorized from exc


async def get_current_token_payload(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> TokenPayload:
    """Validate a bearer JWT and return its claims."""

    if credentials is None:
        raise unauthorized
    return _decode_bearer(credentials)


async def get_optional_client_id(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> str | None:
    """Return the device id from a device token, or ``None`` when absent.

    Public read endpoints stay usable without a token; a *malformed* token is
    still rejected instead of being silently ignored, so a client with a broken
    token does not accidentally see anonymous responses (for example, articles
    without its read flags).
    """

    if credentials is None:
        return None
    return _decode_bearer(credentials).sub


async def require_client_id(
    client_id: Annotated[str | None, Depends(get_optional_client_id)],
) -> str:
    """Require a device token on endpoints that write per-device state."""

    if client_id is None:
        raise unauthorized
    return client_id
