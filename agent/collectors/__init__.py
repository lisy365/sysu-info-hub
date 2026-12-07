"""Collector registry.

Adding a data source means writing a module that exposes::

    parse(text, *, source_id, base_url="") -> list[dict]
    collect(options, *, source_id, base_dir) -> list[dict]

and registering it in :data:`COLLECTORS`. ``run.py`` only ever talks to this
package, never to individual collectors.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Protocol

from collectors import campus_notice, wechat_rss

logger = logging.getLogger(__name__)


class CollectorModule(Protocol):
    """Structural type every collector module must satisfy."""

    def collect(
        self,
        options: dict[str, Any],
        *,
        source_id: str,
        base_dir: Path,
    ) -> list[dict[str, object]]: ...


#: ``config.yaml`` refers to a collector by the key used here.
COLLECTORS: dict[str, CollectorModule] = {
    "campus_notice": campus_notice,
    "wechat_rss": wechat_rss,
}


def available_collectors() -> tuple[str, ...]:
    """Names accepted by the ``collector`` field in ``config.yaml``."""

    return tuple(sorted(COLLECTORS))


def get_collector(name: str) -> CollectorModule:
    """Look up a collector, raising a helpful error when it is unknown."""

    try:
        return COLLECTORS[name]
    except KeyError:
        raise KeyError(
            f"unknown collector {name!r}; available: {', '.join(available_collectors())}"
        ) from None


def collect_source(
    *,
    collector: str,
    source_id: str,
    options: dict[str, Any],
    base_dir: Path,
) -> list[dict[str, object]]:
    """Run one collector and return its entries."""

    module = get_collector(collector)
    return module.collect(options, source_id=source_id, base_dir=base_dir)


__all__ = [
    "COLLECTORS",
    "CollectorModule",
    "available_collectors",
    "collect_source",
    "get_collector",
]
