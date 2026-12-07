from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import AwareDatetime

from app.auth.security import get_optional_client_id
from app.db.session import SessionDep
from app.sync.schemas import SyncChangesResponse
from app.sync.service import get_changes

router = APIRouter(prefix="/sync", tags=["sync"])

ClientIdDep = Annotated[str | None, Depends(get_optional_client_id)]


@router.get(
    "/changes",
    response_model=SyncChangesResponse,
    summary="Pull articles and client state changed since a timestamp",
)
async def pull_changes(
    session: SessionDep,
    token_client_id: ClientIdDep,
    client_id: Annotated[
        str | None,
        Query(
            min_length=1,
            max_length=128,
            description=(
                "Stable client identifier. Only this client's article_states "
                "are returned. A device token takes precedence when both are "
                "supplied."
            ),
        ),
    ] = None,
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

    effective_client_id = token_client_id or client_id
    if effective_client_id is None:
        raise HTTPException(
            status_code=422,
            detail="Provide a device token or a client_id query parameter",
        )
    return await get_changes(
        session,
        since=since,
        client_id=effective_client_id,
    )
