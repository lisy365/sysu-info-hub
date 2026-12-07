"""Campus collection agent entry point.

Reads ``config.yaml``, runs every enabled collector on a fixed interval, and
pushes the collected entries to the cloud ingest endpoint.

Usage::

    python run.py            # run forever, one cycle per interval_minutes
    python run.py --once     # run a single cycle and exit (handy for debugging)

Exit codes: ``0`` success, ``1`` the upload of a ``--once`` run failed, ``2``
the configuration is invalid.
"""

from __future__ import annotations

import argparse
import logging
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from collectors import available_collectors, collect_source
from sync_client import DEFAULT_INGEST_PATH, SyncError, post_batch

logger = logging.getLogger("agent")

#: ``config.yaml`` sits next to this script so it works from any working dir.
DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "config.yaml"

#: Mirrors the ``source_id`` constraint in ``app.ingest.schemas``.
SOURCE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
MAX_SOURCE_ID_LENGTH = 64

REQUIRED_KEYS = ("cloud_base_url", "api_key", "interval_minutes", "sources")


class ConfigError(RuntimeError):
    """Raised when ``config.yaml`` cannot be used."""


@dataclass(frozen=True)
class SourceConfig:
    """One entry of the ``sources`` list in ``config.yaml``."""

    id: str
    name: str
    collector: str
    enabled: bool
    options: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AgentConfig:
    """Validated contents of ``config.yaml``."""

    cloud_base_url: str
    api_key: str
    interval_minutes: float
    ingest_path: str
    sources: tuple[SourceConfig, ...]


# --------------------------------------------------------------------------
# configuration
# --------------------------------------------------------------------------
def _require_text(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{field_name} must be a non-empty string")
    return value.strip()


def _parse_source(raw: Any, index: int) -> SourceConfig:
    where = f"sources[{index}]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} must be a mapping")

    source_id = _require_text(raw.get("id"), f"{where}.id")
    if len(source_id) > MAX_SOURCE_ID_LENGTH:
        raise ConfigError(f"{where}.id must be at most {MAX_SOURCE_ID_LENGTH} chars")
    if not SOURCE_ID_PATTERN.match(source_id):
        raise ConfigError(
            f"{where}.id {source_id!r} does not match {SOURCE_ID_PATTERN.pattern}"
        )

    collector = _require_text(raw.get("collector"), f"{where}.collector")
    if collector not in available_collectors():
        raise ConfigError(
            f"{where}.collector {collector!r} is unknown; "
            f"available: {', '.join(available_collectors())}"
        )

    enabled = raw.get("enabled", True)
    if not isinstance(enabled, bool):
        raise ConfigError(f"{where}.enabled must be true or false")

    options = raw.get("options") or {}
    if not isinstance(options, dict):
        raise ConfigError(f"{where}.options must be a mapping")

    name = raw.get("name")
    return SourceConfig(
        id=source_id,
        name=_require_text(name, f"{where}.name") if name is not None else source_id,
        collector=collector,
        enabled=enabled,
        options=dict(options),
    )


