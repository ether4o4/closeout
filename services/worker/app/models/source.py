"""Source connections and their sync runs."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.mixins import IntPK, SoftDelete


class SourceConnection(IntPK, SoftDelete, Base):
    __tablename__ = "source_connections"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))  # SourceKind
    name: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(32), default="connected")
    read_only: Mapped[bool] = mapped_column(Boolean, default=True)
    credential_id: Mapped[int | None] = mapped_column(
        ForeignKey("credentials.id"), nullable=True
    )
    config: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    last_synced_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class SourceSyncRun(IntPK, Base):
    __tablename__ = "source_sync_runs"

    connection_id: Mapped[int] = mapped_column(
        ForeignKey("source_connections.id"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="running")
    stage: Mapped[str | None] = mapped_column(String(64), nullable=True)
    progress: Mapped[int] = mapped_column(Integer, default=0)  # 0..100
    stages: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    repositories_found: Mapped[int] = mapped_column(Integer, default=0)
    documents_found: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
