"""initial articles schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-06

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    article_status = sa.Enum(
        "unread",
        "read",
        "archived",
        name="article_status",
        native_enum=False,
        create_constraint=True,
        length=16,
    )

    op.create_table(
        "articles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_id", sa.String(length=64), nullable=False),
        sa.Column("external_id", sa.String(length=255), nullable=False),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("category", sa.String(length=64), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "status",
            article_status,
            server_default=sa.text("'unread'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_id",
            "external_id",
            name="uq_articles_source_external",
        ),
    )
    op.create_index(
        "ix_articles_source_status",
        "articles",
        ["source_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_articles_updated_at_id",
        "articles",
        ["updated_at", "id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_articles_updated_at_id", table_name="articles")
    op.drop_index("ix_articles_source_status", table_name="articles")
    op.drop_table("articles")