def load_config(path: Path) -> AgentConfig:
    """Load and validate ``config.yaml``.

    Validation happens up front so a typo fails immediately instead of showing
    up as a 422 from the cloud hours later.
    """

    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise ConfigError(
            f"config file not found: {path}\n"
            f"copy agent/config.yaml and fill in cloud_base_url / api_key"
        ) from exc
    except OSError as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc

    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path} is not valid YAML: {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigError(f"{path} must contain a YAML mapping at the top level")

    missing = [key for key in REQUIRED_KEYS if key not in raw]
    if missing:
        raise ConfigError(f"{path} is missing required keys: {', '.join(missing)}")

    cloud_base_url = _require_text(raw["cloud_base_url"], "cloud_base_url").rstrip("/")
    if not cloud_base_url.startswith(("http://", "https://")):
        raise ConfigError("cloud_base_url must start with http:// or https://")

    api_key = _require_text(raw["api_key"], "api_key")

    interval = raw["interval_minutes"]
    if isinstance(interval, bool) or not isinstance(interval, (int, float)):
        raise ConfigError("interval_minutes must be a number")
    if interval <= 0:
        raise ConfigError("interval_minutes must be greater than 0")

    ingest_path = raw.get("ingest_path") or DEFAULT_INGEST_PATH
    if not isinstance(ingest_path, str) or not ingest_path.strip():
        raise ConfigError("ingest_path must be a non-empty string")

    raw_sources = raw["sources"]
    if not isinstance(raw_sources, list) or not raw_sources:
        raise ConfigError("sources must be a non-empty list")

    sources = tuple(_parse_source(item, index) for index, item in enumerate(raw_sources))

    seen: set[str] = set()
    for source in sources:
        if source.id in seen:
            raise ConfigError(f"duplicate source id {source.id!r}")
        seen.add(source.id)

    if not any(source.enabled for source in sources):
        raise ConfigError("every source is disabled; nothing to collect")

    return AgentConfig(
        cloud_base_url=cloud_base_url,
        api_key=api_key,
        interval_minutes=float(interval),
        ingest_path=ingest_path.strip(),
        sources=sources,
    )


# --------------------------------------------------------------------------
# one cycle
# --------------------------------------------------------------------------
def collect_all(
    config: AgentConfig,
    base_dir: Path,
) -> tuple[list[dict[str, object]], list[str]]:
    """Run every enabled collector, isolating failures per source.

    Returns:
        ``(entries, failed_source_ids)``. One broken collector must not stop the
        others, so exceptions are logged and skipped.
    """

    entries: list[dict[str, object]] = []
    failed: list[str] = []

    for source in config.sources:
        if not source.enabled:
            logger.debug("skipping disabled source %s", source.id)
            continue

        try:
            collected = collect_source(
                collector=source.collector,
                source_id=source.id,
                options=source.options,
                base_dir=base_dir,
            )
        except Exception as exc:  # noqa: BLE001 - one source must not kill the cycle
            failed.append(source.id)
            logger.error(
                "collector %s (%s) failed: %s", source.id, source.collector, exc
            )
            logger.debug("collector traceback", exc_info=True)
            continue

        logger.info("%s (%s): %d entries", source.id, source.collector, len(collected))
        entries.extend(collected)

    return entries, failed


def run_once(config: AgentConfig, base_dir: Path) -> bool:
    """Execute a full collect-and-upload cycle.

    Returns:
        ``True`` when the cycle completed, including when there was nothing to
        upload. ``False`` only when the upload itself failed, which the caller
        retries on the next tick.
    """

    entries, failed = collect_all(config, base_dir)
    if failed:
        logger.warning("sources failed this cycle: %s", ", ".join(failed))

    if not entries:
        logger.info("no entries collected; skipping upload")
        return True

    logger.info("uploading %d entries to %s", len(entries), config.cloud_base_url)
    try:
        post_batch(
            entries,
            cloud_base_url=config.cloud_base_url,
            api_key=config.api_key,
            path=config.ingest_path,
        )
    except SyncError as exc:
        logger.error("upload failed, will retry next cycle: %s", exc)
        return False

    return True


# --------------------------------------------------------------------------
# entry point
# --------------------------------------------------------------------------
def _tolerate_unencodable_console_text() -> None:
    """Replace, rather than crash on, characters the console cannot encode.

    Chinese notice titles are logged verbatim; on a legacy Windows code page an
    unmappable character would otherwise raise ``UnicodeEncodeError`` inside
    logging and abort the loop.
    """

    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(errors="replace")
        except (ValueError, OSError):
            pass


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="run.py",
        description="Collect campus notices and push them to the cloud.",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="run a single cycle and exit instead of looping forever",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    _tolerate_unencodable_console_text()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    try:
        config = load_config(DEFAULT_CONFIG_PATH)
    except ConfigError as exc:
        logger.error("configuration error: %s", exc)
        return 2

    base_dir = DEFAULT_CONFIG_PATH.parent
    enabled = [source.id for source in config.sources if source.enabled]
    logger.info(
        "agent starting: sources=%s interval=%.1fmin target=%s",
        ",".join(enabled),
        config.interval_minutes,
        config.cloud_base_url,
    )

    if args.once:
        return 0 if run_once(config, base_dir) else 1

    interval_seconds = config.interval_minutes * 60
    try:
        while True:
            run_once(config, base_dir)
            logger.info("cycle done; sleeping %.0f s", interval_seconds)
            time.sleep(interval_seconds)
    except KeyboardInterrupt:
        logger.info("interrupted; shutting down")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
