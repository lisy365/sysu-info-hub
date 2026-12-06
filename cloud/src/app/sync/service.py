from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.articles.models import Article
from app.articles.schemas import ArticleRead
from app.core.time import utc_now
from app.sync.schemas import SyncChangesResponse


async def get_changes(
    session: AsyncSession,
    *,
    since: datetime,
    client_id: str,
) -> SyncChangesResponse:
    """Return every article created or changed after ``since``.

    The cursor is captured before the query, so a concurrent write may be returned
    again on the next poll. Clients should upsert by article id. This timestamp
    approach has no gapless guarantee; introduce a change-log table with a
    monotonic sequence before relying on exactly-once delivery or deletions.
    """

    normalized_since = since.astimezone(UTC)
    server_time = utc_now()

    result = await session.scalars(
        select(Article)
        .where(Article.updated_at > normalized_since)
        .order_by(Article.updated_at.asc(), Article.id.asc())
    )
    articles = list(result.all())

    return SyncChangesResponse(
        client_id=client_id,
        since=normalized_since,
        server_time=server_time,
        next_since=server_time,
        items=[ArticleRead.model_validate(article) for article in articles],
    )
