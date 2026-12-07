from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.articles.models import ArticleState, ArticleStatus
from app.articles.schemas import (
    ArticleListResponse,
    ArticleRead,
    ArticleStateRead,
    ArticleStateUpdate,
    ArticleStatusUpdate,
    CategoryCount,
    SourceCount,
    SourcesResponse,
)
from app.articles.service import (
    ArticleNotFoundError,
    get_article,
    get_article_state,
    list_articles,
    list_sources,
    mark_article_status,
    set_article_state,
    states_for_articles,
)
from app.auth.security import get_optional_client_id, require_client_id
from app.db.session import SessionDep

router = APIRouter(prefix="/articles", tags=["articles"])

ClientIdDep = Annotated[str | None, Depends(get_optional_client_id)]
RequiredClientIdDep = Annotated[str, Depends(require_client_id)]


def _to_read(
    article,
    state: ArticleState | None,
    *,
    authenticated: bool,
) -> ArticleRead:
    """Attach this device's flags to an article payload.

    Anonymous callers get ``None`` (unknown) instead of a misleading ``False``;
    authenticated callers always get concrete booleans, with a missing row
    meaning "not read, not starred".
    """

    payload = ArticleRead.model_validate(article)
    if state is not None:
        payload.is_read = state.is_read
        payload.is_starred = state.is_starred
    elif authenticated:
        payload.is_read = False
        payload.is_starred = False
    return payload


@router.get("", response_model=ArticleListResponse, summary="List articles")
async def read_articles(
    session: SessionDep,
    client_id: ClientIdDep,
    source_id: Annotated[str | None, Query(max_length=64)] = None,
    category: Annotated[str | None, Query(max_length=64)] = None,
    article_status: Annotated[
        ArticleStatus | None,
        Query(alias="status", description="Filter by article status"),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ArticleListResponse:
    items, total = await list_articles(
        session,
        source_id=source_id,
        category=category,
        status=article_status,
        limit=limit,
        offset=offset,
    )
    states = await states_for_articles(
        session,
        client_id=client_id,
        article_ids=[item.id for item in items],
    )
    return ArticleListResponse(
        items=[
            _to_read(
                item,
                states.get(item.id),
                authenticated=client_id is not None,
            )
            for item in items
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/sources",
    response_model=SourcesResponse,
    summary="List distinct sources and categories with counts",
)
async def read_sources(session: SessionDep) -> SourcesResponse:
    """Return the filter menu: counts per ``source_id`` and per ``category``."""

    sources, categories = await list_sources(session)
    return SourcesResponse(
        sources=[
            SourceCount(source_id=source_id, article_count=count)
            for source_id, count in sources
        ],
        categories=[
            CategoryCount(category=category, article_count=count)
            for category, count in categories
        ],
    )


@router.get(
    "/{article_id}",
    response_model=ArticleRead,
    summary="Get one article",
    responses={404: {"description": "Article not found"}},
)
async def read_article(
    session: SessionDep,
    article_id: int,
    client_id: ClientIdDep,
) -> ArticleRead:
    article = await get_article(session, article_id)
    if article is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found",
        )
    state = (
        await get_article_state(
            session,
            client_id=client_id,
            article_id=article_id,
        )
        if client_id is not None
        else None
    )
    return _to_read(article, state, authenticated=client_id is not None)


@router.patch(
    "/{article_id}/state",
    response_model=ArticleStateRead,
    summary="Mark this device's read/starred state for an article",
    responses={
        401: {"description": "Missing or invalid device token"},
        404: {"description": "Article not found"},
    },
)
async def update_article_state(
    session: SessionDep,
    article_id: int,
    payload: ArticleStateUpdate,
    client_id: RequiredClientIdDep,
) -> ArticleStateRead:
    """Upsert this device's row in ``article_states``.

    Requires a device token: read/starred state belongs to one installation, so
    an anonymous request has nobody to attribute the change to.
    """

    try:
        state = await set_article_state(
            session,
            client_id=client_id,
            article_id=article_id,
            is_read=payload.is_read,
            is_starred=payload.is_starred,
        )
    except ArticleNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found",
        ) from exc
    return ArticleStateRead.model_validate(state)


@router.patch(
    "/{article_id}/status",
    response_model=ArticleRead,
    summary="Mark the shared article status",
    responses={404: {"description": "Article not found"}},
)
async def update_article_status(
    session: SessionDep,
    article_id: int,
    payload: ArticleStatusUpdate,
) -> ArticleRead:
    """Update the shared ``articles.status`` column (legacy, not per device).

    Per-device read state lives in ``PATCH /articles/{id}/state``. This endpoint
    is kept for the future web/admin view, which works on the shared row.
    """

    try:
        article = await mark_article_status(session, article_id, payload.status)
    except ArticleNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found",
        ) from exc
    return ArticleRead.model_validate(article)
