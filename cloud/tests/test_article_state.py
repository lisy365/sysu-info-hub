from __future__ import annotations

from httpx import AsyncClient

from tests.factories import (
    article_entry,
    auth_headers,
    device_token,
    ingest,
    sync,
)


async def _seed_two(client: AsyncClient) -> list[dict]:
    response = await ingest(
        client,
        [article_entry("state-1"), article_entry("state-2")],
    )
    assert response.status_code == 200
    listing = await client.get("/api/v1/articles")
    return listing.json()["items"]


def _find(items: list[dict], article_id: int) -> dict:
    return next(item for item in items if item["id"] == article_id)


async def test_state_update_requires_device_token(client: AsyncClient) -> None:
    items = await _seed_two(client)

    response = await client.patch(
        f"/api/v1/articles/{items[0]['id']}/state",
        json={"is_read": True},
    )

    assert response.status_code == 401


async def test_state_is_scoped_to_the_calling_device(client: AsyncClient) -> None:
    items = await _seed_two(client)
    article_id = items[0]["id"]
    token_a = await device_token(client, "state-device-a")
    token_b = await device_token(client, "state-device-b")

    patched = await client.patch(
        f"/api/v1/articles/{article_id}/state",
        json={"is_read": True, "is_starred": True},
        headers=auth_headers(token_a),
    )
    assert patched.status_code == 200
    assert patched.json() == {
        "article_id": article_id,
        "is_read": True,
        "is_starred": True,
        "updated_at": patched.json()["updated_at"],
    }

    listing_a = await client.get(
        "/api/v1/articles",
        headers=auth_headers(token_a),
    )
    assert _find(listing_a.json()["items"], article_id)["is_read"] is True
    untouched_a = next(
        item for item in listing_a.json()["items"] if item["id"] != article_id
    )
    assert untouched_a["is_read"] is False
    assert untouched_a["is_starred"] is False

    listing_b = await client.get(
        "/api/v1/articles",
        headers=auth_headers(token_b),
    )
    assert _find(listing_b.json()["items"], article_id)["is_read"] is False
    assert _find(listing_b.json()["items"], article_id)["is_starred"] is False

    anonymous = await client.get("/api/v1/articles")
    assert _find(anonymous.json()["items"], article_id)["is_read"] is None


async def test_partial_state_update_keeps_the_other_flag(
    client: AsyncClient,
) -> None:
    items = await _seed_two(client)
    article_id = items[0]["id"]
    token = await device_token(client, "state-device-c")
    headers = auth_headers(token)

    await client.patch(
        f"/api/v1/articles/{article_id}/state",
        json={"is_read": True, "is_starred": True},
        headers=headers,
    )
    unread = await client.patch(
        f"/api/v1/articles/{article_id}/state",
        json={"is_read": False},
        headers=headers,
    )

    assert unread.status_code == 200
    assert unread.json()["is_read"] is False
    assert unread.json()["is_starred"] is True


async def test_state_update_validates_payload_and_missing_article(
    client: AsyncClient,
) -> None:
    items = await _seed_two(client)
    token = await device_token(client, "state-device-d")
    headers = auth_headers(token)

    empty = await client.patch(
        f"/api/v1/articles/{items[0]['id']}/state",
        json={},
        headers=headers,
    )
    missing = await client.patch(
        "/api/v1/articles/999999/state",
        json={"is_read": True},
        headers=headers,
    )

    assert empty.status_code == 422
    assert missing.status_code == 404


async def test_sync_returns_device_state_rows(client: AsyncClient) -> None:
    items = await _seed_two(client)
    article_id = items[0]["id"]
    token = await device_token(client, "state-device-e")

    await client.patch(
        f"/api/v1/articles/{article_id}/state",
        json={"is_read": True},
        headers=auth_headers(token),
    )
    response = await sync(client, client_id=None, since=None)
    # The query parameter path still works, but the token should take over.
    assert response.status_code == 422

    with_token = await client.get(
        "/api/v1/sync/changes",
        headers=auth_headers(token),
    )

    assert with_token.status_code == 200
    body = with_token.json()
    assert body["client_id"] == "state-device-e"
    assert len(body["articles"]) == 2
    assert body["article_states"] == [
        {
            "article_id": article_id,
            "is_read": True,
            "is_starred": False,
            "updated_at": body["article_states"][0]["updated_at"],
        }
    ]
