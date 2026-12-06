from __future__ import annotations

from datetime import datetime

from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.articles.models import Article, ArticleStatus
from app.core.time import utc_now
from app.ingest.schemas import (
    IngestArticleItem,
    IngestBatchRequest,
    IngestBatchResponse,
)


def _conflict_ignoring_insert(session: AsyncSession):
    dialect_name = session.get_bind().dialect.name
    if dialect_name == "sqlite":
        return sqlite_insert(Article)
    if dialect_name == "postgresql":
        return postgresql_insert(Article)
    raise RuntimeError(f"Unsupported database dialect for ingestion: {dialect_name}")


def _article_values(item: IngestArticleItem, now: datetime) -> dict[str, object]:
    return {
        "source_id": item.source_id,
        "external_id": item.external_id,
        "title": item.title,
        "url": str(item.url) if item.url is not None else None,
        "summary": item.summary,
        "content": item.content,
        "category": item.category,
        "published_at": item.published_at,
        "status": ArticleStatus.UNREAD,
        # Stated explicitly rather than relying on the column defaults so that
        # created_at and updated_at are the same instant for one batch.
        "created_at": now,
        "updated_at": now,
    }


async def ingest_batch(
    session: AsyncSession,
    batch: IngestBatchRequest,
) -> IngestBatchResponse:
    """Insert unseen entries and skip duplicates by (source_id, external_id).

    Idempotency is enforced by the unique constraint plus ``ON CONFLICT DO
    NOTHING``, not by a read-then-write check, so two concurrent retries from the
    same agent cannot both insert the same entry.

    A skipped entry is never updated: an ingest retry must not overwrite a row
    whose ``status`` or sync cursor moved on since the original insert. That is
    why the statement deliberately ignores conflicts instead of upserting.
    """

    insert_factory = _conflict_ignoring_insert(session)
    now = utc_now()
    inserted = 0

    for item in batch.entries:
        statement = (
            insert_factory.values(**_article_values(item, now))
            .on_conflict_do_nothing(index_elements=["source_id", "external_id"])
            .returning(Article.id)
        )
        result = await session.execute(statement)
        if result.scalar_one_or_none() is not None:
            inserted += 1

    await session.commit()

    return IngestBatchResponse(
        inserted=inserted,
        skipped=len(batch.entries) - inserted,
    )
