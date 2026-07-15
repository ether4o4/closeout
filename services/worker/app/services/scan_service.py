"""Portfolio scan orchestration with staged, observable progress."""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.adapters.github import GitHubClient, get_installation_token, parse_iso
from app.config import get_settings
from app.core import crypto
from app.db import utcnow
from app.models.enums import BuildStatus, SourceKind
from app.models.repo import (
    Branch,
    BuildWorkflow,
    Commit,
    Issue,
    PullRequest,
    Release,
    Repository,
)
from app.models.source import SourceConnection, SourceSyncRun
from app.models.user import Credential
from app.services.analysis_service import analyze_repository
from app.services.portfolio_service import recompute_portfolio

settings = get_settings()

STAGES = [
    "Discovering repositories",
    "Reading manifests and documentation",
    "Inspecting commit history",
    "Detecting frameworks and languages",
    "Finding build systems",
    "Inspecting tests and workflows",
    "Comparing documentation against implementation",
    "Detecting project families",
    "Calculating completion scores",
    "Building the first recommendation",
]


def _set_stage(db: Session, run: SourceSyncRun, stage: str, progress: int) -> None:
    run.stage = stage
    run.progress = progress
    stages = list(run.stages or [])
    if stage not in [s.get("name") for s in stages]:
        stages.append({"name": stage, "done": False})
    for s in stages:
        if s["name"] == stage:
            s["done"] = progress >= 100
    run.stages = stages
    db.commit()


def _resolve_github_token(db: Session, connection: SourceConnection) -> str:
    cfg = connection.config or {}
    if connection.kind == SourceKind.GITHUB_APP and settings.github_app_id and settings.github_app_private_key:
        return get_installation_token(settings.github_app_id, settings.github_app_private_key,
                                      cfg.get("installation_id"))
    if connection.credential_id:
        cred = db.get(Credential, connection.credential_id)
        if cred:
            token = crypto.decrypt(cred.encrypted_value)
            if token:
                return token
    raise ValueError("No GitHub credential available for this connection")


def run_scan(db: Session, connection: SourceConnection, run: SourceSyncRun) -> dict:
    run.status = "running"
    run.started_at = utcnow()
    run.stages = [{"name": s, "done": False} for s in STAGES]
    db.commit()
    try:
        if connection.kind in (SourceKind.GITHUB_APP, SourceKind.GITHUB_PAT):
            result = _scan_github(db, connection, run)
        else:
            result = _scan_local(db, connection, run)

        _set_stage(db, run, "Detecting project families", 90)
        _set_stage(db, run, "Calculating completion scores", 95)
        _set_stage(db, run, "Building the first recommendation", 98)
        portfolio = recompute_portfolio(db, connection.user_id, is_demo=connection.is_demo)

        run.status = "succeeded"
        run.progress = 100
        run.finished_at = utcnow()
        run.repositories_found = result.get("repos", 0)
        connection.last_synced_at = utcnow()
        db.commit()
        return {**result, **portfolio}
    except Exception as e:  # noqa: BLE001 - surface any failure to the sync record
        run.status = "failed"
        run.error = str(e)[:1000]
        run.finished_at = utcnow()
        db.commit()
        raise


def _scan_github(db: Session, connection: SourceConnection, run: SourceSyncRun) -> dict:
    token = _resolve_github_token(db, connection)
    _set_stage(db, run, "Discovering repositories", 5)
    repo_root = settings.data_dir / "repos"
    count = 0
    with GitHubClient(token) as gh:
        repos = gh.list_repositories()
        run.repositories_found = len(repos)
        db.commit()
        total = max(1, len(repos))
        for i, gr in enumerate(repos):
            repo = _upsert_repo_github(db, connection, gr)
            dest = repo_root / gr.full_name.replace("/", "__")
            summary = gh.materialize_repo(gr.full_name, gr.default_branch, dest)
            repo.clone_path = str(dest)
            repo.analysis = {**(repo.analysis or {}), "_materialize": summary}

            _persist_github_related(db, gh, repo, gr)
            analyze_repository(db, repo, sync_run_id=run.id)
            count += 1
            progress = 10 + int(70 * (i + 1) / total)
            _set_stage(db, run, STAGES[min(1 + (i % 6), 6)], progress)
    return {"repos": count}


