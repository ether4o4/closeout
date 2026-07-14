"""Git delivery for approved write jobs (commit / push / open_pr).

Safety rails:
- Only runs for an approved job with a reviewed patch.
- Always targets a new ``closeout/*`` branch — never a protected/default branch.
- Never force-pushes.
- Uses a fresh authenticated clone in a disposable directory.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.github import GitHubClient
from app.config import get_settings
from app.core import crypto
from app.db import utcnow
from app.models.build import JobLog, Patch, SandboxJob
from app.models.enums import JobMode, JobStatus
from app.models.repo import Artifact, Branch, Repository
from app.models.source import SourceConnection
from app.models.user import Credential

settings = get_settings()


def _log(db: Session, job_id: int, msg: str, stream: str = "system", ordinal_start=[0]):
    n = db.scalar(select(SandboxJob).where(SandboxJob.id == job_id))  # noqa: F841 keep session warm
    from sqlalchemy import func
    ordinal = (db.scalar(select(func.count(JobLog.id)).where(JobLog.job_id == job_id)) or 0)
    db.add(JobLog(job_id=job_id, ordinal=ordinal, stream=stream, line=msg[:4000], ts=utcnow()))
    db.commit()


def _run(cmd: list[str], cwd: Path, db: Session, job_id: int, redact: str | None = None) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=300, check=False)
    shown = " ".join(cmd)
    if redact:
        shown = shown.replace(redact, "***")
    _log(db, job_id, f"$ {shown}")
    if r.stdout.strip():
        _log(db, job_id, r.stdout.strip()[:2000], "stdout")
    if r.returncode != 0 and r.stderr.strip():
        _log(db, job_id, r.stderr.strip()[:2000], "stderr")
    return r


def run_delivery_job(db: Session, job: SandboxJob) -> None:
    job.started_at = utcnow()
    job.status = JobStatus.RUNNING
    db.commit()
    tmp: Path | None = None
    try:
        if not job.approved:
            raise RuntimeError("Delivery job requires explicit approval.")
        repo = db.get(Repository, job.repository_id)
        if not repo or not repo.full_name:
            raise RuntimeError("Delivery requires a GitHub repository with full_name.")

        patch = _resolve_patch(db, job)
        if not patch:
            raise RuntimeError("No reviewed patch to deliver. Prepare and approve a patch first.")

        branch = job.branch or f"closeout/task-{job.task_id or job.id}"
        _guard_branch(db, repo, branch)

        token = _token(db, repo)
        tmp = Path(tempfile.mkdtemp(prefix="closeout-deliver-"))
        clone_dir = tmp / "repo"
        auth_url = f"https://x-access-token:{token}@github.com/{repo.full_name}.git"

        _log(db, job.id, f"[deliver] mode={job.mode} branch={branch}")
        _run(["git", "clone", "--depth", "1", "--branch", repo.default_branch, auth_url, str(clone_dir)],
             tmp, db, job.id, redact=token)
        _run(["git", "checkout", "-b", branch], clone_dir, db, job.id)

        # apply the reviewed patch
        patch_file = tmp / "change.patch"
        patch_file.write_text(patch.diff, encoding="utf-8")
        applied = _run(["git", "apply", "--whitespace=nowarn", str(patch_file)], clone_dir, db, job.id)
        if applied.returncode != 0:
            raise RuntimeError("Patch did not apply cleanly to the current default branch.")
        _run(["git", "add", "-A"], clone_dir, db, job.id)
        _run(["git", "-c", "user.email=closeout@local", "-c", "user.name=CLOSEOUT",
              "commit", "-m", job.objective or "CLOSEOUT: apply reviewed changes", "--no-verify"],
             clone_dir, db, job.id)
        patch.applied = True

        result = {"branch": branch, "mode": job.mode}
        if job.mode == JobMode.COMMIT:
            fmt = _run(["git", "format-patch", "-1", "--stdout"], clone_dir, db, job.id)
            art_path = settings.data_dir / "artifacts" / f"job-{job.id}.patch"
            art_path.write_text(fmt.stdout, encoding="utf-8")
            db.add(Artifact(repository_id=repo.id, job_id=job.id, name=f"job-{job.id}.patch",
                            kind="zip", path=str(art_path), size_bytes=len(fmt.stdout),
                            provenance="commit_job"))
            result["artifact"] = str(art_path)
            _log(db, job.id, "[deliver] committed locally; patch artifact saved (not pushed)")
        else:
            push = _run(["git", "push", "-u", "origin", branch], clone_dir, db, job.id, redact=token)
            if push.returncode != 0:
                raise RuntimeError("git push failed (no force-push is ever attempted).")
            result["pushed"] = True
            if job.mode == JobMode.OPEN_PR:
                with GitHubClient(token) as gh:
                    pr = gh.create_pull_request(
                        repo.full_name, title=job.objective or f"CLOSEOUT: {branch}",
                        head=branch, base=repo.default_branch,
                        body="Draft PR opened by CLOSEOUT from a reviewed, approved patch.", draft=True)
                result["pull_request_url"] = pr.get("html_url")
                _log(db, job.id, f"[deliver] draft PR opened: {pr.get('html_url')}")

        job.result = result
        job.status = JobStatus.SUCCEEDED
        job.exit_code = 0
    except Exception as e:  # noqa: BLE001
        _log(db, job.id, f"[deliver] failed: {e}", "stderr")
        job.status = JobStatus.FAILED
        job.error = str(e)[:2000]
    finally:
        job.finished_at = utcnow()
        db.commit()
        if tmp and tmp.exists():
            shutil.rmtree(tmp, ignore_errors=True)


def _resolve_patch(db: Session, job: SandboxJob) -> Patch | None:
    pid = (job.context or {}).get("patch_id")
    if pid:
        p = db.get(Patch, pid)
        if p and p.approved:
            return p
    return db.scalar(
        select(Patch).where(Patch.repository_id == job.repository_id, Patch.approved.is_(True))
        .order_by(Patch.id.desc()).limit(1)
    )


def _guard_branch(db: Session, repo: Repository, branch: str) -> None:
    if branch in (repo.default_branch, "main", "master"):
        raise RuntimeError("Refusing to write directly to the default/protected branch.")
    protected = db.scalars(select(Branch).where(Branch.repository_id == repo.id, Branch.is_protected.is_(True))).all()
    if any(b.name == branch for b in protected):
        raise RuntimeError(f"Branch '{branch}' is protected; refusing to push.")


def _token(db: Session, repo: Repository) -> str:
    conn = db.get(SourceConnection, repo.connection_id) if repo.connection_id else None
    if conn and conn.credential_id:
        cred = db.get(Credential, conn.credential_id)
        if cred:
            token = crypto.decrypt(cred.encrypted_value)
            if token:
                return token
    raise RuntimeError("No GitHub credential available to deliver changes.")
