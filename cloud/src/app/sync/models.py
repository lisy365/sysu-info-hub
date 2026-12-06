"""Sync reads the Article aggregate owned by app.articles.

No sync-specific table is needed for timestamp-based change detection yet. If
gapless ordering or deletion tracking becomes necessary, add a change-log model
in this module and a matching Alembic migration.
"""

from app.articles.models import Article

__all__ = ["Article"]
