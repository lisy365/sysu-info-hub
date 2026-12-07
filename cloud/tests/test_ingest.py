from datetime import UTC, datetime, timedelta

from httpx import AsyncClient

from tests.factories import API_HEADERS, article_entry, ingest


async def test_ingest_requires_a_valid_api_key(client: AsyncClient) -> None:
    payload = [article_entry()]

    missing = await ingest(client, payload, headers={})
    wrong = await ingest(client, payload, headers={"X-API-Key": "wrong-key"})

    assert missing.status_code == 401
    assert wrong.status_code == 401


async def test_ingest_is_idempotent_by_source_and_external_id(
    client: AsyncClient,
) -> None:
    entry = article_entry("notice-1")

    first = await ingest(client, [entry])
    second = await ingest(client, [entry])

    assert first.status_code == 200
    assert first.json() == {"inserted": 1, "skipped": 0}
    assert second.status_code == 200
    assert second.json() == {"inserted": 0, "skipped": 1}

    listing = await client.get("/api/v1/articles")
    assert listing.json()["total"] == 1

    article = listing.json()["items"][0]
    assert article["external_id"] == "notice-1"
    assert article["source_id"] == "campus-notice"
    assert article["published_at"].startswith("2026-12-01T00:00:00")


async def test_ingest_stamps_created_and_updated_at(client: AsyncClient) -> None:
    before = datetime.now(UTC)

    response = await ingest(client, [article_entry("stamped")])

    after = datetime.now(UTC)
    assert response.json() == {"inserted": 1, "skipped": 0}

    article = (await client.get("/api/v1/articles")).json()["items"][0]
    created_at = datetime.fromisoformat(article["created_at"])
    updated_at = datetime.fromisoformat(article["updated_at"])

    assert created_at == updated_at
    assert before - timedelta(seconds=5) <= created_at <= after + timedelta(seconds=5)


async def test_retry_does_not_reset_a_status_change(client: AsyncClient) -> None:
    entry = article_entry("notice-2")
    await ingest(client, [entry])
    listing = await client.get("/api/v1/articles")
    article_id = listing.json()["items"][0]["id"]

    marked = await client.patch(
        f"/api/v1/articles/{article_id}/status",
        json={"status": "read"},
    )
    assert marked.status_code == 200
    assert marked.json()["status"] == "read"

    retried = await ingest(client, [entry])
    assert retried.json() == {"inserted": 0, "skipped": 1}

    detail = await client.get(f"/api/v1/articles/{article_id}")
    assert detail.json()["status"] == "read"


async def test_same_external_id_can_exist_for_different_sources(
    client: AsyncClient,
) -> None:
    entries = [
        article_entry("shared-id", source_id="campus-notice"),
        article_entry("shared-id", source_id="jwxt"),
    ]

    response = await ingest(client, entries)

    assert response.status_code == 200
    assert response.json() == {"inserted": 2, "skipped": 0}
    listing = await client.get("/api/v1/articles")
    assert listing.json()["total"] == 2


async def test_duplicate_entries_inside_one_batch_are_collapsed(
    client: AsyncClient,
) -> None:
    entry = article_entry("same-batch")

    response = await ingest(client, [entry, entry])

    assert response.json() == {"inserted": 1, "skipped": 1}
    assert (await client.get("/api/v1/articles")).json()["total"] == 1


async def test_ingest_rejects_an_empty_batch(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/ingest/batch",
        json={"entries": []},
        headers=API_HEADERS,
    )

    assert response.status_code == 422


async def test_ingest_rejects_unknown_fields(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/ingest/batch",
        json={"entries": [article_entry("extra", unexpected="nope")]},
        headers=API_HEADERS,
    )

    assert response.status_code == 422


async def test_legacy_ingest_articles_path_is_gone(client: AsyncClient) -> None:
    """The contract moved from /ingest/articles to /ingest/batch."""

    response = await client.post(
        "/api/v1/ingest/articles",
        json={"entries": [article_entry("legacy")]},
        headers=API_HEADERS,
    )

    assert response.status_code == 404
