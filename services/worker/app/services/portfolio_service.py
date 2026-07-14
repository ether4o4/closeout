"""Portfolio-level recomputation: families, recommendations, and next actions."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.engines.family import detect_families
from app.engines.recommend import rank_projects
from app.models.analysis import (
    Blocker,
    ProjectFamily,
    ProjectFamilyMember,
    ReadinessScore,
    Recommendation,
)
from app.models.build import Task
from app.models.repo import Repository


def _last_commit_days(repo: Repository) -> int | None:
    if not repo.last_commit_at:
        return None
    lc = repo.last_commit_at
    if lc.tzinfo is None:
        lc = lc.replace(tzinfo=dt.timezone.utc)
    return max(0, (utcnow() - lc).days)


def _latest_scores(db: Session, repo_id: int) -> dict:
    rs = db.scalar(
        select(ReadinessScore).where(ReadinessScore.repository_id == repo_id)
        .order_by(ReadinessScore.id.desc()).limit(1)
    )
    if not rs:
        return {}
    return {
        "buildability": rs.buildability, "functional_completeness": rs.functional_completeness,
        "product_clarity": rs.product_clarity, "installation_quality": rs.installation_quality,
        "test_confidence": rs.test_confidence, "security_readiness": rs.security_readiness,
        "release_readiness": rs.release_readiness, "documentation_quality": rs.documentation_quality,
        "differentiation": rs.differentiation, "maintenance_burden": rs.maintenance_burden,
        "__ship__": rs.ship_score,
    }


def recompute_portfolio(db: Session, user_id: int, is_demo: bool = False) -> dict:
    repos = db.scalars(
        select(Repository).where(
            Repository.user_id == user_id,
            Repository.is_demo == is_demo,
            Repository.deleted_at.is_(None),
        )
    ).all()
    if not repos:
        return {"families": 0, "recommendations": 0}

    # ---- family detection ----
    repo_dicts = [{
        "id": r.id, "name": r.name, "description": r.description,
        "primary_language": r.primary_language, "platforms": r.platforms or [],
        "ship_score": r.ship_score or 0.0,
        "last_commit_at": r.last_commit_at.isoformat() if r.last_commit_at else None,
        "analysis": r.analysis or {},
    } for r in repos]
    families = detect_families(repo_dicts)

    # clear old families/members for this scope
    old_fams = db.scalars(
        select(ProjectFamily).where(ProjectFamily.user_id == user_id, ProjectFamily.is_demo == is_demo)
    ).all()
    old_ids = [f.id for f in old_fams]
    if old_ids:
        db.execute(delete(ProjectFamilyMember).where(ProjectFamilyMember.family_id.in_(old_ids)))
        db.execute(delete(ProjectFamily).where(ProjectFamily.id.in_(old_ids)))
    for r in repos:
        r.family_id = None

    for fam in families:
        pf = ProjectFamily(
            user_id=user_id, is_demo=is_demo, canonical_name=fam.canonical_name,
            slug=fam.slug, reconstructed_purpose=fam.purpose,
            canonical_repository_id=fam.canonical_repository_id,
            merge_strategy=fam.merge_strategy, timeline=fam.timeline,
            reusable_components=fam.reusable_components, confidence=fam.confidence,
        )
        db.add(pf)
        db.flush()
        for m in fam.members:
            db.add(ProjectFamilyMember(
                family_id=pf.id, repository_id=m.repository_id, role=m.role,
                relationship_type=m.relationship_type, similarity=m.similarity,
                signals=m.signals, evidence=m.evidence, superseded_by_id=m.superseded_by_id,
                confidence=fam.confidence,
            ))
            repo = db.get(Repository, m.repository_id)
            if repo:
                repo.family_id = pf.id
    db.flush()

    # ---- recommendations ----
    candidates = []
    for r in repos:
        scores = _latest_scores(db, r.id)
        blockers = db.scalars(select(Blocker).where(Blocker.repository_id == r.id, Blocker.deleted_at.is_(None))).all()
        candidates.append({
            "repository_id": r.id, "family_id": r.family_id, "name": r.name,
            "ship_score": r.ship_score or 0.0, "scores": scores, "analysis": r.analysis or {},
            "blockers": [{"kind": b.kind, "severity": b.severity, "title": b.title,
                          "blocks_release": b.blocks_release} for b in blockers],
            "meta": {"last_commit_days": _last_commit_days(r)},
        })

    ranking = rank_projects(candidates)

    db.execute(delete(Recommendation).where(Recommendation.user_id == user_id, Recommendation.is_demo == is_demo))
    for rec in ranking["ranked"][:8]:
        db.add(Recommendation(
            user_id=user_id, is_demo=is_demo, repository_id=rec["repository_id"],
            family_id=rec.get("family_id"), rank=rec["rank"], kind=rec["kind"], score=rec["score"],
            title=rec["title"], why=rec["why"], smallest_release=rec["smallest_release"],
            largest_blocker=rec["largest_blocker"], estimated_work=rec["estimated_work"],
            factors=rec["factors"], why_not_higher=rec.get("why_not_higher"),
            is_active=(rec["rank"] == 1),
        ))

    # ---- next-action task for the #1 recommendation ----
    if ranking["recommended"]:
        _ensure_next_action(db, user_id, is_demo, ranking["recommended"])

    db.commit()
    return {"families": len(families), "recommendations": len(ranking["ranked"]),
            "categories": ranking.get("categories", {})}


def _ensure_next_action(db: Session, user_id: int, is_demo: bool, rec: dict) -> None:
    repo_id = rec["repository_id"]
    # demote previous next-actions
    for t in db.scalars(select(Task).where(Task.user_id == user_id, Task.is_demo == is_demo, Task.is_next_action.is_(True))).all():
        t.is_next_action = False
    repo = db.get(Repository, repo_id)
    blockers = db.scalars(
        select(Blocker).where(Blocker.repository_id == repo_id, Blocker.blocks_release.is_(True), Blocker.deleted_at.is_(None))
    ).all()
    if blockers:
        rank = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
        top = max(blockers, key=lambda b: rank.get(b.severity, 0))
        title = f"{_verb(top.kind)} — {repo.name if repo else 'project'}"
        detail = top.detail
        category = top.kind
    else:
        title = f"Cut scope and create the first release candidate — {repo.name if repo else 'project'}"
        detail = rec["smallest_release"]
        category = "distribution"
    existing = db.scalar(select(Task).where(
        Task.user_id == user_id, Task.is_demo == is_demo, Task.repository_id == repo_id,
        Task.title == title, Task.status != "done"
    ))
    if existing:
        existing.is_next_action = True
        return
    db.add(Task(
        user_id=user_id, is_demo=is_demo, repository_id=repo_id, title=title[:300], detail=detail,
        category=category, priority=1, is_next_action=True, estimated_effort=rec["estimated_work"],
        completion_criteria="Blocker resolved / release candidate produced.",
    ))


def _verb(kind: str) -> str:
    return {
        "security": "Remove exposed secrets", "build": "Repair the build",
        "runtime": "Establish a runnable entrypoint", "product": "Finish or cut unfinished UI",
        "documentation": "Align docs with implementation", "distribution": "Add a reproducible install path",
        "architecture": "Resolve the architecture conflict", "credential": "Document required configuration",
    }.get(kind, "Address the top blocker")
