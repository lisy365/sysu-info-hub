from __future__ import annotations

from httpx import AsyncClient

from tests.factories import article_entry, ingest


async def test_sources_empty_dataset(client: AsyncClient) -> None:
    response = await client.get("/api/v1/articles/sources")

    assert response.status_code == 200
    assert response.json() == {"sources": [], "categories": []}


async def test_sources_and_categories_are_aggregated(client: AsyncClient) -> None:
    response = await ingest(
        client,
        [
            article_entry("src-1", source_id="campus-notice"),
            article_entry("src-2", source_id="campus-notice"),
            article_entry("src-3", source_id="jwxt", category="exam"),
            article_entry("src-4", source_id="jwb", category="notice"),
        ],
    )
    assert response.status_code == 200

    body = (await client.get("/api/v1/articles/sources")).json()
    assert body["sources"] == [
        {"source_id": "campus-notice", "article_count": 2},
        {"source_id": "jwb", "article_count": 1},
        {"source_id": "jwxt", "article_count": 1},
    ]
    assert body["categories"] == [
        {"category": "exam", "article_count": 1},
        {"category": "notice", "article_count": 3},
    ]


async def test_articles_filter_by_category(client: AsyncClient) -> None:
    await ingest(
        client,
        [
            article_entry("cat-1", category="notice"),
            article_entry("cat-2", category="exam"),
            article_entry("cat-3", category="exam"),
        ],
    )

    exams = await client.get("/api/v1/articles", params={"category": "exam"})
    missing = await client.get(
        "/api/v1/articles",
        params={"category": "does-not-exist"},
    )

    assert exams.status_code == 200
    assert exams.json()["total"] == 2
    assert {item["external_id"] for item in exams.json()["items"]} == {
        "cat-2",
        "cat-3",
    }
    assert missing.status_code == 200
    assert missing.json()["total"] == 0
    assert missing.json()["items"] == []
