from __future__ import annotations

from typing import Any

from httpx import AsyncClient, Response

API_HEADERS = {"X-API-Key": "test-agent-key"}


def article_entry(
    external_id: str = "ext-1",
    *,
    source_id: str = "campus-notice",
    **overrides: Any,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "source_id": source_id,
        "external_id": external_id,
        "title": f"Notice {external_id}",
        "url": f"https://example.sysu.edu.cn/notices/{external_id}",
        "summary": f"Summary for {external_id}",
        "content": f"Full content for {external_id}",
        "category": "notice",
        "published_at": "2026-12-01T08:00:00+08:00",
    }
    payload.update(overrides)
    return payload


async def ingest(
    client: AsyncClient,
    entries: list[dict[str, Any]],
    *,
    headers: dict[str, str] | None = None,
) -> Response:
    return await client.post(
        "/api/v1/ingest/articles",
        json={"entries": entries},
        headers=API_HEADERS if headers is None else headers,
    )
