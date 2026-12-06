from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.articles.models import ArticleStatus


class ArticleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_id: str
    external_id: str
    title: str
    url: str | None
    summary: str | None
    content: str | None
    category: str | None
    published_at: datetime | None
    status: ArticleStatus
    created_at: datetime
    updated_at: datetime


class ArticleListResponse(BaseModel):
    items: list[ArticleRead]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class ArticleStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ArticleStatus
