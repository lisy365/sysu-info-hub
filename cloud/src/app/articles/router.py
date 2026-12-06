from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from app.articles.models import ArticleStatus
from app.articles.schemas import (
    ArticleListResponse,
    ArticleRead,
    ArticleStatusUpdate,
)
from app.articles.service import (
    ArticleNotFoundError,
    get_article,
    list_articles,
    mark_article_status,
)
from app.db.session import SessionDep

router = APIRouter(prefix="/articles", tags=["articles"])


@router.get("", response_model=ArticleListResponse, summary="List articles")
async def read_articles(
    session: SessionDep,
    source_id: Annotated[str | None, Query(max_length=64)] = None,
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
        status=article_status,
        limit=limit,
        offset=offset,
    )
    return ArticleListResponse(
        items=[ArticleRead.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{article_id}",
    response_model=ArticleRead,
    summary="Get one article",
    responses={404: {"description": "Article not found"}},
)
async def read_article(session: SessionDep, article_id: int) -> ArticleRead:
    article = await get_article(session, article_id)
    if article is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found",
        )
    return ArticleRead.model_validate(article)


@router.patch(
    "/{article_id}/status",
    response_model=ArticleRead,
    summary="Mark an article status",
    responses={404: {"description": "Article not found"}},
)
async def update_article_status(
    session: SessionDep,
    article_id: int,
    payload: ArticleStatusUpdate,
) -> ArticleRead:
    # TODO: require a JWT user once /auth/token is backed by real accounts.
    try:
        article = await mark_article_status(session, article_id, payload.status)
    except ArticleNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Article not found",
        ) from exc
    return ArticleRead.model_validate(article)
