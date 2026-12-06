"""add article_states

Per-client read/starred state. It exists so ``/sync/changes`` can propagate a
read or starred change by comparing ``article_states.updated_at``, instead of
rewriting the shared ``articles`` row for every client.

Revision ID: 0002_article_states
Revises: 0001_initial
Create Date: 2026-12-06

"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0002_article_states"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "article_states",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_id", sa.String(length=128), nullable=False),
        sa.Column("article_id", sa.Integer(), nullable=False),
        # sa.false() renders as ``false`` on PostgreSQL and ``0`` on SQLite;
        # sa.text("0") would be invalid DDL for a boolean column on PostgreSQL.
        sa.Column(
            "is_read",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column(
            "is_starred",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["article_id"],
            ["articles.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "client_id",
            "article_id",
            name="uq_article_states_client_article",
        ),
    )
    op.create_index(
        "ix_article_states_client_updated_at",
        "article_states",
        ["client_id", "updated_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_article_states_client_updated_at",
        table_name="article_states",
    )
    op.drop_table("article_states")
