import pytest
from httpx import AsyncClient

from app.auth.service import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    verify_api_key,
)


async def test_token_endpoint_is_an_explicit_placeholder(
    client: AsyncClient,
) -> None:
    response = await client.post(
        "/api/v1/auth/token",
        json={"username": "student", "password": "secret"},
    )

    assert response.status_code == 501
    assert response.json()["detail"] == "Password login is not implemented yet"


async def test_me_requires_bearer_token(client: AsyncClient) -> None:
    response = await client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


async def test_me_returns_validated_claims(client: AsyncClient) -> None:
    token = create_access_token("student-1")

    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["sub"] == "student-1"
    assert body["iat"]
    assert body["exp"]


async def test_me_rejects_invalid_token(client: AsyncClient) -> None:
    response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not-a-jwt"},
    )

    assert response.status_code == 401


def test_api_key_validation_handles_non_ascii_input() -> None:
    assert verify_api_key("test-agent-key") is True
    assert verify_api_key("wrong-key") is False
    assert verify_api_key("测试密钥") is False


def test_jwt_round_trip_and_tamper_detection() -> None:
    token = create_access_token("student-2")
    payload = decode_access_token(token)

    assert payload.sub == "student-2"
    with pytest.raises(InvalidTokenError):
        decode_access_token(f"{token}tampered")
