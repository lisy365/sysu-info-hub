from __future__ import annotations

from datetime import datetime

from sqlalchemy import String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utc_now
from app.db.base import Base
from app.db.types import UTCDateTime


class Device(Base):
    """A client installation that holds a long-lived device token.

    Device tokens are deliberately account-free: the app generates a random
    ``device_id`` on first use and exchanges it for a JWT here. The row exists
    for auditability (who registered, from which app version, when it was last
    seen) and gives future work a place to hang revocation. The JWT itself is
    self-contained, so a token keeps working until it expires unless a request
    path decides to check ``revoked_at``.

    Identity in this model is the device, not the student: nothing about the
    campus account (NetID, CAS cookie, password) is stored server-side.
    """

    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    device_id: Mapped[str] = mapped_column(
        String(128),
        unique=True,
        nullable=False,
    )
    platform: Mapped[str | None] = mapped_column(String(32), nullable=True)
    app_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        default=utc_now,
        server_default=func.now(),
        nullable=False,
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        default=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"Device(id={self.id!r}, device_id={self.device_id!r})"
