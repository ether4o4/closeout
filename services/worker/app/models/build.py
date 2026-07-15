"""Tasks, sandbox jobs, logs, patches, test runs, release candidates."""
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
from app.models.mixins import IntPK, SoftDelete


class Task(IntPK, SoftDelete, Base):
    """A completion task (the 'next action' items) with ordering + status."""

    __tablename__ = "tasks"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    repository_id: Mapped[int | None] = mapped_column(
        ForeignKey("repositories.id"), nullable=True, index=True
    )
    family_id: Mapped[int | None] = mapped_column(
        ForeignKey("project_families.id"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(300))
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(String(48), nullable=True)
    priority: Mapped[int] = mapped_column(Integer, default=100)  # lower = sooner
    status: Mapped[str] = mapped_column(String(24), default="pending")
    is_next_action: Mapped[bool] = mapped_column(Boolean, default=False)
    verification: Mapped[str | None] = mapped_column(Text, nullable=True)
    rollback: Mapped[str | None] = mapped_column(Text, nullable=True)
    completion_criteria: Mapped[str | None] = mapped_column(Text, nullable=True)
    estimated_effort: Mapped[str | None] = mapped_column(String(48), nullable=True)
    files: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)


class TaskDependency(IntPK, Base):
    __tablename__ = "task_dependencies"

    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), index=True)
    depends_on_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), index=True)


class SandboxJob(IntPK, Base):
    """A queued/running unit of controlled execution inside an isolated container."""

    __tablename__ = "sandbox_jobs"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    repository_id: Mapped[int | None] = mapped_column(
        ForeignKey("repositories.id"), nullable=True, index=True
    )
    task_id: Mapped[int | None] = mapped_column(ForeignKey("tasks.id"), nullable=True)
    branch: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mode: Mapped[str] = mapped_column(String(24), default="analyze")  # JobMode
    objective: Mapped[str | None] = mapped_column(Text, nullable=True)
    command: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="queued", index=True)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    network_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    model_role: Mapped[str | None] = mapped_column(String(48), nullable=True)
    context: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
    limits: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    security_findings: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    changed_files: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    queued_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    started_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)


class JobLog(IntPK, Base):
    __tablename__ = "job_logs"

    job_id: Mapped[int] = mapped_column(ForeignKey("sandbox_jobs.id"), index=True)
    ordinal: Mapped[int] = mapped_column(Integer, default=0)
    stream: Mapped[str] = mapped_column(String(12), default="stdout")  # stdout/stderr/system
    line: Mapped[str] = mapped_column(Text)
    ts: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Patch(IntPK, Base):
    """A reviewable unified diff produced by a job."""

    __tablename__ = "patches"

    job_id: Mapped[int] = mapped_column(ForeignKey("sandbox_jobs.id"), index=True)
    repository_id: Mapped[int | None] = mapped_column(
        ForeignKey("repositories.id"), nullable=True
    )
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    diff: Mapped[str] = mapped_column(Text)
    files_changed: Mapped[int] = mapped_column(Integer, default=0)
    additions: Mapped[int] = mapped_column(Integer, default=0)
    deletions: Mapped[int] = mapped_column(Integer, default=0)
    applied: Mapped[bool] = mapped_column(Boolean, default=False)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)


class TestRun(IntPK, Base):
    __tablename__ = "test_runs"

    job_id: Mapped[int | None] = mapped_column(ForeignKey("sandbox_jobs.id"), nullable=True)
    repository_id: Mapped[int | None] = mapped_column(
        ForeignKey("repositories.id"), nullable=True
    )
    framework: Mapped[str | None] = mapped_column(String(48), nullable=True)
    command: Mapped[str | None] = mapped_column(String(512), nullable=True)
    passed: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    skipped: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="unknown")
    output: Mapped[str | None] = mapped_column(Text, nullable=True)


class ReleaseCandidate(IntPK, SoftDelete, Base):
    __tablename__ = "release_candidates"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    repository_id: Mapped[int | None] = mapped_column(
        ForeignKey("repositories.id"), nullable=True, index=True
    )
    family_id: Mapped[int | None] = mapped_column(
        ForeignKey("project_families.id"), nullable=True
    )
    version: Mapped[str] = mapped_column(String(48), default="0.1.0")
    release_branch: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="draft")
    targets: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    checklist: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    changelog: Mapped[str | None] = mapped_column(Text, nullable=True)
    install_instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    known_limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    security_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    license: Mapped[str | None] = mapped_column(String(64), nullable=True)
    screenshots: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    github_release_status: Mapped[str] = mapped_column(String(24), default="none")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
