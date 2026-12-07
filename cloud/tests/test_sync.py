from datetime import UTC, datetime, timedelta, timezone

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.factories import add_article, add_state, article_entry, ingest, sync

#: Pinned cursor used by the deterministic boundary tests.
BASE = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


async def test_sync_requires_client_id(client: AsyncClient) -> None:
    response = await sync(client, client_id=None)

    assert response.status_code == 422


async def test_sync_rejects_a_naive_timestamp(client: AsyncClient) -> None:
    response = await sync(client, since="2026-01-01T00:00:00")

    assert response.status_code == 422


async def test_sync_without_since_returns_everything(client: AsyncClient) -> None:
    await ingest(client, [article_entry("all-1"), article_entry("all-2")])

    response = await sync(client)
    body = response.json()

    assert response.status_code == 200
    assert body["client_id"] == "windows-1"
    assert body["since"] is None
    assert body["server_time"]
    assert sorted(item["external_id"] for item in body["articles"]) == [
        "all-1",
        "all-2",
    ]
    assert body["article_states"] == []


async def test_since_boundary_is_strictly_greater_than(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """A row stamped exactly at the cursor must not be returned."""

    await add_article(session, "boundary", updated_at=BASE)

    at_cursor = (await sync(client, since=BASE)).json()
    one_microsecond_before = (
        await sync(client, since=BASE - timedelta(microseconds=1))
    ).json()
    one_microsecond_after = (
        await sync(client, since=BASE + timedelta(microseconds=1))
    ).json()

    assert at_cursor["articles"] == []
    assert one_microsecond_after["articles"] == []
    assert [item["external_id"] for item in one_microsecond_before["articles"]] == [
        "boundary"
    ]


async def test_sync_reports_a_state_change_without_an_article_change(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    """The point of comparing updated_at: read/starred syncs on its own."""

    article = await add_article(session, "state-1", updated_at=BASE)
    await add_state(
        session,
        article.id,
        client_id="windows-1",
        is_read=True,
        is_starred=True,
        updated_at=BASE + timedelta(minutes=5),
    )

    body = (await sync(client, since=BASE + timedelta(minutes=1))).json()

    assert body["articles"] == []
    assert len(body["article_states"]) == 1

    state = body["article_states"][0]
    assert state["article_id"] == article.id
    assert state["is_read"] is True
    assert state["is_starred"] is True
    assert state["updated_at"]


async def test_state_change_is_not_replayed_after_cursor_advances(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    article = await add_article(session, "state-2", updated_at=BASE)
    await add_state(
        session,
        article.id,
        updated_at=BASE + timedelta(minutes=5),
    )

    first = (await sync(client, since=BASE)).json()
    second = (await sync(client, since=first["server_time"])).json()

    assert len(first["article_states"]) == 1
    assert second["articles"] == []
    assert second["article_states"] == []


async def test_state_rows_are_scoped_to_the_requesting_client(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    article = await add_article(session, "state-3", updated_at=BASE)
    await add_state(
        session,
        article.id,
        client_id="windows-1",
        is_read=True,
        updated_at=BASE + timedelta(minutes=1),
    )
    await add_state(
        session,
        article.id,
        client_id="macbook-2",
        is_starred=True,
        updated_at=BASE + timedelta(minutes=2),
    )

    mine = (await sync(client, client_id="windows-1")).json()
    theirs = (await sync(client, client_id="macbook-2")).json()
    stranger = (await sync(client, client_id="unknown-client")).json()

    assert len(mine["article_states"]) == 1
    assert mine["article_states"][0]["is_read"] is True
    assert mine["article_states"][0]["is_starred"] is False

    assert len(theirs["article_states"]) == 1
    assert theirs["article_states"][0]["is_read"] is False
    assert theirs["article_states"][0]["is_starred"] is True

    assert stranger["article_states"] == []


async def test_server_time_works_as_the_next_cursor(client: AsyncClient) -> None:
    empty = (await sync(client)).json()

    await ingest(client, [article_entry("cursor-1")])
    changed = (await sync(client, since=empty["server_time"])).json()

    assert [item["external_id"] for item in changed["articles"]] == ["cursor-1"]

    settled = (await sync(client, since=changed["server_time"])).json()
    assert settled["articles"] == []
    assert settled["article_states"] == []


async def test_sync_accepts_a_non_utc_offset(
    client: AsyncClient,
    session: AsyncSession,
) -> None:
    await add_article(session, "tz", updated_at=BASE)
    same_instant = BASE.astimezone(timezone(timedelta(hours=8)))

    at_cursor = (await sync(client, since=same_instant)).json()
    before = (
        await sync(client, since=same_instant - timedelta(microseconds=1))
    ).json()

    assert at_cursor["articles"] == []
    assert [item["external_id"] for item in before["articles"]] == ["tz"]


async def test_sync_with_future_cursor_returns_nothing(client: AsyncClient) -> None:
    await ingest(client, [article_entry("future-1")])
    future = datetime.now(UTC) + timedelta(days=1)

    body = (await sync(client, since=future)).json()

    assert body["articles"] == []
    assert body["article_states"] == []
