"""Isolated sandbox execution for Build Room jobs.

Guarantees:
- Repository code is NEVER executed on the host. Commands run inside a
  disposable Docker container against a throwaway copy of the repo.
- CPU / memory / PID / wall-time / output limits are enforced.
- Outbound network is disabled by default; enabled only with per-job approval.
- Only an explicit, minimal env is passed — never the host environment.
- Every file change is captured as a reviewable unified diff.
- 'analyze' mode performs host-safe static analysis only (reads files, runs
  CLOSEOUT's own engines) and never executes repository code.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import utcnow
from app.engines.analysis import analyze_path
from app.models.build import JobLog, Patch, SandboxJob, TestRun
from app.models.enums import JobMode, JobStatus

settings = get_settings()

IMAGE_BY_LANG = {
    "Python": "python:3.11-slim",
    "JavaScript": "node:20-slim",
    "TypeScript": "node:20-slim",
    "Go": "golang:1.22-alpine",
    "Rust": "rust:1-slim",
}


def docker_available() -> bool:
    if not settings.sandbox_enabled:
        return False
    try:
        r = subprocess.run(["docker", "info"], capture_output=True, timeout=10)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


class JobLogger:
    def __init__(self, db: Session, job_id: int):
        self.db = db
        self.job_id = job_id
        self.ordinal = 0
        self.bytes = 0

    def log(self, line: str, stream: str = "stdout") -> bool:
        """Append a log line. Returns False once the output cap is exceeded."""
        self.bytes += len(line)
        if self.bytes > settings.sandbox_max_output_bytes:
            return False
        self.db.add(JobLog(job_id=self.job_id, ordinal=self.ordinal, stream=stream,
                           line=line[:4000], ts=utcnow()))
        self.ordinal += 1
        if self.ordinal % 10 == 0:
            self.db.commit()
        return True

    def flush(self):
        self.db.commit()


def run_job(db: Session, job: SandboxJob) -> None:
    job.status = JobStatus.RUNNING
    job.started_at = utcnow()
    db.commit()
    logger = JobLogger(db, job.id)
    workdir: Path | None = None
    try:
        from app.models.repo import Repository
        repo = db.get(Repository, job.repository_id) if job.repository_id else None
        src = Path(repo.clone_path) if (repo and repo.clone_path) else None
        logger.log(f"[closeout] job #{job.id} mode={job.mode} objective={job.objective or '-'}", "system")

        if job.mode == JobMode.ANALYZE:
            _run_analyze(db, job, repo, src, logger)
            job.status = JobStatus.SUCCEEDED
            job.exit_code = 0
        else:
            if not src or not src.exists():
                raise RuntimeError("Repository has no local working copy to run against.")
            if not docker_available():
                raise RuntimeError(
                    "Docker sandbox is unavailable. Commands that execute repository "
                    "code require Docker; only 'analyze' mode can run without it."
                )
            workdir = Path(tempfile.mkdtemp(prefix="closeout-job-"))
            _prepare_workdir(src, workdir, logger)
            exit_code = _run_in_docker(db, job, workdir, repo, logger)
            job.exit_code = exit_code
            _capture_results(db, job, workdir, logger)
            job.status = JobStatus.SUCCEEDED if exit_code == 0 else JobStatus.FAILED
    except Exception as e:  # noqa: BLE001 - record failure to the job
        logger.log(f"[closeout] job failed: {e}", "system")
        job.status = JobStatus.FAILED
        job.error = str(e)[:2000]
    finally:
        job.finished_at = utcnow()
        logger.flush()
        db.commit()
        if workdir and workdir.exists():
            shutil.rmtree(workdir, ignore_errors=True)


def _run_analyze(db: Session, job: SandboxJob, repo, src: Path | None, logger: JobLogger) -> None:
    logger.log("[analyze] running host-safe static analysis (no repository code executed)", "system")
    if not src or not src.exists():
        logger.log("[analyze] no local copy; using stored analysis", "system")
        result = (repo.analysis if repo else {}) or {}
    else:
        a = analyze_path(src)
        result = a.to_dict()
        logger.log(f"[analyze] language={a.primary_language} loc={a.loc} frameworks={a.frameworks}")
        logger.log(f"[analyze] tests={a.has_tests} ci={a.has_ci} docker={a.has_dockerfile}")
        logger.log(f"[analyze] security findings={len(a.security)} honesty={a.honesty_signals}")
    findings = (result.get("security") or [])
    job.security_findings = findings
    job.result = {"analysis_summary": {
        "primary_language": result.get("primary_language"),
        "loc": result.get("loc"), "frameworks": result.get("frameworks"),
        "security_findings": len(findings),
    }}
    logger.log("[analyze] done", "system")


def _prepare_workdir(src: Path, workdir: Path, logger: JobLogger) -> None:
    logger.log("[sandbox] copying repository into disposable workspace", "system")
    shutil.copytree(src, workdir / "repo", dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("node_modules", ".venv", "venv", "dist",
                                                   "build", ".next", "target", "__pycache__"))
    repo_dir = workdir / "repo"
    if not (repo_dir / ".git").exists():
        # establish a baseline so we can diff any changes the job makes
        for cmd in (["git", "init", "-q"], ["git", "add", "-A"],
                    ["git", "-c", "user.email=job@closeout", "-c", "user.name=closeout",
                     "commit", "-q", "-m", "baseline", "--no-verify"]):
            subprocess.run(cmd, cwd=repo_dir, capture_output=True, timeout=60, check=False)


def _run_in_docker(db: Session, job: SandboxJob, workdir: Path, repo, logger: JobLogger) -> int:
    repo_dir = workdir / "repo"
    image = (job.context or {}).get("image") or IMAGE_BY_LANG.get(
        repo.primary_language if repo else "", settings.sandbox_image)
    command = job.command or "echo 'no command provided'; ls -la"
    network = "bridge" if job.network_enabled else settings.sandbox_network
    limits = {
        "cpus": settings.sandbox_cpu_limit, "memory": settings.sandbox_memory_limit,
        "pids": settings.sandbox_pids_limit, "timeout": settings.sandbox_timeout_seconds,
        "network": network,
    }
    job.limits = limits
    db.commit()

    container = f"closeout-job-{job.id}"
    docker_cmd = [
        "docker", "run", "--rm", "--name", container,
        "--network", network,
        "--cpus", str(settings.sandbox_cpu_limit),
        "--memory", settings.sandbox_memory_limit,
        "--memory-swap", settings.sandbox_memory_limit,
        "--pids-limit", str(settings.sandbox_pids_limit),
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "-v", f"{repo_dir}:/work",
        "-w", "/work",
        # explicit minimal env only — never inherit host env
        "-e", "CLOSEOUT_JOB=1",
        "-e", "CI=1",
        "-e", "HOME=/work",
        image, "sh", "-lc", command,
    ]
    logger.log(f"[sandbox] image={image} network={network} cpus={settings.sandbox_cpu_limit} "
               f"mem={settings.sandbox_memory_limit} timeout={settings.sandbox_timeout_seconds}s", "system")
    logger.log(f"[sandbox] $ {command}", "system")

    proc = subprocess.Popen(docker_cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, bufsize=1)
    capped = False
    import time
    start = time.time()
    try:
        for line in proc.stdout:  # type: ignore[union-attr]
            if not logger.log(line.rstrip("\n")):
                capped = True
                logger.log("[sandbox] output cap reached — terminating", "system")
                break
            if time.time() - start > settings.sandbox_timeout_seconds:
                logger.log("[sandbox] wall-time limit reached — terminating", "system")
                break
            db.refresh(job)
            if job.cancel_requested:
                logger.log("[sandbox] cancellation requested — terminating", "system")
                break
    finally:
        if proc.poll() is None or capped:
            subprocess.run(["docker", "kill", container], capture_output=True, check=False)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
    return proc.returncode if proc.returncode is not None else 1


def _capture_results(db: Session, job: SandboxJob, workdir: Path, logger: JobLogger) -> None:
    repo_dir = workdir / "repo"
    # unified diff of any changes
    diff = subprocess.run(["git", "add", "-A"], cwd=repo_dir, capture_output=True, check=False)
    diff = subprocess.run(["git", "diff", "--cached", "--no-color"], cwd=repo_dir,
                          capture_output=True, text=True, check=False)
    diff_text = diff.stdout or ""
    stat = subprocess.run(["git", "diff", "--cached", "--numstat"], cwd=repo_dir,
                          capture_output=True, text=True, check=False)
    changed_files, adds, dels = [], 0, 0
    for line in (stat.stdout or "").splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            a, d, f = parts
            changed_files.append(f)
            adds += int(a) if a.isdigit() else 0
            dels += int(d) if d.isdigit() else 0
    job.changed_files = changed_files
    if diff_text.strip():
        db.add(Patch(job_id=job.id, repository_id=job.repository_id, diff=diff_text[:500_000],
                     summary=f"{len(changed_files)} file(s) changed by job command",
                     files_changed=len(changed_files), additions=adds, deletions=dels))
        logger.log(f"[sandbox] captured diff: {len(changed_files)} file(s), +{adds}/-{dels}", "system")
    else:
        logger.log("[sandbox] no file changes produced", "system")

    # parse test output heuristically
    _detect_tests(db, job, logger)

    # security scan of the resulting tree
    a = analyze_path(repo_dir)
    if a.security:
        job.security_findings = a.security
        logger.log(f"[sandbox] {len(a.security)} security finding(s) in resulting tree", "system")


def _detect_tests(db: Session, job: SandboxJob, logger: JobLogger) -> None:
    from sqlalchemy import select
    lines = db.scalars(select(JobLog.line).where(JobLog.job_id == job.id)).all()
    blob = "\n".join(lines).lower()
    import re
    passed = failed = 0
    m = re.search(r"(\d+)\s+passed", blob)
    if m:
        passed = int(m.group(1))
    m = re.search(r"(\d+)\s+failed", blob)
    if m:
        failed = int(m.group(1))
    # jest style: "Tests: 1 failed, 5 passed"
    if passed == 0 and failed == 0:
        m = re.search(r"tests?:\s*(?:(\d+)\s+failed,\s*)?(\d+)\s+passed", blob)
        if m:
            failed = int(m.group(1) or 0)
            passed = int(m.group(2))
    if passed or failed:
        status = "failing" if failed else "passing"
        db.add(TestRun(job_id=job.id, repository_id=job.repository_id, passed=passed,
                       failed=failed, status=status, command=job.command))
        logger.log(f"[sandbox] tests parsed: {passed} passed, {failed} failed", "system")
        if job.repository_id:
            from app.models.repo import Repository
            r = db.get(Repository, job.repository_id)
            if r:
                r.test_status = status
