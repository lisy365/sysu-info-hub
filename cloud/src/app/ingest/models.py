"""Ingest writes the Article aggregate owned by app.articles.

The re-export keeps the domain layering explicit without defining a second copy
of the ORM model:

    agent payload -> app.ingest.service -> app.articles.models.Article
"""

from app.articles.models import Article

__all__ = ["Article"]
