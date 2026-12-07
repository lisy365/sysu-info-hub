"""Helpers shared by every collector: time zones, categories, text cleanup.

Collectors stay small because the fiddly bits live here:

* campus sources publish in China Standard Time, but the cloud only accepts
  timezone-aware timestamps;
* the cloud caps ``title`` at 512 chars and ``external_id`` at 255 chars;
* categories must be one of the five values the frontend filters on.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone

#: China Standard Time is a fixed +08:00 offset: the country has observed no
#: daylight saving time since 1991. Using a literal offset instead of
#: ``zoneinfo.ZoneInfo("Asia/Shanghai")`` keeps the agent dependency-free on a
#: blank Windows host, where the IANA database is absent unless the ``tzdata``
#: wheel happens to be installed.
CST = timezone(timedelta(hours=8), "CST")

#: Mirrors the limits enforced by ``app.ingest.schemas.IngestArticleItem``.
MAX_TITLE_LENGTH = 512
MAX_EXTERNAL_ID_LENGTH = 255
MAX_CATEGORY_LENGTH = 64

#: Used when nothing else identifies the kind of notice.
DEFAULT_CATEGORY = "通用"

CATEGORY_COMPETITION = "竞赛"
CATEGORY_EXAM = "考试"
CATEGORY_VOLUNTEER = "志愿"
CATEGORY_TIMETABLE = "课表"

#: First match wins. Keep narrow groups ahead of broad ones, otherwise a
#: "选课" notice would be classified by a generic keyword further down.
CATEGORY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (CATEGORY_COMPETITION, ("竞赛", "大赛", "比赛", "挑战杯", "数学建模", "创新创业")),
    (CATEGORY_EXAM, ("考试", "考核", "考务", "补考", "四六级", "监考", "成绩查询")),
    (CATEGORY_VOLUNTEER, ("志愿", "义工", "公益", "献血")),
    (CATEGORY_TIMETABLE, ("课表", "选课", "排课", "调课", "课程", "学分", "教学安排")),
)

#: ``2026-11-28``, ``2026/11/28``, ``2026年11月28日``, optionally with ``14:30``.
_DATE_RE = re.compile(
    r"(\d{4})\s*[-/年]\s*(\d{1,2})\s*[-/月]\s*(\d{1,2})\s*日?"
    r"(?:[\sT]+(\d{1,2})\s*[:：]\s*(\d{2}))?"
)

#: ``<p>``, ``<br/>`` and friends, left over in RSS descriptions.
_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")


def collapse_whitespace(text: str) -> str:
    """Fold newlines, tabs and runs of spaces into single spaces."""

    return _WHITESPACE_RE.sub(" ", text).strip()


def strip_html(text: str | None) -> str:
    """Drop markup from an RSS description and normalise the leftovers."""

    if not text:
        return ""
    return collapse_whitespace(_TAG_RE.sub(" ", text))


def truncate(text: str, limit: int) -> str:
    """Hard-cut ``text`` to ``limit`` characters, never splitting a code point."""

    if len(text) <= limit:
        return text
    return text[:limit]


def parse_date(value: str | None, *, tz: timezone = CST) -> datetime | None:
    """Parse a notice date into a timezone-aware datetime.

    Returns ``None`` rather than raising: a missing or malformed date must not
    drop the whole notice, because a notice without a date is still useful.
    """

    if not value:
        return None
    match = _DATE_RE.search(str(value))
    if match is None:
        return None

    year, month, day, hour, minute = match.groups()
    try:
        return datetime(
            int(year),
            int(month),
            int(day),
            int(hour or 0),
            int(minute or 0),
            tzinfo=tz,
        )
    except ValueError:
        # Impossible dates such as 2026-02-30.
        return None


def to_iso_utc(moment: datetime | None) -> str | None:
    """Render a datetime as an ISO 8601 string in UTC.

    The cloud validates ``published_at`` as an aware datetime, so every value
    we emit ends in ``+00:00``.
    """

    if moment is None:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=CST)
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def guess_category(*text_parts: str | None) -> str:
    """Infer one of the five categories from titles or descriptions."""

    haystack = " ".join(part for part in text_parts if part)
    if not haystack:
        return DEFAULT_CATEGORY
    for category, keywords in CATEGORY_KEYWORDS:
        if any(keyword in haystack for keyword in keywords):
            return category
    return DEFAULT_CATEGORY


def clean_category(value: str | None, *fallback_text: str | None) -> str:
    """Use an explicit category when the source provides one, else infer it."""

    if value:
        candidate = collapse_whitespace(value)
        if candidate:
            return truncate(candidate, MAX_CATEGORY_LENGTH)
    return guess_category(*fallback_text)


def short_hash(*parts: str) -> str:
    """Build a stable 16-char id from source fragments.

    Only used when a source has neither a guid nor a permalink; it keeps the
    ``(source_id, external_id)`` natural key stable across re-runs.
    """

    digest = hashlib.sha1("\x1f".join(parts).encode("utf-8")).hexdigest()
    return digest[:16]


def build_entry(
    *,
    source_id: str,
    external_id: str,
    title: str,
    url: str | None = None,
    published_at: str | None = None,
    summary: str | None = None,
    category: str,
) -> dict[str, object]:
    """Assemble one entry in exactly the shape the cloud accepts.

    ``app.ingest.schemas.IngestArticleItem`` forbids extra keys, so this helper
    is the single place that decides the field set.
    """

    return {
        "source_id": source_id,
        "external_id": truncate(external_id, MAX_EXTERNAL_ID_LENGTH),
        "title": truncate(title, MAX_TITLE_LENGTH),
        "url": url or None,
        "published_at": published_at,
        "summary": summary or None,
        "category": truncate(category, MAX_CATEGORY_LENGTH),
    }
