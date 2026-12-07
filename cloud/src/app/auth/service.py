from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta

import jwt
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import Device
from app.auth.schemas import DeviceTokenRequest, TokenPayload
from app.core.config import get_settings
from app.core.time import utc_now


class InvalidTokenError(ValueError):
    """Raised when a JWT is missing, malformed, expired, or has invalid claims."""


def verify_api_key(candidate: str) -> bool:
    """Compare an incoming API key against every configured key in constant time."""

    keys = get_settings().agent_api_key_set
    if not keys or not candidate:
        return False
    candidate_bytes = candidate.encode("utf-8")
    return any(
        secrets.compare_digest(candidate_bytes, key.encode("utf-8"))
        for key in keys
    )


def create_access_token(
    subject: str,
    *,
    expires_delta: timedelta | None = None,
) -> str:
    settings = get_settings()
    subject = subject.strip()
    if not subject:
        raise ValueError("JWT subject must not be empty")

    issued_at = utc_now()
    if expires_delta is None:
        expires_delta = timedelta(minutes=settings.access_token_expire_minutes)
    expires_at = issued_at + expires_delta

    payload = {
        "sub": subject,
        "iat": issued_at,
        "exp": expires_at,
    }
    return jwt.encode(
        payload,
        settings.jwt_secret.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str) -> TokenPayload:
    settings = get_settings()
    try:
        decoded = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "iat", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError("Invalid or expired token") from exc

    try:
        return TokenPayload(
            sub=decoded["sub"],
            iat=datetime.fromtimestamp(int(decoded["iat"]), tz=UTC),
            exp=datetime.fromtimestamp(int(decoded["exp"]), tz=UTC),
        )
    except (KeyError, TypeError, ValueError, ValidationError) as exc:
        raise InvalidTokenError("Invalid token claims") from exc


async def register_device(
    session: AsyncSession,
    request: DeviceTokenRequest,
) -> Device:
    """Insert a device on first use, otherwise refresh its audit fields.

    Registration is idempotent: the app retries it whenever it has no token
    (fresh install, cleared data, expired token), so a repeated call must not
    fail or create a duplicate row.
    """

    device = await session.scalar(
        select(Device).where(Device.device_id == request.device_id)
    )
    now = utc_now()
    if device is None:
        device = Device(
            device_id=request.device_id,
            platform=request.platform,
            app_version=request.app_version,
            created_at=now,
            last_seen_at=now,
        )
        session.add(device)
    else:
        if request.platform is not None:
            device.platform = request.platform
        if request.app_version is not None:
            device.app_version = request.app_version
        device.last_seen_at = now

    await session.commit()
    await session.refresh(device)
    return device


def create_device_token(device_id: str) -> tuple[str, int]:
    """Return ``(token, expires_in_seconds)`` for one registered device."""

    settings = get_settings()
    lifetime = timedelta(minutes=settings.device_token_expire_minutes)
    token = create_access_token(device_id, expires_delta=lifetime)
    return token, int(lifetime.total_seconds())
