"""Portfolio, dossier, scores, families, Today, and recommendations."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import security
from app.db import get_db, utcnow
from app.engines.blockers import detect_blockers
from app.engines.claims import classify_claims
from app.engines.dossier import build_dossier
from app.models.analysis import (
    Blocker,
    FeatureClaim,
    ProjectFamily,
    ProjectFamilyMember,
    ReadinessScore,
    Recommendation,
    ScoreComponent,
)
from app.models.build import Task
from app.models.enums import Disposition
from app.models.repo import (
    Branch,
    BuildWorkflow,
    Commit,
    Issue,
    PullRequest,
    Release,
    Repository,
    RepositorySnapshot,
)
from app.models.user import User
from app.schemas import DispositionRequest, RepoSummary

router = APIRouter(prefix="/api", tags=["portfolio"])


def _repos_query(db, user_id, is_demo):
    return select(Repository).where(
        Repository.user_id == user_id, Repository.is_demo == is_demo,
        Repository.deleted_at.is_(None))


def _score_dims(db: Session, repo_id: int) -> dict:
    rs = db.scalar(select(ReadinessScore).where(ReadinessScore.repository_id == repo_id)
                   .order_by(ReadinessScore.id.desc()).limit(1))
    if not rs:
        return {}
    return {"buildability": rs.buildability, "functional_completeness": rs.functional_completeness,
            "product_clarity": rs.product_clarity, "installation_quality": rs.installation_quality,
            "test_confidence": rs.test_confidence, "security_readiness": rs.security_readiness,
            "release_readiness": rs.release_readiness, "documentation_quality": rs.documentation_quality,
            "differentiation": rs.differentiation, "maintenance_burden": rs.maintenance_burden,
            "ship_score": rs.ship_score, "id": rs.id}


# ---------------- portfolio inventory ----------------

@router.get("/portfolio/repos", response_model=list[RepoSummary])
def list_repos(
    demo: bool = False, family_id: int | None = None, stage: str | None = None,
    platform: str | None = None, language: str | None = None, min_readiness: float | None = None,
    build_status: str | None = None, duplicate: bool | None = None, has_security: bool | None = None,
    visibility: str | None = None, active_days: int | None = None, q: str | None = None,
    user: User = Depends(security.get_current_user), db: Session = Depends(get_db),
):
    rows = db.scalars(_repos_query(db, user.id, demo).order_by(Repository.ship_score.desc().nullslast())).all()
    out = []
    for r in rows:
        if family_id is not None and r.family_id != family_id:
            continue
        if stage and r.stage != stage:
            continue
        if platform and platform not in (r.platforms or []):
            continue
        if language and (r.primary_language or "").lower() != language.lower():
            continue
        if min_readiness is not None and (r.ship_score or 0) < min_readiness:
            continue
        if build_status and r.build_status != build_status:
            continue
        if duplicate is not None and bool(r.family_id) != duplicate:
            continue
        if has_security is not None and bool(r.security_concerns) != has_security:
            continue
        if visibility and r.visibility != visibility:
            continue
        if active_days is not None and r.last_commit_at:
            days = (utcnow() - (r.last_commit_at if r.last_commit_at.tzinfo else r.last_commit_at.replace(tzinfo=utcnow().tzinfo))).days
            if days > active_days:
                continue
        if q and q.lower() not in (r.name + " " + (r.description or "")).lower():
            continue
        out.append(RepoSummary.model_validate(r))
    return out


@router.get("/portfolio/repos/{repo_id}")
def repo_detail(repo_id: int, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    repo = db.get(Repository, repo_id)
    if not repo or repo.user_id != user.id or repo.deleted_at:
        raise HTTPException(status_code=404, detail="Repository not found")
    return {
        "repo": RepoSummary.model_validate(repo).model_dump(),
        "description": repo.description,
        "url": repo.url,
        "license": repo.license,
        "build_systems": repo.build_systems,
        "security_concerns": repo.security_concerns,
        "scores": _score_dims(db, repo.id),
        "family": _family_brief(db, repo.family_id),
        "commits": [{"sha": c.sha, "author": c.author, "message": c.message,
                     "committed_at": c.committed_at} for c in db.scalars(
            select(Commit).where(Commit.repository_id == repo.id).order_by(Commit.id.desc()).limit(15)).all()],
        "branches": [{"name": b.name, "is_default": b.is_default, "is_protected": b.is_protected}
                     for b in db.scalars(select(Branch).where(Branch.repository_id == repo.id)).all()],
        "pull_requests": [{"number": p.number, "title": p.title, "state": p.state, "url": p.url}
                          for p in db.scalars(select(PullRequest).where(PullRequest.repository_id == repo.id).limit(15)).all()],
        "issues": [{"number": i.number, "title": i.title, "state": i.state, "is_critical": i.is_critical}
                   for i in db.scalars(select(Issue).where(Issue.repository_id == repo.id).limit(15)).all()],
        "releases": [{"tag": rel.tag, "name": rel.name, "has_assets": rel.has_assets, "url": rel.url}
                     for rel in db.scalars(select(Release).where(Release.repository_id == repo.id)).all()],
        "workflows": [{"name": w.name, "last_status": w.last_status} for w in db.scalars(
            select(BuildWorkflow).where(BuildWorkflow.repository_id == repo.id)).all()],
    }


@router.get("/portfolio/repos/{repo_id}/dossier")
def repo_dossier(repo_id: int, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    repo = db.get(Repository, repo_id)
    if not repo or repo.user_id != user.id:
        raise HTTPException(status_code=404, detail="Repository not found")
    analysis = repo.analysis or {}
    claims = classify_claims(analysis)
    dims = _score_dims(db, repo.id)
    meta = {"build_status": repo.build_status, "test_status": repo.test_status,
            "has_release_artifact": analysis.get("_has_release_artifact"), "visibility": repo.visibility}
    blockers = detect_blockers(analysis, meta, dims, claims)
    dossier = build_dossier(name=repo.name, analysis=analysis, meta=meta, scores=dims, claims=claims, blockers=blockers)
    return dossier


@router.get("/portfolio/repos/{repo_id}/scores")
def repo_scores(repo_id: int, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    repo = db.get(Repository, repo_id)
    if not repo or repo.user_id != user.id:
        raise HTTPException(status_code=404, detail="Repository not found")
    dims = _score_dims(db, repo.id)
    if not dims:
        return {"dimensions": {}, "components": {}, "ship_score": None}
    comps = db.scalars(select(ScoreComponent).where(ScoreComponent.readiness_score_id == dims["id"])).all()
    grouped: dict[str, list] = {}
    for c in comps:
        grouped.setdefault(c.dimension, []).append({
            "signal": c.signal, "label": c.label, "value": c.value, "weight": c.weight,
            "contribution": c.contribution, "detail": c.detail})
    return {"dimensions": {k: v for k, v in dims.items() if k not in ("id",)},
            "ship_score": dims.get("ship_score"), "components": grouped}


@router.post("/portfolio/repos/{repo_id}/disposition", response_model=RepoSummary)
def set_disposition(repo_id: int, body: DispositionRequest,
                    user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    repo = db.get(Repository, repo_id)
    if not repo or repo.user_id != user.id:
        raise HTTPException(status_code=404, detail="Repository not found")
    if body.disposition not in Disposition.ALL:
        raise HTTPException(status_code=400, detail="Invalid disposition")
    repo.disposition = body.disposition
    repo.disposition_locked = body.lock
    db.commit()
    security.audit(db, user_id=user.id, action="repo.disposition", subject_type="repository",
                   subject_id=repo.id, detail={"disposition": body.disposition})
    return RepoSummary.model_validate(repo)


@router.post("/portfolio/repos/{repo_id}/reanalyze")
def reanalyze(repo_id: int, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    from app.services.analysis_service import analyze_repository
    from app.services.portfolio_service import recompute_portfolio
    repo = db.get(Repository, repo_id)
    if not repo or repo.user_id != user.id:
        raise HTTPException(status_code=404, detail="Repository not found")
    result = analyze_repository(db, repo)
    recompute_portfolio(db, user.id, is_demo=repo.is_demo)
    return {"ok": True, **result}


# ---------------- families ----------------

def _family_brief(db: Session, family_id: int | None):
    if not family_id:
        return None
    fam = db.get(ProjectFamily, family_id)
    if not fam:
        return None
    return {"id": fam.id, "canonical_name": fam.canonical_name, "slug": fam.slug,
            "canonical_repository_id": fam.canonical_repository_id, "confidence": fam.confidence}


@router.get("/families")
def list_families(demo: bool = False, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    fams = db.scalars(select(ProjectFamily).where(
        ProjectFamily.user_id == user.id, ProjectFamily.is_demo == demo, ProjectFamily.deleted_at.is_(None))).all()
    out = []
    for f in fams:
        members = db.scalars(select(ProjectFamilyMember).where(ProjectFamilyMember.family_id == f.id)).all()
        out.append({"id": f.id, "canonical_name": f.canonical_name, "slug": f.slug,
                    "purpose": f.reconstructed_purpose, "confidence": f.confidence,
                    "member_count": len(members), "canonical_repository_id": f.canonical_repository_id,
                    "reusable_components": f.reusable_components})
    return {"families": out}


@router.get("/families/{family_id}")
def family_detail(family_id: int, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    fam = db.get(ProjectFamily, family_id)
    if not fam or fam.user_id != user.id:
        raise HTTPException(status_code=404, detail="Family not found")
    members = db.scalars(select(ProjectFamilyMember).where(ProjectFamilyMember.family_id == fam.id)).all()
    member_out = []
    repo_names = {}
    for m in members:
        repo = db.get(Repository, m.repository_id)
        if not repo:
            continue
        repo_names[repo.id] = repo.name
        member_out.append({
            "repository_id": repo.id, "name": repo.name, "role": m.role,
            "relationship_type": m.relationship_type, "similarity": m.similarity,
            "signals": m.signals, "evidence": m.evidence, "user_confirmed": m.user_confirmed,
            "superseded_by_id": m.superseded_by_id, "ship_score": repo.ship_score, "stage": repo.stage,
        })
    return {
        "id": fam.id, "canonical_name": fam.canonical_name, "purpose": fam.reconstructed_purpose,
        "canonical_repository_id": fam.canonical_repository_id, "confidence": fam.confidence,
        "merge_strategy": fam.merge_strategy, "timeline": fam.timeline,
        "reusable_components": fam.reusable_components, "conflicting_decisions": fam.conflicting_decisions,
        "members": member_out,
        "feature_matrix": _feature_matrix(db, [m["repository_id"] for m in member_out], repo_names),
    }


def _feature_matrix(db: Session, repo_ids: list[int], repo_names: dict) -> dict:
    from app.util.text import content_tokens
    feature_map: dict[str, dict] = {}
    for rid in repo_ids:
        for c in db.scalars(select(FeatureClaim).where(FeatureClaim.repository_id == rid)).all():
            key = " ".join(sorted(set(content_tokens(c.feature))))[:60] or c.feature.lower()
            feature_map.setdefault(key, {"feature": c.feature, "by_repo": {}})
            feature_map[key]["by_repo"][rid] = c.truth
    rank = {"verified_working": 5, "present_unverified": 4, "partially_implemented": 3,
            "interface_only": 2, "documentation_only": 1, "missing": 0}
    rows = []
    for data in feature_map.values():
        strongest = max(data["by_repo"].items(), key=lambda kv: rank.get(kv[1], 0)) if data["by_repo"] else (None, None)
        rows.append({"feature": data["feature"], "by_repo": data["by_repo"],
                     "strongest_repo_id": strongest[0]})
    return {"repos": [{"id": rid, "name": repo_names.get(rid)} for rid in repo_ids], "rows": rows[:40]}


@router.post("/families/{family_id}/canonical")
def set_canonical(family_id: int, repository_id: int = Query(...),
                  user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    fam = db.get(ProjectFamily, family_id)
    if not fam or fam.user_id != user.id:
        raise HTTPException(status_code=404, detail="Family not found")
    fam.canonical_repository_id = repository_id
    db.commit()
    return {"ok": True}


@router.post("/families/{family_id}/members/{repo_id}/confirm")
def confirm_member(family_id: int, repo_id: int, confirmed: bool = Query(True),
                   user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    m = db.scalar(select(ProjectFamilyMember).where(
        ProjectFamilyMember.family_id == family_id, ProjectFamilyMember.repository_id == repo_id))
    if not m:
        raise HTTPException(status_code=404, detail="Membership not found")
    m.user_confirmed = confirmed
    db.commit()
    return {"ok": True}


# ---------------- today / recommendations / risk ----------------

@router.get("/today")
def today(demo: bool = False, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    top = db.scalar(select(Recommendation).where(
        Recommendation.user_id == user.id, Recommendation.is_demo == demo, Recommendation.rank == 1))
    ship_next = None
    if top:
        repo = db.get(Repository, top.repository_id) if top.repository_id else None
        ship_next = {
            "recommendation_id": top.id, "repository_id": top.repository_id,
            "name": top.title, "stage": repo.stage if repo else None,
            "ship_score": repo.ship_score if repo else None, "why": top.why,
            "estimated_work": top.estimated_work, "largest_blocker": top.largest_blocker,
            "smallest_release": top.smallest_release, "factors": top.factors,
        }
    next_action = db.scalar(select(Task).where(
        Task.user_id == user.id, Task.is_demo == demo, Task.is_next_action.is_(True), Task.deleted_at.is_(None)))
    action_out = None
    if next_action:
        action_out = {"id": next_action.id, "title": next_action.title, "detail": next_action.detail,
                      "category": next_action.category, "repository_id": next_action.repository_id,
                      "estimated_effort": next_action.estimated_effort}
    return {
        "ship_next": ship_next,
        "next_action": action_out,
        "changes_since_scan": _changes(db, user.id, demo),
        "portfolio_risk": _risk(db, user.id, demo),
    }


@router.get("/recommendations")
def recommendations(demo: bool = False, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    recs = db.scalars(select(Recommendation).where(
        Recommendation.user_id == user.id, Recommendation.is_demo == demo).order_by(Recommendation.rank)).all()
    out = []
    for r in recs:
        repo = db.get(Repository, r.repository_id) if r.repository_id else None
        out.append({"rank": r.rank, "repository_id": r.repository_id, "name": r.title, "score": r.score,
                    "why": r.why, "smallest_release": r.smallest_release, "largest_blocker": r.largest_blocker,
                    "estimated_work": r.estimated_work, "factors": r.factors, "why_not_higher": r.why_not_higher,
                    "ship_score": repo.ship_score if repo else None, "stage": repo.stage if repo else None})
    # distinct categories
    repos = db.scalars(_repos_query(db, user.id, demo)).all()
    categories = _categories(repos)
    return {"recommendations": out, "categories": categories}


def _categories(repos: list[Repository]) -> dict:
    if not repos:
        return {}
    def sid(r):
        return {"repository_id": r.id, "name": r.name, "ship_score": r.ship_score}
    most_complete = max(repos, key=lambda r: r.ship_score or 0)
    most_ambitious = max(repos, key=lambda r: (r.loc or 0) + len(r.platforms or []) * 2000)
    return {"most_complete": sid(most_complete), "most_ambitious": sid(most_ambitious)}


def _changes(db: Session, user_id: int, is_demo: bool) -> dict:
    repos = db.scalars(_repos_query(db, user_id, is_demo)).all()
    score_changes = []
    for r in repos:
        snaps = db.scalars(select(RepositorySnapshot).where(RepositorySnapshot.repository_id == r.id)
                           .order_by(RepositorySnapshot.id.desc()).limit(2)).all()
        if len(snaps) == 2 and snaps[0].ship_score is not None and snaps[1].ship_score is not None:
            delta = round(snaps[0].ship_score - snaps[1].ship_score, 1)
            if abs(delta) >= 0.1:
                score_changes.append({"repository_id": r.id, "name": r.name, "delta": delta,
                                      "ship_score": snaps[0].ship_score})
    return {"readiness_changes": score_changes[:8], "note": "Changes reflect deltas between the two most recent scans."}


def _risk(db: Session, user_id: int, is_demo: bool) -> list[dict]:
    risks = []
    repos = db.scalars(_repos_query(db, user_id, is_demo)).all()
    for r in repos:
        for s in (r.security_concerns or []):
            if s.get("severity") in ("critical", "high"):
                risks.append({"repository_id": r.id, "name": r.name, "kind": "exposed_credential",
                              "severity": s["severity"], "detail": s.get("title"), "path": s.get("path")})
        if not r.license and r.visibility == "public":
            risks.append({"repository_id": r.id, "name": r.name, "kind": "missing_license",
                          "severity": "medium", "detail": "Public repo without a license"})
        if r.build_status == "failing":
            risks.append({"repository_id": r.id, "name": r.name, "kind": "broken_build",
                          "severity": "high", "detail": "Default build is failing"})
    # competing repos: families with multiple non-superseded members
    fams = db.scalars(select(ProjectFamily).where(
        ProjectFamily.user_id == user_id, ProjectFamily.is_demo == is_demo, ProjectFamily.deleted_at.is_(None))).all()
    for f in fams:
        members = db.scalars(select(ProjectFamilyMember).where(ProjectFamilyMember.family_id == f.id)).all()
        if len([m for m in members if not m.superseded_by_id]) >= 2:
            risks.append({"family_id": f.id, "name": f.canonical_name, "kind": "competing_versions",
                          "severity": "medium", "detail": f"{len(members)} repositories compete as the main version"})
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    risks.sort(key=lambda x: order.get(x["severity"], 4))
    return risks[:12]


@router.get("/portfolio/risk")
def portfolio_risk(demo: bool = False, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    return {"risks": _risk(db, user.id, demo)}
