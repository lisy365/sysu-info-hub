from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth.schemas import (
    DeviceTokenRequest,
    DeviceTokenResponse,
    LoginRequest,
    TokenPayload,
    TokenResponse,
)
from app.auth.security import get_current_token_payload
from app.auth.service import create_device_token, register_device
from app.db.session import SessionDep

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/token",
    response_model=TokenResponse,
    summary="Issue a frontend user token (not implemented)",
    responses={501: {"description": "Password login is not implemented yet"}},
)
async def issue_token(_: LoginRequest) -> TokenResponse:
    """Placeholder for a future account login flow.

    Accounts are out of scope: the app authenticates as a *device* via
    ``POST /auth/device``. Password login stays unimplemented until user storage
    and password verification exist.
    """

    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Password login is not implemented yet",
    )


@router.post(
    "/device",
    response_model=DeviceTokenResponse,
    summary="Register a device and issue a long-lived device token",
    responses={422: {"description": "Invalid device id"}},
)
async def issue_device_token(
    payload: DeviceTokenRequest,
    session: SessionDep,
) -> DeviceTokenResponse:
    """Exchange a client-generated ``device_id`` for a bearer token.

    The endpoint is intentionally open: the token only grants access to that
    device's own read/starred state. Registration is idempotent, so clients may
    call it on every cold start that finds no stored token.
    """

    device = await register_device(session, payload)
    token, expires_in = create_device_token(device.device_id)
    return DeviceTokenResponse(
        access_token=token,
        expires_in=expires_in,
        device_id=device.device_id,
    )


@router.get(
    "/me",
    response_model=TokenPayload,
    summary="Inspect the current token claims",
    responses={401: {"description": "Invalid or missing bearer token"}},
)
async def read_current_token(
    payload: Annotated[TokenPayload, Depends(get_current_token_payload)],
) -> TokenPayload:
    """Return the validated JWT claims without performing a user lookup."""

    return payload
