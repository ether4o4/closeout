"""Build Room (sandbox jobs), Prompt Forge, and Release Center."""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import security
from app.db import SessionLocal, get_db
from app.engines.claims import classify_claims
from app.engines.dossier import build_dossier
from app.engines.blockers import detect_blockers
from app.engines.prompt_forge import TARGETS, build_prompt
from app.models.build import JobLog, Patch, ReleaseCandidate, SandboxJob, Task, TestRun
from app.models.enums import JobMode, JobStatus, ReleaseTarget
from app.models.intent import Decision
from app.models.repo import Repository
from app.models.user import User
from app.schemas import (
    CreateJobRequest,
    JobOut,
    PromptForgeRequest,
    ReleaseCandidateRequest,
)
from app.queue.worker import approve_job, enqueue

router = APIRouter(prefix="/api", tags=["build"])


# ---------------- Build Room ----------------

@router.get("/jobs", response_model=list[JobOut])
def list_jobs(repository_id: int | None = None, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    q = select(SandboxJob).where(SandboxJob.user_id == user.id)
    if repository_id:
        q = q.where(SandboxJob.repository_id == repository_id)
    rows = db.scalars(q.order_by(SandboxJob.id.desc()).limit(50)).all()
    return [JobOut.model_validate(r) for r in rows]


@router.post("/jobs", response_model=JobOut)
def create_job(body: CreateJobRequest, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    if body.mode not in JobMode.ALL:
        raise HTTPException(status_code=400, detail="Invalid job mode")
    if body.repository_id:
        repo = db.get(Repository, body.repository_id)
        if not repo or repo.user_id != user.id:
            raise HTTPException(status_code=404, detail="Repository not found")
    job = SandboxJob(
        user_id=user.id, repository_id=body.repository_id, branch=body.branch, mode=body.mode,
        objective=body.objective, command=body.command, network_enabled=body.network_enabled,
        model_role=body.model_role, context=body.context or {},
    )
    enqueue(db, job)
    security.audit(db, user_id=user.id, action="job.create", subject_type="sandbox_job", subject_id=job.id,
                   detail={"mode": body.mode, "network": body.network_enabled})
    return JobOut.model_validate(job)


@router.get("/jobs/{job_id}", response_model=JobOut)
def job_detail(job_id: int, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    job = db.get(SandboxJob, job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobOut.model_validate(job)


@router.get("/jobs/{job_id}/patches")
def job_patches(job_id: int, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    job = db.get(SandboxJob, job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Job not found")
    patches = db.scalars(select(Patch).where(Patch.job_id == job_id)).all()
    tests = db.scalars(select(TestRun).where(TestRun.job_id == job_id)).all()
    return {
        "patches": [{"id": p.id, "summary": p.summary, "diff": p.diff, "files_changed": p.files_changed,
                     "additions": p.additions, "deletions": p.deletions, "approved": p.approved, "applied": p.applied}
                    for p in patches],
        "tests": [{"framework": t.framework, "passed": t.passed, "failed": t.failed, "status": t.status} for t in tests],
    }


@router.post("/patches/{patch_id}/approve")
def approve_patch(patch_id: int, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    patch = db.get(Patch, patch_id)
    if not patch:
        raise HTTPException(status_code=404, detail="Patch not found")
    job = db.get(SandboxJob, patch.job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Patch not found")
    patch.approved = True
    db.commit()
    security.audit(db, user_id=user.id, action="patch.approve", subject_type="patch", subject_id=patch.id)
    return {"ok": True}


@router.post("/jobs/{job_id}/approve", response_model=JobOut)
def approve(job_id: int, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    job = db.get(SandboxJob, job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.mode in JobMode.WRITE_MODES and not security.is_vault_unlocked(user.id):
        raise HTTPException(status_code=423, detail="Unlock the vault to approve a write job")
    approve_job(db, job, approver=user.username)
    security.audit(db, user_id=user.id, action="job.approve", subject_type="sandbox_job", subject_id=job.id, severity="medium")
    return JobOut.model_validate(job)


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
def cancel(job_id: int, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    job = db.get(SandboxJob, job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Job not found")
    job.cancel_requested = True
    if job.status in (JobStatus.QUEUED, JobStatus.AWAITING_APPROVAL):
        job.status = JobStatus.CANCELLED
    db.commit()
    return JobOut.model_validate(job)


@router.get("/jobs/{job_id}/logs")
def job_logs(job_id: int, after: int = 0, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    job = db.get(SandboxJob, job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Job not found")
    logs = db.scalars(select(JobLog).where(JobLog.job_id == job_id, JobLog.ordinal >= after)
                      .order_by(JobLog.ordinal)).all()
    return {"status": job.status, "logs": [{"ordinal": l.ordinal, "stream": l.stream, "line": l.line} for l in logs]}


@router.get("/jobs/{job_id}/stream")
async def job_stream(job_id: int, user: User = Depends(security.get_current_user)):
    async def gen():
        sent = 0
        while True:
            db = SessionLocal()
            try:
                job = db.get(SandboxJob, job_id)
                if not job or job.user_id != user.id:
                    yield f"event: error\ndata: {json.dumps({'error': 'not found'})}\n\n"
                    return
                logs = db.scalars(select(JobLog).where(JobLog.job_id == job_id, JobLog.ordinal >= sent)
                                  .order_by(JobLog.ordinal)).all()
                for l in logs:
                    yield f"data: {json.dumps({'ordinal': l.ordinal, 'stream': l.stream, 'line': l.line})}\n\n"
                    sent = l.ordinal + 1
                if job.status in (JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.CANCELLED):
                    yield f"event: done\ndata: {json.dumps({'status': job.status, 'exit_code': job.exit_code})}\n\n"
                    return
            finally:
                db.close()
            await asyncio.sleep(0.5)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---------------- Prompt Forge ----------------

@router.get("/prompt-forge/targets")
def prompt_targets():
    return {"targets": [{"id": k, "label": v} for k, v in TARGETS.items()]}


@router.post("/prompt-forge")
def forge_prompt(body: PromptForgeRequest, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    repo = db.get(Repository, body.repository_id) if body.repository_id else None
    if body.repository_id and (not repo or repo.user_id != user.id):
        raise HTTPException(status_code=404, detail="Repository not found")

    verified_state, files, objective = [], [], body.objective or "Complete the next release-blocking task."
    decisions = []
    if repo:
        analysis = repo.analysis or {}
        claims = classify_claims(analysis)
        dims = {}
        meta = {"build_status": repo.build_status, "test_status": repo.test_status, "visibility": repo.visibility}
        blockers = detect_blockers(analysis, meta, dims, claims)
        dossier = build_dossier(name=repo.name, analysis=analysis, meta=meta, scores=dims, claims=claims, blockers=blockers)
        verified_state = [c["question"] + " " + ("YES" if c["ok"] else "NO") + f" ({c['note']})"
                          for c in dossier["current_reality"]]
        files = (analysis.get("entrypoints") or []) + [b.get("evidence", [""])[0] for b in blockers if b.get("evidence")]
        files = [f for f in files if f][:10]
        if not body.objective and dossier["completion_plan"]:
            objective = dossier["completion_plan"][0]["title"] + " — " + dossier["completion_plan"][0]["detail"]
        for d in db.scalars(select(Decision).where(
                Decision.user_id == user.id, Decision.repository_id == repo.id,
                Decision.status == "approved", Decision.deleted_at.is_(None)).limit(12)).all():
            decisions.append(d.statement)

    if body.task_id:
        task = db.get(Task, body.task_id)
        if task and task.user_id == user.id:
            objective = task.title + (f" — {task.detail}" if task.detail else "")

    prompt = build_prompt({
        "repo_name": repo.name if repo else "the repository",
        "branch": f"closeout/{body.task_id or 'work'}",
        "verified_state": verified_state, "objective": objective, "files": files, "decisions": decisions,
    }, target=body.target)
    return {"target": body.target, "prompt": prompt}


# ---------------- Release Center ----------------

RELEASE_CHECKLISTS = {
    "web": ["Production build succeeds", "Environment documented", "HTTPS/security headers", "Smoke test primary workflow"],
    "docker": ["Image builds", "Image runs from clean state", "Tag + push", "Compose/deploy documented"],
    "android_apk": ["Release build (APK/AAB)", "Signed with release key", "Install on device", "Permissions justified"],
    "python_package": ["Builds sdist/wheel", "Version bumped", "README renders on PyPI", "Install in clean venv"],
    "node_package": ["Builds", "package.json metadata", "Publish dry-run", "Install in clean project"],
    "github_release": ["Tag created", "Changelog written", "Artifacts attached + checksummed", "Release notes"],
    "generic": ["Version chosen", "Changelog", "Install verified clean", "License present", "Artifact + checksum"],
}


def _checklist_for(repo: Repository, targets: list[str]) -> list[dict]:
    items = list(RELEASE_CHECKLISTS["generic"])
    for t in targets:
        items += RELEASE_CHECKLISTS.get(t, [])
    if repo.has_dockerfile:
        items += RELEASE_CHECKLISTS["docker"]
    if "android" in (repo.platforms or []):
        items += RELEASE_CHECKLISTS["android_apk"]
    seen, out = set(), []
    for it in items:
        if it not in seen:
            seen.add(it)
            out.append({"item": it, "done": False})
    return out


def _suggested_targets(repo: Repository) -> list[str]:
    t = []
    if "web" in (repo.platforms or []) or "backend" in (repo.platforms or []):
        t.append(ReleaseTarget.WEB)
    if repo.has_dockerfile:
        t.append(ReleaseTarget.DOCKER)
    if "android" in (repo.platforms or []):
        t.append(ReleaseTarget.ANDROID_APK)
    if repo.primary_language == "Python":
        t.append(ReleaseTarget.PYTHON_PKG)
    if repo.primary_language in ("JavaScript", "TypeScript"):
        t.append(ReleaseTarget.NODE_PKG)
    t.append(ReleaseTarget.GITHUB_RELEASE)
    return t


@router.get("/releases")
def list_releases(demo: bool = False, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ReleaseCandidate).where(
        ReleaseCandidate.user_id == user.id, ReleaseCandidate.is_demo == demo,
        ReleaseCandidate.deleted_at.is_(None)).order_by(ReleaseCandidate.id.desc())).all()
    out = []
    for r in rows:
        repo = db.get(Repository, r.repository_id) if r.repository_id else None
        done = sum(1 for c in (r.checklist or []) if c.get("done"))
        out.append({"id": r.id, "repository_id": r.repository_id, "name": repo.name if repo else None,
                    "version": r.version, "status": r.status, "targets": r.targets,
                    "checklist_done": done, "checklist_total": len(r.checklist or []),
                    "approved": r.approved, "github_release_status": r.github_release_status})
    return {"release_candidates": out}


@router.post("/releases")
def create_release(body: ReleaseCandidateRequest, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    repo = db.get(Repository, body.repository_id)
    if not repo or repo.user_id != user.id:
        raise HTTPException(status_code=404, detail="Repository not found")
    targets = body.targets or _suggested_targets(repo)
    rc = ReleaseCandidate(
        user_id=user.id, is_demo=repo.is_demo, repository_id=repo.id, version=body.version,
        targets=targets, checklist=_checklist_for(repo, targets),
        install_instructions="\n".join((repo.analysis or {}).get("install", {}).get("commands", [])),
        license=repo.license, status="draft",
    )
    db.add(rc)
    db.commit()
    db.refresh(rc)
    security.audit(db, user_id=user.id, action="release.create", subject_type="release_candidate", subject_id=rc.id)
    return {"id": rc.id, "targets": targets, "checklist": rc.checklist}


@router.get("/releases/{rc_id}")
def release_detail(rc_id: int, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    rc = db.get(ReleaseCandidate, rc_id)
    if not rc or rc.user_id != user.id:
        raise HTTPException(status_code=404, detail="Release candidate not found")
    repo = db.get(Repository, rc.repository_id) if rc.repository_id else None
    return {"id": rc.id, "repository_id": rc.repository_id, "name": repo.name if repo else None,
            "version": rc.version, "status": rc.status, "targets": rc.targets, "checklist": rc.checklist,
            "changelog": rc.changelog, "install_instructions": rc.install_instructions,
            "known_limitations": rc.known_limitations, "security_notes": rc.security_notes,
            "license": rc.license, "approved": rc.approved, "github_release_status": rc.github_release_status,
            "screenshots": rc.screenshots}


@router.post("/releases/{rc_id}/checklist")
def update_checklist(rc_id: int, index: int, done: bool,
                     user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    rc = db.get(ReleaseCandidate, rc_id)
    if not rc or rc.user_id != user.id:
        raise HTTPException(status_code=404, detail="Release candidate not found")
    checklist = list(rc.checklist or [])
    if 0 <= index < len(checklist):
        checklist[index]["done"] = done
        rc.checklist = checklist
        db.commit()
    return {"ok": True, "checklist": rc.checklist}


@router.post("/releases/{rc_id}/approve")
def approve_release(rc_id: int, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    rc = db.get(ReleaseCandidate, rc_id)
    if not rc or rc.user_id != user.id:
        raise HTTPException(status_code=404, detail="Release candidate not found")
    incomplete = [c["item"] for c in (rc.checklist or []) if not c.get("done")]
    if incomplete:
        raise HTTPException(status_code=400, detail=f"Checklist incomplete: {len(incomplete)} item(s) remaining")
    rc.approved = True
    rc.approved_by = user.username
    rc.status = "approved"
    db.commit()
    security.audit(db, user_id=user.id, action="release.approve", subject_type="release_candidate",
                   subject_id=rc.id, severity="medium")
    return {"ok": True}
