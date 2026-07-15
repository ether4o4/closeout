"""Repositories and their git/GitHub-derived facts."""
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


class Repository(IntPK, SoftDelete, Base):
    __tablename__ = "repositories"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    connection_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_connections.id"), nullable=True, index=True
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    # Identity
    name: Mapped[str] = mapped_column(String(200), index=True)
    full_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    owner: Mapped[str | None] = mapped_column(String(120), nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    clone_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    # Facts
    visibility: Mapped[str] = mapped_column(String(16), default="private")  # public/private
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    primary_language: Mapped[str | None] = mapped_column(String(64), nullable=True)
    languages: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
    frameworks: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    platforms: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    build_systems: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    default_branch: Mapped[str] = mapped_column(String(120), default="main")
    topics: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    license: Mapped[str | None] = mapped_column(String(64), nullable=True)
    size_kb: Mapped[int] = mapped_column(Integer, default=0)
    file_count: Mapped[int] = mapped_column(Integer, default=0)
    loc: Mapped[int] = mapped_column(Integer, default=0)

    # Derived status
    stage: Mapped[str] = mapped_column(String(24), default="prototype")  # Stage
    build_status: Mapped[str] = mapped_column(String(16), default="unknown")
    test_status: Mapped[str] = mapped_column(String(16), default="unknown")
    release_status: Mapped[str] = mapped_column(String(24), default="none")
    doc_quality: Mapped[str | None] = mapped_column(String(16), nullable=True)
    has_ci: Mapped[bool] = mapped_column(Boolean, default=False)
    has_tests: Mapped[bool] = mapped_column(Boolean, default=False)
    has_dockerfile: Mapped[bool] = mapped_column(Boolean, default=False)
    has_env_example: Mapped[bool] = mapped_column(Boolean, default=False)
    has_install_docs: Mapped[bool] = mapped_column(Boolean, default=False)
    security_concerns: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)

    family_id: Mapped[int | None] = mapped_column(
        ForeignKey("project_families.id"), nullable=True, index=True
    )
    disposition: Mapped[str | None] = mapped_column(String(24), nullable=True)
    disposition_locked: Mapped[bool] = mapped_column(Boolean, default=False)

    ship_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_commit_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_analyzed_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Raw analysis payload (manifests, tree summary, fingerprints) for the engines.
    analysis: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)


class RepositorySnapshot(IntPK, Base):
    """A point-in-time capture of a repository's derived state (for diffing scans)."""

    __tablename__ = "repository_snapshots"

    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"), index=True)
    sync_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_sync_runs.id"), nullable=True
    )
    stage: Mapped[str | None] = mapped_column(String(24), nullable=True)
    ship_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    build_status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    head_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metrics: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)


class Branch(IntPK, Base):
    __tablename__ = "branches"

    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    is_protected: Mapped[bool] = mapped_column(Boolean, default=False)
    head_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_commit_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Commit(IntPK, Base):
    __tablename__ = "commits"

    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"), index=True)
    sha: Mapped[str] = mapped_column(String(64), index=True)
    author: Mapped[str | None] = mapped_column(String(160), nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    committed_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    additions: Mapped[int] = mapped_column(Integer, default=0)
    deletions: Mapped[int] = mapped_column(Integer, default=0)
    files_changed: Mapped[int] = mapped_column(Integer, default=0)


class PullRequest(IntPK, Base):
    __tablename__ = "pull_requests"

    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[str] = mapped_column(String(16), default="open")
    author: Mapped[str | None] = mapped_column(String(160), nullable=True)
    is_draft: Mapped[bool] = mapped_column(Boolean, default=False)
    head_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    base_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    merged_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Issue(IntPK, Base):
    __tablename__ = "issues"

    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[str] = mapped_column(String(16), default="open")
    labels: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    is_critical: Mapped[bool] = mapped_column(Boolean, default=False)
    url: Mapped[str | None] = mapped_column(String(512), nullable=True)


class Release(IntPK, Base):
    __tablename__ = "releases"

    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"), index=True)
    tag: Mapped[str] = mapped_column(String(120))
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_draft: Mapped[bool] = mapped_column(Boolean, default=False)
    is_prerelease: Mapped[bool] = mapped_column(Boolean, default=False)
    has_assets: Mapped[bool] = mapped_column(Boolean, default=False)
    asset_count: Mapped[int] = mapped_column(Integer, default=0)
    published_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    url: Mapped[str | None] = mapped_column(String(512), nullable=True)


class BuildWorkflow(IntPK, Base):
    """CI workflow (e.g. GitHub Actions) detected for a repository."""

    __tablename__ = "build_workflows"

    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"), index=True)
    name: Mapped[str] = mapped_column(String(255))
    path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    provider: Mapped[str] = mapped_column(String(48), default="github_actions")
    last_status: Mapped[str] = mapped_column(String(24), default="unknown")
    last_run_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    triggers: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)


class Artifact(IntPK, Provenance, Base):
    """A build output / release artifact produced or detected."""

    __tablename__ = "artifacts"

    repository_id: Mapped[int | None] = mapped_column(
        ForeignKey("repositories.id"), nullable=True, index=True
    )
    release_candidate_id: Mapped[int | None] = mapped_column(
        ForeignKey("release_candidates.id"), nullable=True, index=True
    )
    job_id: Mapped[int | None] = mapped_column(
        ForeignKey("sandbox_jobs.id"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str | None] = mapped_column(String(48), nullable=True)  # ReleaseTarget
    path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    exists: Mapped[bool] = mapped_column(Boolean, default=True)
