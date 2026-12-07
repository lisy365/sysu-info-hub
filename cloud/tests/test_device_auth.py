from __future__ import annotations

from datetime import UTC, datetime

from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import Device
from app.auth.service import decode_access_token
from tests.factories import device_token


async def test_device_registration_issues_decodable_token(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    response = await client.post(
        "/api/v1/auth/device",
        json={
            "device_id": "android-6f1c2a9e",
            "platform": "android",
            "app_version": "1.0.7",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["device_id"] == "android-6f1c2a9e"
    assert body["expires_in"] > 0

    payload = decode_access_token(body["access_token"])
    assert payload.sub == "android-6f1c2a9e"
    assert payload.exp > datetime.now(UTC)

    stored = await session.scalar(
        select(Device).where(Device.device_id == "android-6f1c2a9e")
    )
    assert stored is not None
    assert stored.platform == "android"
    assert stored.app_version == "1.0.7"


async def test_device_registration_is_idempotent(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    first = await client.post(
        "/api/v1/auth/device",
        json={"device_id": "same-device-0001", "app_version": "1.0.7"},
    )
    second = await client.post(
        "/api/v1/auth/device",
        json={"device_id": "same-device-0001", "app_version": "1.0.8"},
    )

    assert first.status_code == 200
    assert second.status_code == 200
    count = await session.scalar(
        select(func.count(Device.id)).where(
            Device.device_id == "same-device-0001"
        )
    )
    assert count == 1

    stored = await session.scalar(
        select(Device).where(Device.device_id == "same-device-0001")
    )
    assert stored is not None
    assert stored.app_version == "1.0.8"


async def test_device_registration_rejects_invalid_device_id(
    client: AsyncClient,
) -> None:
    too_short = await client.post(
        "/api/v1/auth/device",
        json={"device_id": "short"},
    )
    bad_chars = await client.post(
        "/api/v1/auth/device",
        json={"device_id": "bad device id"},
    )
    extra_field = await client.post(
        "/api/v1/auth/device",
        json={"device_id": "valid-device-1", "user": "someone"},
    )

    assert too_short.status_code == 422
    assert bad_chars.status_code == 422
    assert extra_field.status_code == 422


async def test_me_requires_bearer_and_returns_device_subject(
    client: AsyncClient,
) -> None:
    token = await device_token(client, "me-device-0001")

    anonymous = await client.get("/api/v1/auth/me")
    broken = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not-a-jwt"},
    )
    authenticated = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert anonymous.status_code == 401
    assert broken.status_code == 401
    assert authenticated.status_code == 200
    assert authenticated.json()["sub"] == "me-device-0001"
