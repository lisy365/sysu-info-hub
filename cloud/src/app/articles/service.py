from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.articles.models import Article, ArticleStatus
from app.core.time import utc_now


class ArticleNotFoundError(LookupError):
    """Raised when an article id does not exist."""


async def list_articles(
    session: AsyncSession,
    *,
    source_id: str | None = None,
    status: ArticleStatus | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Article], int]:
    filters = []
    if source_id is not None:
        filters.append(Article.source_id == source_id)
    if status is not None:
        filters.append(Article.status == status)

    total = await session.scalar(
        select(func.count(Article.id)).where(*filters)
    )
    result = await session.scalars(
        select(Article)
        .where(*filters)
        .order_by(Article.updated_at.desc(), Article.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.all()), int(total or 0)


async def get_article(session: AsyncSession, article_id: int) -> Article | None:
    return await session.get(Article, article_id)


async def mark_article_status(
    session: AsyncSession,
    article_id: int,
    new_status: ArticleStatus,
) -> Article:
    article = await get_article(session, article_id)
    if article is None:
        raise ArticleNotFoundError(article_id)

    article.status = new_status
    article.updated_at = utc_now()
    await session.commit()
    await session.refresh(article)
    return article
