from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.auth.security import require_api_key
from app.db.session import SessionDep
from app.ingest.schemas import IngestBatchRequest, IngestBatchResponse
from app.ingest.service import ingest_batch

router = APIRouter(prefix="/ingest", tags=["ingest"])


@router.post(
    "/batch",
    response_model=IngestBatchResponse,
    summary="Ingest a batch of articles (agent only)",
    responses={
        401: {"description": "Invalid or missing X-API-Key"},
    },
)
async def ingest_articles(
    payload: IngestBatchRequest,
    session: SessionDep,
    _: Annotated[str, Depends(require_api_key)],
) -> IngestBatchResponse:
    """Insert unseen entries idempotently by (source_id, external_id)."""

    return await ingest_batch(session, payload)
