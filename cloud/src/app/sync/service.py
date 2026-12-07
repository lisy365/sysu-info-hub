from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.articles.models import Article, ArticleState
from app.articles.schemas import ArticleRead
from app.core.time import utc_now
from app.sync.schemas import ArticleStateChange, SyncChangesResponse


def _newer_than(statement: Select, column, since: datetime | None) -> Select:
    """Apply the ``> since`` cursor filter, or return everything when omitted."""

    if since is None:
        return statement
    return statement.where(column > since)


async def get_changes(
    session: AsyncSession,
    *,
    since: datetime | None,
    client_id: str,
) -> SyncChangesResponse:
    """Return everything that changed after ``since``, in two streams.

    ``articles`` covers new entries and edits to shared content. ``article_states``
    covers this client's read/starred flags. Both are selected on ``updated_at``
    precisely so that marking an article read is visible to a client even though
    no article row changed -- that is the reason state lives in its own table.

    Boundary behaviour: the comparison is *strictly* greater than ``since``. A row
    stamped exactly at the cursor is not returned, so a client that passes back
    the ``server_time`` of a previous response never re-receives the rows it
    already saw.

    State rows are filtered by ``client_id``: the payload carries no client id per
    row, so returning another client's flags would be both uninterpretable and a
    privacy leak.
    """

    # Captured before the queries: a write that commits during the request is
    # then guaranteed to have updated_at > server_time and shows up next poll.
    server_time = utc_now()
    normalized_since = since.astimezone(UTC) if since is not None else None

    articles_statement = _newer_than(
        select(Article),
        Article.updated_at,
        normalized_since,
    ).order_by(Article.updated_at.asc(), Article.id.asc())

    states_statement = _newer_than(
        select(ArticleState).where(ArticleState.client_id == client_id),
        ArticleState.updated_at,
        normalized_since,
    ).order_by(ArticleState.updated_at.asc(), ArticleState.id.asc())

    articles = list((await session.scalars(articles_statement)).all())
    states = list((await session.scalars(states_statement)).all())

    return SyncChangesResponse(
        client_id=client_id,
        since=normalized_since,
        server_time=server_time,
        articles=[ArticleRead.model_validate(article) for article in articles],
        article_states=[
            ArticleStateChange.model_validate(state) for state in states
        ],
    )
