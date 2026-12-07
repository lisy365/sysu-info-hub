from __future__ import annotations

from datetime import datetime
from typing import Any

from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.articles.models import Article, ArticleState
from app.core.time import utc_now

API_HEADERS = {"X-API-Key": "test-agent-key"}

INGEST_PATH = "/api/v1/ingest/batch"
SYNC_PATH = "/api/v1/sync/changes"
DEVICE_PATH = "/api/v1/auth/device"


async def device_token(
    client: AsyncClient,
    device_id: str = "test-device-0001",
    *,
    platform: str = "android",
    app_version: str = "1.0.7",
) -> str:
    """Register a device and return its bearer token."""

    response = await client.post(
        DEVICE_PATH,
        json={
            "device_id": device_id,
            "platform": platform,
            "app_version": app_version,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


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
        INGEST_PATH,
        json={"entries": entries},
        headers=API_HEADERS if headers is None else headers,
    )


async def sync(
    client: AsyncClient,
    *,
    client_id: str | None = "windows-1",
    since: datetime | str | None = None,
) -> Response:
    """Call /sync/changes; ``client_id=None`` omits it to test the 422 path."""

    params: dict[str, Any] = {}
    if client_id is not None:
        params["client_id"] = client_id
    if isinstance(since, datetime):
        params["since"] = since.isoformat()
    elif since is not None:
        params["since"] = since
    return await client.get(SYNC_PATH, params=params)


async def add_article(
    session: AsyncSession,
    external_id: str = "db-1",
    *,
    source_id: str = "campus-notice",
    updated_at: datetime | None = None,
    title: str | None = None,
) -> Article:
    """Insert an article directly, so a test can pin ``updated_at`` exactly."""

    timestamp = updated_at or utc_now()
    article = Article(
        source_id=source_id,
        external_id=external_id,
        title=title or f"Notice {external_id}",
        created_at=timestamp,
        updated_at=timestamp,
    )
    session.add(article)
    await session.commit()
    await session.refresh(article)
    return article


async def add_state(
    session: AsyncSession,
    article_id: int,
    *,
    client_id: str = "windows-1",
    is_read: bool = False,
    is_starred: bool = False,
    updated_at: datetime | None = None,
) -> ArticleState:
    """Insert an article_states row directly; there is no write endpoint yet."""

    state = ArticleState(
        client_id=client_id,
        article_id=article_id,
        is_read=is_read,
        is_starred=is_starred,
        updated_at=updated_at or utc_now(),
    )
    session.add(state)
    await session.commit()
    await session.refresh(state)
    return state
