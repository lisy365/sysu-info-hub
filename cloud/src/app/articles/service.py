from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.articles.models import Article, ArticleState, ArticleStatus
from app.core.time import utc_now


class ArticleNotFoundError(LookupError):
    """Raised when an article id does not exist."""


async def list_articles(
    session: AsyncSession,
    *,
    source_id: str | None = None,
    category: str | None = None,
    status: ArticleStatus | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Article], int]:
    filters = []
    if source_id is not None:
        filters.append(Article.source_id == source_id)
    if category is not None:
        filters.append(Article.category == category)
    if status is not None:
        filters.append(Article.status == status)

    total = await session.scalar(select(func.count(Article.id)).where(*filters))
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


async def states_for_articles(
    session: AsyncSession,
    *,
    client_id: str | None,
    article_ids: list[int],
) -> dict[int, ArticleState]:
    """Load this client's states for the given article ids in one query."""

    if client_id is None or not article_ids:
        return {}
    result = await session.scalars(
        select(ArticleState).where(
            ArticleState.client_id == client_id,
            ArticleState.article_id.in_(article_ids),
        )
    )
    return {state.article_id: state for state in result.all()}


async def get_article_state(
    session: AsyncSession,
    *,
    client_id: str,
    article_id: int,
) -> ArticleState | None:
    return await session.scalar(
        select(ArticleState).where(
            ArticleState.client_id == client_id,
            ArticleState.article_id == article_id,
        )
    )


async def set_article_state(
    session: AsyncSession,
    *,
    client_id: str,
    article_id: int,
    is_read: bool | None = None,
    is_starred: bool | None = None,
) -> ArticleState:
    """Create or patch one ``article_states`` row.

    Only the fields that were supplied change, so "mark read" never silently
    clears a star. ``updated_at`` is bumped explicitly because ``onupdate`` alone
    does not fire when the assigned values are unchanged; ``/sync/changes``
    relies on that timestamp to notice the change.
    """

    if await get_article(session, article_id) is None:
        raise ArticleNotFoundError(article_id)

    state = await get_article_state(
        session,
        client_id=client_id,
        article_id=article_id,
    )
    if state is None:
        state = ArticleState(
            client_id=client_id,
            article_id=article_id,
            is_read=bool(is_read),
            is_starred=bool(is_starred),
        )
        session.add(state)
    else:
        if is_read is not None:
            state.is_read = is_read
        if is_starred is not None:
            state.is_starred = is_starred
    state.updated_at = utc_now()

    await session.commit()
    await session.refresh(state)
    return state


async def list_sources(
    session: AsyncSession,
) -> tuple[list[tuple[str, int]], list[tuple[str | None, int]]]:
    """Aggregate counts per source and per category for filter menus."""

    source_rows = await session.execute(
        select(Article.source_id, func.count(Article.id))
        .group_by(Article.source_id)
        .order_by(Article.source_id.asc())
    )
    category_rows = await session.execute(
        select(Article.category, func.count(Article.id))
        .group_by(Article.category)
        .order_by(Article.category.asc())
    )
    return (
        [(source_id, int(count)) for source_id, count in source_rows.all()],
        [(category, int(count)) for category, count in category_rows.all()],
    )
