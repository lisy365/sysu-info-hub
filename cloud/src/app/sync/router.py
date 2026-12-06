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
    summary="Pull articles created or changed since a timestamp",
)
async def pull_changes(
    session: SessionDep,
    since: Annotated[
        AwareDatetime,
        Query(description="ISO 8601 timestamp with timezone, e.g. 2026-01-01T00:00:00Z"),
    ],
    client_id: Annotated[
        str,
        Query(
            min_length=1,
            max_length=128,
            description="Stable client identifier for diagnostics and future cursors.",
        ),
    ],
) -> SyncChangesResponse:
    return await get_changes(session, since=since, client_id=client_id)
