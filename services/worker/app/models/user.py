"""Owner account, credentials vault, AI providers/roles/runs, and audit log."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.mixins import IntPK, SoftDelete


class User(IntPK, Base):
    __tablename__ = "users"

    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_owner: Mapped[bool] = mapped_column(Boolean, default=True)
    # Passkey (WebAuthn) credentials stored as JSON list (optional).
    passkeys: Mapped[list | None] = mapped_column(JSON, nullable=True, default=None)
    settings: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
    scoring_weights: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=None)
    last_login_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Credential(IntPK, SoftDelete, Base):
    """Encrypted secrets (GitHub tokens, provider keys). Value is Fernet-encrypted."""

    __tablename__ = "credentials"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(64))  # e.g. github_pat, openai_key
    label: Mapped[str] = mapped_column(String(128))
    encrypted_value: Mapped[str] = mapped_column(Text)
    fingerprint: Mapped[str | None] = mapped_column(String(32), nullable=True)
    scope: Mapped[str | None] = mapped_column(String(64), nullable=True)  # read-only, etc.
    meta: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
    last_used_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class ModelProvider(IntPK, SoftDelete, Base):
    __tablename__ = "model_providers"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))  # ProviderKind
    name: Mapped[str] = mapped_column(String(128))
    base_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    default_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    credential_id: Mapped[int | None] = mapped_column(
        ForeignKey("credentials.id"), nullable=True
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    config: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)


class ModelRoleAssignment(IntPK, Base):
    """Maps a functional role (planner, analyst, ...) to a provider + model."""

    __tablename__ = "model_roles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(48))  # ModelRole
    provider_id: Mapped[int | None] = mapped_column(
        ForeignKey("model_providers.id"), nullable=True
    )
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    params: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)


class ModelRun(IntPK, Base):
    """Audit record for every model invocation: identity, tokens, cost, output."""

    __tablename__ = "model_runs"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(48))
    provider_kind: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    subject_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    subject_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_estimate_usd: Mapped[float] = mapped_column(Float, default=0.0)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    request_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    conclusion: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class AuditEvent(IntPK, Base):
    __tablename__ = "audit_events"

    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(96), index=True)
    subject_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    subject_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    severity: Mapped[str] = mapped_column(String(16), default="info")
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
