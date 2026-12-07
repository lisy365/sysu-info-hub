"""HTTP client that pushes collected entries into the cloud ingest endpoint.

The cloud exposes the route as ``POST {API_V1_PREFIX}/ingest/batch`` and
authenticates agents with the ``X-API-Key`` header. Batching is handled here so
callers never have to think about the 500-entry limit enforced by
``IngestBatchRequest``.
"""

from __future__ import annotations

import logging
from typing import Any, Iterator, Sequence

import requests

logger = logging.getLogger(__name__)

#: The ingest router lives under ``/api/v1`` and defines ``/batch``. Keep
#: this in sync with ``cloud/src/app/ingest/router.py``; ``config.yaml`` can
#: override it through ``ingest_path`` if the cloud route is ever renamed.
DEFAULT_INGEST_PATH = "/api/v1/ingest/batch"

#: ``IngestBatchRequest.entries`` accepts at most 500 items per request.
MAX_BATCH_SIZE = 500

DEFAULT_TIMEOUT_SECONDS = 20.0

#: Header name required by ``app.auth.security.require_api_key``.
API_KEY_HEADER = "X-API-Key"

#: Truncated body length included in error messages.
ERROR_BODY_LIMIT = 300


class SyncError(RuntimeError):
    """Raised when a batch could not be delivered to the cloud."""


def endpoint_url(cloud_base_url: str, path: str = DEFAULT_INGEST_PATH) -> str:
    """Join the configured base URL with the ingest path safely."""

    base = (cloud_base_url or "").strip()
    if not base:
        raise SyncError("cloud_base_url is empty")
    return f"{base.rstrip('/')}/{path.lstrip('/')}"


def chunked(
    items: Sequence[dict[str, object]],
    size: int = MAX_BATCH_SIZE,
) -> Iterator[Sequence[dict[str, object]]]:
    """Yield ``items`` in slices of at most ``size``."""

    if size <= 0:
        raise ValueError("batch size must be positive")
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _zero_summary() -> dict[str, int]:
    return {"inserted": 0, "skipped": 0}


def _read_summary(payload: Any, chunk_size: int) -> dict[str, int]:
    """Validate the ``IngestBatchResponse`` body before trusting it."""

    if not isinstance(payload, dict):
        raise SyncError(f"unexpected response body (not a JSON object): {payload!r}")

    summary = _zero_summary()
    for field in summary:
        value = payload.get(field)
        if not isinstance(value, int) or isinstance(value, bool):
            raise SyncError(f"response is missing integer field {field!r}: {payload!r}")
        summary[field] = value

    counted = summary["inserted"] + summary["skipped"]
    if counted != chunk_size:
        logger.warning(
            "cloud reported inserted+skipped=%d for a batch of %d",
            counted,
            chunk_size,
        )
    return summary


def _error_detail(response: requests.Response) -> str:
    try:
        body = response.text
    except Exception:  # pragma: no cover - body access should not fail
        body = "<unreadable body>"
    body = " ".join(body.split())[:ERROR_BODY_LIMIT]
    hint = ""
    if response.status_code in (401, 403):
        hint = " (check api_key against AGENT_API_KEYS on the cloud)"
    elif response.status_code == 422:
        hint = " (payload rejected by the cloud schema)"
    return f"HTTP {response.status_code}{hint}: {body}"


def post_batch(
    entries: Sequence[dict[str, object]],
    *,
    cloud_base_url: str,
    api_key: str,
    path: str = DEFAULT_INGEST_PATH,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    session: requests.Session | None = None,
) -> dict[str, int]:
    """POST ``entries`` to the cloud ingest endpoint.

    Entries are split into batches of at most :data:`MAX_BATCH_SIZE`. The
    returned dict aggregates ``inserted``/``skipped`` across all batches.

    Raises:
        SyncError: on a missing API key, a transport failure, a non-2xx
            response, or a body that does not match ``IngestBatchResponse``.
    """

    if not api_key or not api_key.strip():
        raise SyncError("api_key is empty; set it in config.yaml")

    if not entries:
        logger.debug("post_batch called with no entries; nothing sent")
        return _zero_summary()

    url = endpoint_url(cloud_base_url, path)
    headers = {API_KEY_HEADER: api_key.strip(), "Accept": "application/json"}
    owns_session = session is None
    http = session or requests.Session()

    totals = _zero_summary()
    try:
        for chunk in chunked(entries):
            payload = {"entries": list(chunk)}
            try:
                response = http.post(
                    url,
                    json=payload,
                    headers=headers,
                    timeout=timeout,
                )
            except requests.RequestException as exc:
                raise SyncError(f"POST {url} failed: {exc}") from exc

            if not response.ok:
                raise SyncError(f"POST {url} failed: {_error_detail(response)}")

            try:
                body = response.json()
            except ValueError as exc:
                raise SyncError(f"POST {url} returned a non-JSON body") from exc

            summary = _read_summary(body, len(chunk))
            for field, value in summary.items():
                totals[field] += value

            logger.debug("batch of %d accepted: %s", len(chunk), summary)
    finally:
        if owns_session:
            http.close()

    logger.info(
        "cloud ingest ok: inserted=%d skipped=%d",
        totals["inserted"],
        totals["skipped"],
    )
    return totals
