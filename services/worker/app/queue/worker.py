"""PostgreSQL/SQLite-backed job queue and background worker.

The queue is the ``sandbox_jobs`` table. Jobs that write (commit/push/open_pr/
build_rc) sit in AWAITING_APPROVAL until explicitly approved; then they move to
QUEUED. The worker claims QUEUED jobs (FOR UPDATE SKIP LOCKED on Postgres) and
dispatches them by mode. Runs in-process by default and also as a standalone
entrypoint for multi-container deployments.
"""
from __future__ import annotations

import threading
import time

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal, utcnow
from app.models.build import SandboxJob
from app.models.enums import JobMode, JobStatus

settings = get_settings()
_stop = threading.Event()


def claim_next_job(db: Session) -> SandboxJob | None:
    if settings.is_sqlite:
        job = db.scalar(
            select(SandboxJob).where(SandboxJob.status == JobStatus.QUEUED)
            .order_by(SandboxJob.id.asc()).limit(1)
        )
        if job:
            job.status = JobStatus.RUNNING
            db.commit()
        return job
    # PostgreSQL: atomic claim
    row = db.execute(text(
        "SELECT id FROM sandbox_jobs WHERE status = :q ORDER BY id ASC "
        "FOR UPDATE SKIP LOCKED LIMIT 1"
    ), {"q": JobStatus.QUEUED}).first()
    if not row:
        return None
    job = db.get(SandboxJob, row[0])
    if job:
        job.status = JobStatus.RUNNING
        db.commit()
    return job


def process_job(db: Session, job: SandboxJob) -> None:
    from app.sandbox.executor import run_job
    if job.mode in (JobMode.COMMIT, JobMode.PUSH, JobMode.OPEN_PR):
        from app.services.git_service import run_delivery_job
        run_delivery_job(db, job)
    else:
        run_job(db, job)


def run_once(db: Session) -> bool:
    job = claim_next_job(db)
    if not job:
        return False
    try:
        process_job(db, job)
    except Exception as e:  # noqa: BLE001
        job.status = JobStatus.FAILED
        job.error = str(e)[:2000]
        job.finished_at = utcnow()
        db.commit()
    return True


def worker_loop() -> None:
    while not _stop.is_set():
        db = SessionLocal()
        try:
            did = run_once(db)
        except Exception:  # noqa: BLE001 - keep the loop alive
            did = False
        finally:
            db.close()
        if not did:
            time.sleep(settings.worker_poll_interval_seconds)


def start_background_worker() -> threading.Thread | None:
    if not settings.run_inprocess_worker:
        return None
    _stop.clear()
    t = threading.Thread(target=worker_loop, name="closeout-worker", daemon=True)
    t.start()
    return t


def stop_background_worker() -> None:
    _stop.set()


def enqueue(db: Session, job: SandboxJob) -> SandboxJob:
    """Set the initial queue state for a new job based on its mode."""
    job.queued_at = utcnow()
    if job.mode in JobMode.WRITE_MODES and not job.approved:
        job.status = JobStatus.AWAITING_APPROVAL
    else:
        job.status = JobStatus.QUEUED
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def approve_job(db: Session, job: SandboxJob, approver: str) -> SandboxJob:
    job.approved = True
    job.approved_by = approver
    if job.status == JobStatus.AWAITING_APPROVAL:
        job.status = JobStatus.QUEUED
    db.commit()
    return job
