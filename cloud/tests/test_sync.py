from datetime import UTC, datetime, timedelta

from httpx import AsyncClient

from tests.factories import article_entry, ingest


async def _far_past() -> str:
    return (datetime.now(UTC) - timedelta(days=1)).isoformat()


async def test_sync_requires_client_id_and_aware_timestamp(
    client: AsyncClient,
) -> None:
    missing_client = await client.get(
        "/api/v1/sync/changes",
        params={"since": await _far_past()},
    )
    naive_since = await client.get(
        "/api/v1/sync/changes",
        params={"since": "2026-01-01T00:00:00", "client_id": "windows-1"},
    )

    assert missing_client.status_code == 422
    assert naive_since.status_code == 422


async def test_sync_returns_new_articles_and_echoes_client(
    client: AsyncClient,
) -> None:
    await ingest(client, [article_entry("sync-1")])

    response = await client.get(
        "/api/v1/sync/changes",
        params={"since": await _far_past(), "client_id": "windows-1"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["client_id"] == "windows-1"
    assert body["since"]
    assert body["server_time"]
    assert body["next_since"]
    assert len(body["items"]) == 1
    assert body["items"][0]["external_id"] == "sync-1"
    assert body["items"][0]["status"] == "unread"


async def test_sync_returns_status_changes_after_cursor(
    client: AsyncClient,
) -> None:
    await ingest(client, [article_entry("sync-2")])
    initial = await client.get(
        "/api/v1/sync/changes",
        params={"since": await _far_past(), "client_id": "windows-1"},
    )
    assert initial.status_code == 200
    article_id = initial.json()["items"][0]["id"]
    cursor = initial.json()["next_since"]

    await client.patch(
        f"/api/v1/articles/{article_id}/status",
        json={"status": "read"},
    )
    changed = await client.get(
        "/api/v1/sync/changes",
        params={"since": cursor, "client_id": "windows-1"},
    )
    synced = await client.get(
        "/api/v1/sync/changes",
        params={
            "since": changed.json()["next_since"],
            "client_id": "windows-1",
        },
    )

    assert changed.status_code == 200
    assert len(changed.json()["items"]) == 1
    assert changed.json()["items"][0]["status"] == "read"
    assert synced.status_code == 200
    assert synced.json()["items"] == []


async def test_sync_with_future_cursor_returns_nothing(client: AsyncClient) -> None:
    await ingest(client, [article_entry("sync-3")])
    future = (datetime.now(UTC) + timedelta(days=1)).isoformat()

    response = await client.get(
        "/api/v1/sync/changes",
        params={"since": future, "client_id": "windows-1"},
    )

    assert response.status_code == 200
    assert response.json()["items"] == []
