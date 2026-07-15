"""Imported documents, retrieval chunks, extracted intent, and decisions."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.mixins import IntPK, Provenance, SoftDelete


class ImportedDocument(IntPK, SoftDelete, Base):
    __tablename__ = "imported_documents"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    connection_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_connections.id"), nullable=True
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    kind: Mapped[str] = mapped_column(String(32))  # chatgpt, markdown, notes, ...
    title: Mapped[str] = mapped_column(String(300))
    path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    byte_size: Mapped[int] = mapped_column(Integer, default=0)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    meta: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
    processed: Mapped[bool] = mapped_column(Boolean, default=False)


class DocumentChunk(IntPK, Base):
    __tablename__ = "document_chunks"

    document_id: Mapped[int] = mapped_column(
        ForeignKey("imported_documents.id"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    ordinal: Mapped[int] = mapped_column(Integer, default=0)
    text: Mapped[str] = mapped_column(Text)
    tokens: Mapped[int] = mapped_column(Integer, default=0)
    # Deterministic local embedding vector (JSON list of floats) for retrieval.
    embedding: Mapped[list | None] = mapped_column(JSON, nullable=True, default=None)
    meta: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)


class ExtractedIntentItem(IntPK, Provenance, Base):
    """A candidate decision/insight pulled from a conversation or document."""

    __tablename__ = "extracted_intent_items"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("imported_documents.id"), nullable=True, index=True
    )
    chunk_id: Mapped[int | None] = mapped_column(
        ForeignKey("document_chunks.id"), nullable=True
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    category: Mapped[str] = mapped_column(String(48))  # feature_decision, tech_choice, ...
    statement: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), default="proposed")  # DecisionStatus
    project_hint: Mapped[str | None] = mapped_column(String(200), nullable=True)
    repository_id: Mapped[int | None] = mapped_column(
        ForeignKey("repositories.id"), nullable=True
    )
    family_id: Mapped[int | None] = mapped_column(
        ForeignKey("project_families.id"), nullable=True
    )
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    signals: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    reviewed: Mapped[bool] = mapped_column(Boolean, default=False)
    accepted_decision_id: Mapped[int | None] = mapped_column(
        ForeignKey("decisions.id", use_alter=True, name="fk_intent_accepted_decision"), nullable=True
    )


class Decision(IntPK, SoftDelete, Base):
    """A confirmed, permanent product/architecture decision."""

    __tablename__ = "decisions"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    repository_id: Mapped[int | None] = mapped_column(
        ForeignKey("repositories.id"), nullable=True
    )
    family_id: Mapped[int | None] = mapped_column(
        ForeignKey("project_families.id"), nullable=True
    )
    statement: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), default="approved")  # DecisionStatus
    decided_on: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    source: Mapped[str | None] = mapped_column(String(200), nullable=True)
    reasoning: Mapped[str | None] = mapped_column(Text, nullable=True)
    alternatives: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    affected: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    implemented: Mapped[bool] = mapped_column(Boolean, default=False)
    superseded_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("decisions.id"), nullable=True
    )
    origin_intent_id: Mapped[int | None] = mapped_column(
        ForeignKey("extracted_intent_items.id"), nullable=True
    )
    tags: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    confidence: Mapped[str | None] = mapped_column(String(16), nullable=True)
    weight: Mapped[float] = mapped_column(Float, default=1.0)
