from httpx import AsyncClient

from tests.factories import article_entry, ingest


async def _seed_three(client: AsyncClient) -> list[dict]:
    response = await ingest(
        client,
        [
            article_entry("n-1", source_id="campus-notice"),
            article_entry("n-2", source_id="campus-notice"),
            article_entry("j-1", source_id="jwxt"),
        ],
    )
    assert response.status_code == 200
    listing = await client.get("/api/v1/articles")
    return listing.json()["items"]


async def test_list_articles_filters_and_paginates(client: AsyncClient) -> None:
    await _seed_three(client)

    all_articles = await client.get("/api/v1/articles")
    assert all_articles.status_code == 200
    assert all_articles.json()["total"] == 3
    assert len(all_articles.json()["items"]) == 3

    filtered = await client.get(
        "/api/v1/articles",
        params={"source_id": "jwxt", "status": "unread"},
    )
    body = filtered.json()
    assert filtered.status_code == 200
    assert body["total"] == 1
    assert body["items"][0]["source_id"] == "jwxt"

    page = await client.get("/api/v1/articles", params={"limit": 2, "offset": 0})
    assert page.json()["total"] == 3
    assert len(page.json()["items"]) == 2
    assert page.json()["limit"] == 2


async def test_get_article_and_missing_article(client: AsyncClient) -> None:
    articles = await _seed_three(client)
    article_id = articles[0]["id"]

    found = await client.get(f"/api/v1/articles/{article_id}")
    missing = await client.get("/api/v1/articles/999999")

    assert found.status_code == 200
    assert found.json()["id"] == article_id
    assert missing.status_code == 404


async def test_mark_article_status_and_filter_by_it(client: AsyncClient) -> None:
    articles = await _seed_three(client)
    article_id = articles[0]["id"]

    updated = await client.patch(
        f"/api/v1/articles/{article_id}/status",
        json={"status": "archived"},
    )

    assert updated.status_code == 200
    assert updated.json()["status"] == "archived"

    archived = await client.get("/api/v1/articles", params={"status": "archived"})
    assert archived.json()["total"] == 1
    assert archived.json()["items"][0]["id"] == article_id


async def test_status_marking_validates_payload_and_missing_article(
    client: AsyncClient,
) -> None:
    articles = await _seed_three(client)
    article_id = articles[0]["id"]

    invalid = await client.patch(
        f"/api/v1/articles/{article_id}/status",
        json={"status": "deleted"},
    )
    missing = await client.patch(
        "/api/v1/articles/999999/status",
        json={"status": "read"},
    )

    assert invalid.status_code == 422
    assert missing.status_code == 404


async def test_article_list_rejects_invalid_pagination(
    client: AsyncClient,
) -> None:
    response = await client.get("/api/v1/articles", params={"limit": 0})

    assert response.status_code == 422
