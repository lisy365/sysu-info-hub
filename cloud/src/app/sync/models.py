"""Sync reads the aggregates owned by app.articles.

Two tables feed ``/sync/changes``:

* ``articles``       -- entries whose ``updated_at`` moved past the cursor.
* ``article_states`` -- per-client read/starred rows for the calling client.

Both models live in :mod:`app.articles.models` because that domain owns the
schema; this module only re-exports them so the sync layer reads through one
import path. If gapless ordering or deletion tracking becomes necessary, add a
change-log model here and a matching Alembic migration.
"""

from app.articles.models import Article, ArticleState

__all__ = ["Article", "ArticleState"]
