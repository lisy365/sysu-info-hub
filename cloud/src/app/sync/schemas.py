from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.articles.schemas import ArticleRead


class ArticleStateChange(BaseModel):
    """One read/starred change belonging to the requesting client."""

    model_config = ConfigDict(from_attributes=True)

    article_id: int
    is_read: bool
    is_starred: bool
    updated_at: datetime


class SyncChangesResponse(BaseModel):
    """Two delta streams plus the cursor to send back as the next ``since``."""

    client_id: str
    since: datetime | None = Field(
        description="Echo of the requested cursor; null when it was omitted.",
    )
    server_time: datetime = Field(
        description=(
            "Server clock captured before the queries. Clients pass this value "
            "back as 'since' on the next poll."
        ),
    )
    articles: list[ArticleRead] = Field(
        description="Articles whose updated_at is strictly greater than 'since'.",
    )
    article_states: list[ArticleStateChange] = Field(
        description=(
            "Read/starred rows of the requesting client whose updated_at is "
            "strictly greater than 'since'."
        ),
    )
