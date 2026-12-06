from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import Boolean, Enum as SAEnum, ForeignKey
from sqlalchemy import Index, String, Text, UniqueConstraint, false, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utc_now
from app.db.base import Base
from app.db.types import UTCDateTime


class ArticleStatus(StrEnum):
    UNREAD = "unread"
    READ = "read"
    ARCHIVED = "archived"


class Article(Base):
    """A normalized campus information entry reported by an agent."""

    __tablename__ = "articles"
    __table_args__ = (
        UniqueConstraint(
            "source_id",
            "external_id",
            name="uq_articles_source_external",
        ),
        Index("ix_articles_updated_at_id", "updated_at", "id"),
        Index("ix_articles_source_status", "source_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    source_id: Mapped[str] = mapped_column(String(64), nullable=False)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), nullable=True
    )
    status: Mapped[ArticleStatus] = mapped_column(
        SAEnum(
            ArticleStatus,
            name="article_status",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        default=ArticleStatus.UNREAD,
        server_default=ArticleStatus.UNREAD.value,
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        default=utc_now,
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return (
            f"Article(id={self.id!r}, source_id={self.source_id!r}, "
            f"external_id={self.external_id!r})"
        )


class ArticleState(Base):
    """Per-client read/starred state for one article.

    Read and starred flags are deliberately *not* stored on ``articles``: one
    article is shared by every client, while each client tracks its own state.
    ``updated_at`` is what ``/sync/changes`` compares against, so a state change
    propagates to the owning client without touching the article row.
    """

    __tablename__ = "article_states"
    __table_args__ = (
        UniqueConstraint(
            "client_id",
            "article_id",
            name="uq_article_states_client_article",
        ),
        Index(
            "ix_article_states_client_updated_at",
            "client_id",
            "updated_at",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    client_id: Mapped[str] = mapped_column(String(128), nullable=False)
    article_id: Mapped[int] = mapped_column(
        ForeignKey("articles.id", ondelete="CASCADE"),
        nullable=False,
    )
    is_read: Mapped[bool] = mapped_column(
        Boolean(),
        default=False,
        server_default=false(),
        nullable=False,
    )
    is_starred: Mapped[bool] = mapped_column(
        Boolean(),
        default=False,
        server_default=false(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return (
            f"ArticleState(client_id={self.client_id!r}, "
            f"article_id={self.article_id!r}, is_read={self.is_read!r}, "
            f"is_starred={self.is_starred!r})"
        )
