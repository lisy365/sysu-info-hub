"""Collector for a WeChat public-account RSS feed (``wechat_rss``).

Like ``campus_notice``, this reads a local snapshot from ``agent/fixtures/``
instead of performing an HTTP request. The parse step only depends on
``xml.etree.ElementTree`` from the standard library, so swapping the fixture
for a real fetch is a one-function change.
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ElementTree
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from collectors.common import (
    CST,
    build_entry,
    clean_category,
    collapse_whitespace,
    short_hash,
    strip_html,
    to_iso_utc,
)

logger = logging.getLogger(__name__)

#: Longer descriptions are cut down to a list-view teaser.
SUMMARY_LIMIT = 300


def _local_name(tag: str) -> str:
    """Drop the ``{namespace}`` prefix ElementTree puts on nested tags."""

    return tag.rsplit("}", 1)[-1].lower()


def _child_text(element: ElementTree.Element, *names: str) -> str | None:
    """Return the first non-empty child text matching any of ``names``."""

    wanted = {name.lower() for name in names}
    for child in element:
        if _local_name(child.tag) in wanted:
            text = (child.text or "").strip()
            if text:
                return text
    return None


def _parse_pub_date(value: str | None) -> str | None:
    """Convert an RFC 2822 ``pubDate`` into an aware UTC ISO 8601 string.

    Feeds are inconsistent here: some omit the timezone, some use a legacy
    format ``email.utils`` refuses. A bad date must not drop the entry, so
    failures degrade to ``None``.
    """

    if not value:
        return None
    try:
        moment = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        logger.debug("wechat_rss: unparseable pubDate %r", value)
        return None

    if moment.tzinfo is None:
        # A timezone-less pubDate is conventionally local time.
        moment = moment.replace(tzinfo=CST)

    return to_iso_utc(moment)


def _external_id(guid: str | None, link: str | None, title: str) -> str:
    """Prefer the feed's own id, then the permalink, then a stable hash."""

    if guid:
        return guid
    if link:
        path = urlparse(link).path.strip("/")
        if path:
            return path
    return short_hash(title)


def _absolute_url(link: str | None, base_url: str) -> str | None:
    """Reject non-absolute links, which the cloud would refuse anyway."""

    if not link:
        return None
    if urlparse(link).scheme:
        return link
    if base_url:
        return f"{base_url.rstrip('/')}/{link.lstrip('/')}"
    return None


def parse(
    text: str,
    *,
    source_id: str,
    base_url: str = "",
) -> list[dict[str, object]]:
    """Parse an RSS 2.0 document into cloud-ready entries.

    Args:
        text: Raw XML of the feed.
        source_id: Value assigned to every entry's ``source_id``.
        base_url: Prefix for relative links. Feeds normally publish absolute
            links, so this is only a safety net.

    Returns:
        One dict per ``<item>``, in feed order. Items without a title are
        dropped because the cloud requires a non-empty title.
    """

    root = ElementTree.fromstring(text)

    entries: list[dict[str, object]] = []
    for element in root.iter():
        if _local_name(element.tag) not in {"item", "entry"}:
            continue

        title = collapse_whitespace(_child_text(element, "title") or "")
        if not title:
            continue

        link = _absolute_url(_child_text(element, "link"), base_url)
        guid = _child_text(element, "guid", "id")
        description = _child_text(element, "description", "summary")

        category = clean_category(_child_text(element, "category"), title, description)

        entries.append(
            build_entry(
                source_id=source_id,
                external_id=_external_id(guid, link, title),
                title=title,
                url=link,
                published_at=_parse_pub_date(_child_text(element, "pubdate", "published")),
                summary=strip_html(description)[:SUMMARY_LIMIT] or None,
                category=category,
            )
        )

    return entries


def collect(
    options: dict[str, Any],
    *,
    source_id: str,
    base_dir: Path,
) -> list[dict[str, object]]:
    """Read the fixture and delegate to :func:`parse`.

    ``options`` comes from ``config.yaml``:

    * ``fixture`` (required) — RSS snapshot, relative to the config file.
    * ``base_url`` (optional) — origin used to absolutise relative links.
    """

    fixture = options.get("fixture")
    if not fixture:
        raise ValueError("wechat_rss collector requires options.fixture")

    path = Path(str(fixture))
    if not path.is_absolute():
        path = base_dir / path

    logger.debug("wechat_rss: reading %s", path)
    text = path.read_text(encoding="utf-8")
    return parse(
        text,
        source_id=source_id,
        base_url=str(options.get("base_url") or ""),
    )
