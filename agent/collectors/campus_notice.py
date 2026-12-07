"""Collector for a college notice list page (``campus_notice``).

The current implementation reads a captured HTML snapshot from
``agent/fixtures/`` instead of hitting the network, so the parse logic can be
developed and tested offline. ``parse`` is deliberately pure — ``text`` in,
list of dicts out — so replacing the fixture with a live HTTP fetch only means
swapping the ``collect`` body and updating the CSS class selectors below.
"""

from __future__ import annotations

import logging
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

from collectors.common import (
    build_entry,
    clean_category,
    collapse_whitespace,
    parse_date,
    short_hash,
    to_iso_utc,
)

logger = logging.getLogger(__name__)

#: Selectors matched against the target page. If the real page changes markup,
#: this is the only block that needs editing.
ITEM_CLASS = "notice-item"
TITLE_CLASS = "notice-title"
DATE_CLASS = "notice-date"

#: Attribute a page may use to publish an explicit category.
CATEGORY_ATTR = "data-category"

#: Tags that never wrap text. They must not affect how deeply we are nested
#: inside the element currently being captured.
_VOID_TAGS = frozenset(
    {
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "param",
        "source",
        "track",
        "wbr",
    }
)


class _NoticeListParser(HTMLParser):
    """Pull notice rows out of a ``ul.notice-list`` style page.

    Subclassing ``html.parser`` avoids adding BeautifulSoup/lxml as a
    dependency while still surviving whitespace, entity references and nested
    inline tags inside the title anchor.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[dict[str, str | None]] = []
        self._item: dict[str, str | None] | None = None
        self._capture: str | None = None
        self._stack: list[str] = []
        self._buffer: list[str] = []

    # -- HTMLParser hooks -------------------------------------------------
    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()

        if tag == "li" and ITEM_CLASS in classes:
            self._item = {
                "title": "",
                "date": "",
                "category": attributes.get(CATEGORY_ATTR),
                "href": None,
            }
            return

        if self._item is None:
            return

        if self._capture is not None:
            # Nested inline markup inside the element being read.
            if tag not in _VOID_TAGS:
                self._stack.append(tag)
            return

        if tag == "a" and TITLE_CLASS in classes:
            self._item["href"] = attributes.get("href")
            self._begin_capture("title", tag)
        elif tag == "span" and DATE_CLASS in classes:
            self._begin_capture("date", tag)

    def handle_endtag(self, tag: str) -> None:
        if self._item is None:
            return

        if self._capture is not None:
            if tag in _VOID_TAGS:
                return
            if tag in self._stack:
                # Unwind to the matching open tag. Using a membership check
                # instead of a strict top-of-stack comparison keeps sloppy
                # real-world markup from swallowing every later row.
                while self._stack and self._stack.pop() != tag:
                    continue
            if not self._stack:
                self._item[self._capture] = collapse_whitespace("".join(self._buffer))
                self._capture = None
                self._buffer = []
            return

        if tag == "li":
            item = self._item
            self._item = None
            if item is not None and item.get("title"):
                self.items.append(item)

    def handle_data(self, data: str) -> None:
        if self._capture is not None:
            self._buffer.append(data)

    # -- internal ---------------------------------------------------------
    def _begin_capture(self, field: str, tag: str) -> None:
        self._capture = field
        self._stack = [tag]
        self._buffer = []


def _external_id(link: str | None, title: str, date_text: str) -> str:
    """Derive a stable id from the permalink.

    The URL *path* is stable across re-runs while the query string and the
    configured base URL are not, so the path is preferred. Rows without a link
    fall back to a hash of the title and date.
    """

    if link:
        path = urlparse(link).path.strip("/")
        if path:
            return path
    return short_hash(title, date_text)


def parse(
    text: str,
    *,
    source_id: str,
    base_url: str = "",
) -> list[dict[str, object]]:
    """Parse a notice list page into cloud-ready entries.

    Args:
        text: Raw HTML of the notice list page.
        source_id: Value assigned to every entry's ``source_id``.
        base_url: Prefix that turns relative ``href`` values into absolute
            URLs. The cloud rejects non-absolute URLs, so without it a link is
            published as ``null`` rather than guessed.

    Returns:
        One dict per notice, in page order. Rows without a title are dropped.
    """

    parser = _NoticeListParser()
    parser.feed(text)
    parser.close()

    entries: list[dict[str, object]] = []
    for raw in parser.items:
        title = collapse_whitespace(str(raw.get("title") or ""))
        if not title:
            continue

        href = str(raw.get("href") or "").strip()
        link = urljoin(base_url, href) if href else None
        if link is not None and not urlparse(link).scheme:
            # No absolute base was configured, so the link is unusable.
            link = None

        date_text = str(raw.get("date") or "")
        category = clean_category(
            raw.get("category"),
            title,
        )

        entries.append(
            build_entry(
                source_id=source_id,
                external_id=_external_id(href, title, date_text),
                title=title,
                url=link,
                published_at=to_iso_utc(parse_date(date_text)),
                summary=None,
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

    * ``fixture`` (required) — HTML snapshot, relative to the config file.
    * ``base_url`` (optional) — origin used to absolutise relative links.
    """

    fixture = options.get("fixture")
    if not fixture:
        raise ValueError("campus_notice collector requires options.fixture")

    path = Path(str(fixture))
    if not path.is_absolute():
        path = base_dir / path

    logger.debug("campus_notice: reading %s", path)
    text = path.read_text(encoding="utf-8")
    return parse(
        text,
        source_id=source_id,
        base_url=str(options.get("base_url") or ""),
    )
