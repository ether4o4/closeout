"""Families, feature claims/evidence, blockers, scores, recommendations."""
from __future__ import annotations

from sqlalchemy import (
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.mixins import IntPK, Provenance, SoftDelete


class ProjectFamily(IntPK, SoftDelete, Base):
    __tablename__ = "project_families"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    canonical_name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(200), index=True)
    reconstructed_purpose: Mapped[str | None] = mapped_column(Text, nullable=True)
    canonical_repository_id: Mapped[int | None] = mapped_column(
        ForeignKey("repositories.id", use_alter=True, name="fk_family_canonical_repo"), nullable=True
    )
    merge_strategy: Mapped[str | None] = mapped_column(Text, nullable=True)
    timeline: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    conflicting_decisions: Mapped[list | None] = mapped_column(
        JSON, nullable=True, default=list
    )
    reusable_components: Mapped[list | None] = mapped_column(
        JSON, nullable=True, default=list
    )
    confidence: Mapped[str | None] = mapped_column(String(16), nullable=True)


class ProjectFamilyMember(IntPK, Provenance, Base):
    """Membership of a repository in a family, with the evidence that links it."""

    __tablename__ = "project_family_members"

    family_id: Mapped[int] = mapped_column(ForeignKey("project_families.id"), index=True)
    repository_id: Mapped[int] = mapped_column(ForeignKey("repositories.id"), index=True)
    role: Mapped[str | None] = mapped_column(String(48), nullable=True)  # canonical/variant
    relationship_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    similarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Signal breakdown: {name: .., deps: .., structure: .., readme: .., files: ..}
    signals: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
    evidence: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    superseded_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("repositories.id"), nullable=True
    )
    user_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)


class FeatureClaim(IntPK, Base):
    """A documented capability claim and its truth classification vs code."""

    __tablename__ = "feature_claims"

    repository_id: Mapped[int | None] = mapped_column(
        ForeignKey("repositories.id"), nullable=True, index=True
    )
    family_id: Mapped[int | None] = mapped_column(
        ForeignKey("project_families.id"), nullable=True, index=True
    )
    feature: Mapped[str] = mapped_column(String(300))
    source: Mapped[str | None] = mapped_column(String(64), nullable=True)  # readme, docs
    claim_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    truth: Mapped[str] = mapped_column(String(32), default="present_unverified")  # FeatureTruth
    claim_status: Mapped[str | None] = mapped_column(String(32), nullable=True)  # ClaimStatus
    confidence: Mapped[str | None] = mapped_column(String(16), nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)


class FeatureEvidence(IntPK, Base):
    __tablename__ = "feature_evidence"

    claim_id: Mapped[int] = mapped_column(ForeignKey("feature_claims.id"), index=True)
    kind: Mapped[str] = mapped_column(String(24))  # EvidenceKind
    label: Mapped[str] = mapped_column(String(300))
    path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    supports: Mapped[bool] = mapped_column(Boolean, default=True)


class Blocker(IntPK, SoftDelete, Base):
    __tablename__ = "blockers"

    repository_id: Mapped[int | None] = mapped_column(
        ForeignKey("repositories.id"), nullable=True, index=True
    )
    family_id: Mapped[int | None] = mapped_column(
        ForeignKey("project_families.id"), nullable=True, index=True
    )
    kind: Mapped[str] = mapped_column(String(24))  # BlockerKind
    severity: Mapped[str] = mapped_column(String(16), default="medium")
    title: Mapped[str] = mapped_column(String(300))
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    blocks_release: Mapped[bool] = mapped_column(Boolean, default=True)


class ReadinessScore(IntPK, Base):
    """Top-level scores for a repository (or family), 0..100."""

    __tablename__ = "readiness_scores"

    repository_id: Mapped[int | None] = mapped_column(
        ForeignKey("repositories.id"), nullable=True, index=True
    )
    family_id: Mapped[int | None] = mapped_column(
        ForeignKey("project_families.id"), nullable=True, index=True
    )
    buildability: Mapped[float] = mapped_column(Float, default=0)
    functional_completeness: Mapped[float] = mapped_column(Float, default=0)
    product_clarity: Mapped[float] = mapped_column(Float, default=0)
    installation_quality: Mapped[float] = mapped_column(Float, default=0)
    test_confidence: Mapped[float] = mapped_column(Float, default=0)
    security_readiness: Mapped[float] = mapped_column(Float, default=0)
    release_readiness: Mapped[float] = mapped_column(Float, default=0)
    documentation_quality: Mapped[float] = mapped_column(Float, default=0)
    differentiation: Mapped[float] = mapped_column(Float, default=0)
    maintenance_burden: Mapped[float] = mapped_column(Float, default=0)
    ship_score: Mapped[float] = mapped_column(Float, default=0)
    weights: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)


class ScoreComponent(IntPK, Base):
    """A single measurable signal contributing to a dimension score."""

    __tablename__ = "score_components"

    readiness_score_id: Mapped[int] = mapped_column(
        ForeignKey("readiness_scores.id"), index=True
    )
    dimension: Mapped[str] = mapped_column(String(48))
    signal: Mapped[str] = mapped_column(String(120))
    label: Mapped[str] = mapped_column(String(300))
    value: Mapped[float] = mapped_column(Float, default=0)  # measured 0..1
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    contribution: Mapped[float] = mapped_column(Float, default=0)  # points added
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)


class Recommendation(IntPK, Base):
    """A ranked 'what to finish next' recommendation with its rationale."""

    __tablename__ = "recommendations"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    repository_id: Mapped[int | None] = mapped_column(
        ForeignKey("repositories.id"), nullable=True
    )
    family_id: Mapped[int | None] = mapped_column(
        ForeignKey("project_families.id"), nullable=True
    )
    rank: Mapped[int] = mapped_column(Integer, default=1)
    kind: Mapped[str] = mapped_column(String(48), default="finish_next")
    score: Mapped[float] = mapped_column(Float, default=0)
    title: Mapped[str] = mapped_column(String(300))
    why: Mapped[str | None] = mapped_column(Text, nullable=True)
    smallest_release: Mapped[str | None] = mapped_column(Text, nullable=True)
    largest_blocker: Mapped[str | None] = mapped_column(Text, nullable=True)
    estimated_work: Mapped[str | None] = mapped_column(String(120), nullable=True)
    factors: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
    why_not_higher: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
