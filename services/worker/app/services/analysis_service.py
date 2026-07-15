"""Analysis service — run the engines against a repository and persist results.

Ties the deterministic engines (analysis → claims → scoring → blockers) to the
database: updates repository facts, writes readiness scores + component
breakdowns, feature claims + evidence, and blockers, and snapshots the state.
"""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.engines.analysis import analyze_path
from app.engines.blockers import detect_blockers
from app.engines.claims import classify_claims
from app.engines.scoring import compute_scores
from app.models.analysis import (
    Blocker,
    FeatureClaim,
    FeatureEvidence,
    ReadinessScore,
    ScoreComponent,
)
from app.models.enums import BuildStatus, Stage, TestStatus
from app.models.repo import Repository, RepositorySnapshot
from app.models.user import User


def _last_commit_days(repo: Repository) -> int | None:
    if not repo.last_commit_at:
        return None
    now = utcnow()
    lc = repo.last_commit_at
    if lc.tzinfo is None:
        import datetime as dt
        lc = lc.replace(tzinfo=dt.timezone.utc)
    return max(0, (now - lc).days)


def _build_meta(repo: Repository, analysis: dict, claim_gap: float) -> dict:
    return {
        "build_status": repo.build_status,
        "test_status": repo.test_status,
        "last_commit_days": _last_commit_days(repo),
        "open_critical_issues": (repo.analysis or {}).get("_open_critical_issues", 0),
        "has_release_artifact": (repo.analysis or {}).get("_has_release_artifact", False),
        "release_count": (repo.analysis or {}).get("_release_count", 0),
        "claim_gap": claim_gap,
        "visibility": repo.visibility,
    }


def _infer_stage(scores, analysis: dict, meta: dict) -> str:
    ship = scores.ship_score
    a = analysis
    if meta.get("has_release_artifact") and ship >= 55:
        return Stage.RELEASED
    if ship >= 75:
        return Stage.RELEASABLE
    if ship >= 58:
        return Stage.BETA
    if ship >= 40 and a.get("primary_workflow_present"):
        return Stage.ALPHA
    if a.get("loc", 0) < 150 and not a.get("entrypoints"):
        return Stage.IDEA
    return Stage.PROTOTYPE


def _clear_previous(db: Session, repo_id: int) -> None:
    score_ids = [s.id for s in db.scalars(
        select(ReadinessScore).where(ReadinessScore.repository_id == repo_id)
    ).all()]
    if score_ids:
        db.execute(delete(ScoreComponent).where(ScoreComponent.readiness_score_id.in_(score_ids)))
        db.execute(delete(ReadinessScore).where(ReadinessScore.id.in_(score_ids)))
    claim_ids = [c.id for c in db.scalars(
        select(FeatureClaim).where(FeatureClaim.repository_id == repo_id)
    ).all()]
    if claim_ids:
        db.execute(delete(FeatureEvidence).where(FeatureEvidence.claim_id.in_(claim_ids)))
        db.execute(delete(FeatureClaim).where(FeatureClaim.id.in_(claim_ids)))
    db.execute(delete(Blocker).where(Blocker.repository_id == repo_id))


