from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.articles.schemas import ArticleRead


class SyncChangesResponse(BaseModel):
    client_id: str
    since: datetime
    server_time: datetime = Field(
        description="Cursor captured before the query. Use next_since for the next poll."
    )
    next_since: datetime = Field(
        description=(
            "Pass this value as the next 'since'. Concurrent writes can cause "
            "duplicate items, so clients should upsert by article id."
        )
    )
    items: list[ArticleRead]
