from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import AwareDatetime

from app.db.session import SessionDep
from app.sync.schemas import SyncChangesResponse
from app.sync.service import get_changes

router = APIRouter(prefix="/sync", tags=["sync"])


@router.get(
    "/changes",
    response_model=SyncChangesResponse,
    summary="Pull articles and client state changed since a timestamp",
)
async def pull_changes(
    session: SessionDep,
    client_id: Annotated[
        str,
        Query(
            min_length=1,
            max_length=128,
            description=(
                "Stable client identifier. Only this client's article_states "
                "are returned."
            ),
        ),
    ],
    since: Annotated[
        AwareDatetime | None,
        Query(
            description=(
                "ISO 8601 timestamp with timezone. Omit it to receive every "
                "article and state that exists."
            ),
        ),
    ] = None,
) -> SyncChangesResponse:
    """Return articles and this client's state rows updated after ``since``."""

    return await get_changes(session, since=since, client_id=client_id)