def analyze_repository(db: Session, repo: Repository, *, sync_run_id: int | None = None) -> dict:
    """Analyze a single repository and persist all derived results."""
    user = db.get(User, repo.user_id)
    weights = (user.scoring_weights if user else None) or None

    path = Path(repo.clone_path) if repo.clone_path else None
    if path and path.exists():
        analysis = analyze_path(path).to_dict()
    else:
        # Fall back to whatever partial analysis was captured at ingest time.
        analysis = dict(repo.analysis or {})
        analysis.setdefault("readme", {"present": bool(repo.description), "length": len(repo.description or ""), "claims": []})

    # carry github-derived meta hints that live on repo.analysis
    for k in ("_open_critical_issues", "_has_release_artifact", "_release_count"):
        if repo.analysis and k in repo.analysis:
            analysis[k] = repo.analysis[k]

    claims = classify_claims(analysis)
    meta = _build_meta(repo, analysis, claims["claim_gap"])
    scores = compute_scores(analysis, meta, weights=weights)
    blockers = detect_blockers(analysis, meta, scores.dimensions, claims)

    _clear_previous(db, repo.id)

    # persist readiness score + components
    rs = ReadinessScore(
        repository_id=repo.id,
        buildability=scores.dimensions["buildability"],
        functional_completeness=scores.dimensions["functional_completeness"],
        product_clarity=scores.dimensions["product_clarity"],
        installation_quality=scores.dimensions["installation_quality"],
        test_confidence=scores.dimensions["test_confidence"],
        security_readiness=scores.dimensions["security_readiness"],
        release_readiness=scores.dimensions["release_readiness"],
        documentation_quality=scores.dimensions["documentation_quality"],
        differentiation=scores.dimensions["differentiation"],
        maintenance_burden=scores.dimensions["maintenance_burden"],
        ship_score=scores.ship_score,
        weights=scores.weights,
    )
    db.add(rs)
    db.flush()
    for comp in scores.components:
        db.add(ScoreComponent(readiness_score_id=rs.id, **comp))

    # persist claims + evidence
    for c in claims["claims"]:
        claim = FeatureClaim(
            repository_id=repo.id, feature=c["feature"][:300], source=c["source"],
            claim_text=c["claim_text"], truth=c["truth"], claim_status=c["claim_status"],
            confidence=c["confidence"], rationale=c["rationale"],
        )
        db.add(claim)
        db.flush()
        for ev in c["evidence"]:
            db.add(FeatureEvidence(
                claim_id=claim.id, kind=ev["kind"], label=ev["label"][:300],
                path=ev.get("path"), excerpt=ev.get("excerpt"), supports=ev.get("supports", True),
            ))

    # persist blockers
    for b in blockers:
        db.add(Blocker(
            repository_id=repo.id, kind=b["kind"], severity=b["severity"], title=b["title"][:300],
            detail=b["detail"], evidence=b.get("evidence", []), blocks_release=b.get("blocks_release", True),
        ))

    # update repository derived fields
    repo.primary_language = analysis.get("primary_language") or repo.primary_language
    repo.languages = analysis.get("languages") or {}
    repo.frameworks = analysis.get("frameworks") or []
    repo.platforms = analysis.get("platforms") or []
    repo.build_systems = analysis.get("build_systems") or []
    repo.loc = analysis.get("loc", 0)
    repo.file_count = analysis.get("file_count", repo.file_count)
    repo.size_kb = analysis.get("size_kb", repo.size_kb)
    repo.has_ci = analysis.get("has_ci", False)
    repo.has_tests = analysis.get("has_tests", False)
    repo.has_dockerfile = analysis.get("has_dockerfile", False)
    repo.has_env_example = analysis.get("has_env_example", False)
    repo.has_install_docs = (analysis.get("install") or {}).get("has_install_docs", False)
    repo.license = analysis.get("license") or repo.license
    repo.security_concerns = analysis.get("security") or []
    repo.doc_quality = _doc_quality(scores.dimensions["documentation_quality"])
    repo.ship_score = scores.ship_score
    repo.stage = _infer_stage(scores, analysis, meta)
    if repo.build_status == "unknown" and not analysis.get("build_systems"):
        repo.build_status = BuildStatus.NO_BUILD
    if repo.test_status == "unknown":
        repo.test_status = TestStatus.NONE if not analysis.get("has_tests") else TestStatus.UNKNOWN
    # keep meta hints but store full analysis
    keep = {k: analysis[k] for k in ("_open_critical_issues", "_has_release_artifact", "_release_count") if k in analysis}
    repo.analysis = {**analysis, **keep}
    repo.last_analyzed_at = utcnow()

    db.add(RepositorySnapshot(
        repository_id=repo.id, sync_run_id=sync_run_id, stage=repo.stage,
        ship_score=repo.ship_score, build_status=repo.build_status,
        metrics={"loc": repo.loc, "blockers": len(blockers), "claim_gap": claims["claim_gap"]},
    ))
    db.commit()
    return {"ship_score": repo.ship_score, "stage": repo.stage, "blockers": len(blockers),
            "claim_gap": claims["claim_gap"], "dimensions": scores.dimensions}


def _doc_quality(score: float) -> str:
    if score >= 70:
        return "good"
    if score >= 40:
        return "fair"
    return "poor"
