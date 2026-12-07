from __future__ import annotations

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
)


class IngestArticleItem(BaseModel):
    """One normalized entry pushed by a campus agent."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source_id: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
        description="Stable source identifier, for example jwxt or campus-notice.",
    )
    external_id: str = Field(
        min_length=1,
        max_length=255,
        description="The source's own stable id; used for idempotent ingestion.",
    )
    title: str = Field(min_length=1, max_length=512)
    url: HttpUrl | None = None
    summary: str | None = None
    content: str | None = None
    category: str | None = Field(default=None, max_length=64)
    published_at: AwareDatetime | None = None


class IngestBatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entries: list[IngestArticleItem] = Field(min_length=1, max_length=500)


class IngestBatchResponse(BaseModel):
    """Outcome of one batch; ``inserted + skipped == len(entries)``."""

    inserted: int = Field(
        ge=0,
        description="Entries that did not exist and were inserted.",
    )
    skipped: int = Field(
        ge=0,
        description="Entries whose (source_id, external_id) already existed.",
    )
