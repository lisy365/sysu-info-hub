from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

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
    is_read: bool | None = Field(
        default=None,
        description="Per-device read flag; only set when a device token is sent.",
    )
    is_starred: bool | None = Field(
        default=None,
        description="Per-device starred flag; only set when a device token is sent.",
    )


class ArticleListResponse(BaseModel):
    items: list[ArticleRead]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class ArticleStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ArticleStatus


class ArticleStateUpdate(BaseModel):
    """Partial update of one device's read/starred flags for an article."""

    model_config = ConfigDict(extra="forbid")

    is_read: bool | None = None
    is_starred: bool | None = None

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> ArticleStateUpdate:
        if self.is_read is None and self.is_starred is None:
            raise ValueError("Provide is_read and/or is_starred")
        return self


class ArticleStateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    article_id: int
    is_read: bool
    is_starred: bool
    updated_at: datetime


class SourceCount(BaseModel):
    source_id: str
    article_count: int = Field(ge=0)


class CategoryCount(BaseModel):
    category: str | None
    article_count: int = Field(ge=0)


class SourcesResponse(BaseModel):
    """Distinct sources and categories available for client-side filtering."""

    sources: list[SourceCount]
    categories: list[CategoryCount]
