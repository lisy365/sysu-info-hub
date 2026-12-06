from __future__ import annotations

from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.articles.models import Article, ArticleStatus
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


def _article_values(item: IngestArticleItem) -> dict[str, object]:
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
    }


async def ingest_batch(
    session: AsyncSession,
    batch: IngestBatchRequest,
) -> IngestBatchResponse:
    """Insert unseen entries and silently ignore duplicate natural keys.

    The unique constraint on (source_id, external_id) plus ON CONFLICT is what
    makes concurrent retries from an agent safe. Duplicates are not updated: an
    ingest retry must not overwrite local status changes.
    """

    insert_factory = _conflict_ignoring_insert(session)
    created = 0
    for item in batch.entries:
        statement = (
            insert_factory.values(**_article_values(item))
            .on_conflict_do_nothing(index_elements=["source_id", "external_id"])
            .returning(Article.id)
        )
        result = await session.execute(statement)
        if result.scalar_one_or_none() is not None:
            created += 1

    await session.commit()

    received = len(batch.entries)
    return IngestBatchResponse(
        received=received,
        created=created,
        duplicates=received - created,
    )
