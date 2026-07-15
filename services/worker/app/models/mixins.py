"""Reusable mapped-column mixins."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column


class IntPK:
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)


class SoftDelete:
    """Nullable soft-delete marker. Rows are hidden, never hard-deleted unless
    the user explicitly confirms destructive removal."""

    deleted_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )


class Provenance:
    """Where a derived record came from, plus a confidence label."""

    provenance: Mapped[str | None] = mapped_column(String(64), nullable=True)
    confidence: Mapped[str | None] = mapped_column(String(16), nullable=True)