def _upsert_repo_github(db: Session, connection: SourceConnection, gr) -> Repository:
    repo = db.scalar(select(Repository).where(
        Repository.user_id == connection.user_id,
        Repository.external_id == gr.external_id,
        Repository.deleted_at.is_(None),
    ))
    if not repo:
        repo = Repository(user_id=connection.user_id, connection_id=connection.id,
                          external_id=gr.external_id, is_demo=connection.is_demo)
        db.add(repo)
    repo.name = gr.name
    repo.full_name = gr.full_name
    repo.owner = gr.owner
    repo.description = gr.description
    repo.visibility = gr.visibility
    repo.default_branch = gr.default_branch
    repo.primary_language = gr.language
    repo.topics = gr.topics
    repo.license = gr.license
    repo.size_kb = gr.size_kb
    repo.url = gr.url
    repo.last_commit_at = parse_iso(gr.pushed_at)
    if gr.archived:
        repo.stage = "archived"
    db.flush()
    return repo


def _persist_github_related(db: Session, gh: GitHubClient, repo: Repository, gr) -> None:
    rid = repo.id
    for model in (Commit, Branch, PullRequest, Issue, Release, BuildWorkflow):
        db.execute(delete(model).where(model.repository_id == rid))

    for c in gh.list_commits(gr.full_name):
        db.add(Commit(repository_id=rid, sha=c["sha"], author=c["author"],
                      message=c["message"], committed_at=parse_iso(c["committed_at"])))
    for b in gh.list_branches(gr.full_name):
        db.add(Branch(repository_id=rid, name=b["name"], is_default=(b["name"] == gr.default_branch),
                      is_protected=b["is_protected"], head_sha=b["head_sha"]))
    for p in gh.list_pull_requests(gr.full_name):
        db.add(PullRequest(repository_id=rid, number=p["number"], title=p["title"], state=p["state"],
                           author=p["author"], is_draft=p["is_draft"], head_ref=p["head_ref"],
                           base_ref=p["base_ref"], url=p["url"], merged_at=parse_iso(p["merged_at"])))
    issues = gh.list_issues(gr.full_name)
    open_critical = 0
    for i in issues:
        db.add(Issue(repository_id=rid, number=i["number"], title=i["title"], state=i["state"],
                     labels=i["labels"], is_critical=i["is_critical"], url=i["url"]))
        if i["state"] == "open" and i["is_critical"]:
            open_critical += 1
    releases = gh.list_releases(gr.full_name)
    has_artifact = any(r["has_assets"] and not r["is_draft"] for r in releases)
    for r in releases:
        db.add(Release(repository_id=rid, tag=r["tag"], name=r["name"], is_draft=r["is_draft"],
                       is_prerelease=r["is_prerelease"], has_assets=r["has_assets"],
                       asset_count=r["asset_count"], published_at=parse_iso(r["published_at"]), url=r["url"]))
    build_status = BuildStatus.UNKNOWN
    for w in gh.list_workflows(gr.full_name):
        status = w["last_status"]
        db.add(BuildWorkflow(repository_id=rid, name=w["name"] or "workflow", path=w["path"],
                             last_status=status, last_run_at=parse_iso(w["last_run_at"])))
        if status == "success":
            build_status = BuildStatus.PASSING
        elif status == "failure" and build_status != BuildStatus.PASSING:
            build_status = BuildStatus.FAILING

    repo.build_status = build_status
    repo.release_status = "released" if has_artifact else "none"
    repo.analysis = {**(repo.analysis or {}),
                     "_open_critical_issues": open_critical,
                     "_has_release_artifact": has_artifact,
                     "_release_count": len(releases)}
    db.flush()


def _scan_local(db: Session, connection: SourceConnection, run: SourceSyncRun) -> dict:
    """Analyze repositories already ingested for a local/zip connection."""
    _set_stage(db, run, "Discovering repositories", 10)
    repos = db.scalars(select(Repository).where(
        Repository.connection_id == connection.id, Repository.deleted_at.is_(None)
    )).all()
    total = max(1, len(repos))
    for i, repo in enumerate(repos):
        from app.adapters.sources.repos import recent_commits
        if repo.clone_path:
            db.execute(delete(Commit).where(Commit.repository_id == repo.id))
            for c in recent_commits(Path(repo.clone_path)):
                db.add(Commit(repository_id=repo.id, sha=c["sha"], author=c["author"],
                              message=c["message"], committed_at=c["committed_at"]))
        analyze_repository(db, repo, sync_run_id=run.id)
        _set_stage(db, run, STAGES[min(1 + (i % 6), 6)], 10 + int(70 * (i + 1) / total))
    return {"repos": len(repos)}
