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
    description="Reserved for future frontend user tokens.",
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


async def get_current_token_payload(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> TokenPayload:
    """Validate a bearer JWT and return its claims.

    User lookup is intentionally not implemented yet; this dependency proves the
    token path for a future /auth/me backed by a users table.
    """

    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing bearer token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized

    try:
        return decode_access_token(credentials.credentials)
    except InvalidTokenError as exc:
        raise unauthorized from exc
