from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth.schemas import LoginRequest, TokenPayload, TokenResponse
from app.auth.security import get_current_token_payload

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/token",
    response_model=TokenResponse,
    summary="Issue a frontend user token (not implemented)",
    responses={501: {"description": "Password login is not implemented yet"}},
)
async def issue_token(_: LoginRequest) -> TokenResponse:
    """Placeholder for the future frontend login flow.

    User storage and password verification are intentionally out of scope for the
    initial skeleton. The response schema and JWT helpers are ready for that work.
    """

    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Password login is not implemented yet",
    )


@router.get(
    "/me",
    response_model=TokenPayload,
    summary="Inspect the current JWT claims",
    responses={401: {"description": "Invalid or missing bearer token"}},
)
async def read_current_token(
    payload: Annotated[TokenPayload, Depends(get_current_token_payload)],
) -> TokenPayload:
    """Return the validated JWT claims without performing a user lookup."""

    return payload
