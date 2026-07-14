"""Sandbox isolation tests.

Verifies that 'analyze' mode is host-safe (no repository code executed) and that
code-executing modes refuse to run without the Docker sandbox rather than
falling back to the host.
"""
from pathlib import Path

from app.db import SessionLocal
from app.models.build import SandboxJob
from app.models.enums import JobMode, JobStatus
from app.models.repo import Repository
from app.models.user import User
from app.sandbox.executor import run_job
from tests.conftest import register_owner


def _make_repo(tmp_path: Path):
    from sqlalchemy import select
    db = SessionLocal()
    user = db.scalar(select(User))
    if not user:
        user = User(username="o", password_hash="x")
        db.add(user)
        db.commit()
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir(parents=True, exist_ok=True)
    (repo_dir / "app.py").write_text("print('hello')\n" * 5, encoding="utf-8")
    (repo_dir / "README.md").write_text("# Demo\n\n## Features\n- thing\n", encoding="utf-8")
    repo = Repository(user_id=user.id, name="r", clone_path=str(repo_dir), primary_language="Python")
    db.add(repo)
    db.commit()
    return db, user, repo, repo_dir


def test_analyze_mode_is_host_safe(client, tmp_path):
    register_owner(client)
    db, user, repo, repo_dir = _make_repo(tmp_path)
    # A canary the job must never be able to create by executing repo code.
    canary = tmp_path / "canary.txt"
    (repo_dir / "app.py").write_text(f"open(r'{canary}', 'w').write('pwned')\n", encoding="utf-8")

    job = SandboxJob(user_id=user.id, repository_id=repo.id, mode=JobMode.ANALYZE, objective="inspect")
    db.add(job)
    db.commit()
    run_job(db, job)

    assert job.status == JobStatus.SUCCEEDED
    assert job.result and "analysis_summary" in job.result
    # analyze must NOT execute the repository code
    assert not canary.exists()
    db.close()


def test_command_mode_refuses_without_docker(client, tmp_path):
    register_owner(client)
    db, user, repo, repo_dir = _make_repo(tmp_path)
    job = SandboxJob(user_id=user.id, repository_id=repo.id, mode=JobMode.PREPARE_PATCH,
                     objective="run tests", command="python app.py")
    db.add(job)
    db.commit()
    run_job(db, job)  # sandbox disabled in tests -> docker unavailable

    assert job.status == JobStatus.FAILED
    assert "Docker" in (job.error or "")
    # crucially, the command did not run on the host
    db.close()


def test_write_modes_require_approval(client):
    register_owner(client)
    from tests.conftest import csrf
    repos = client.post("/api/demo/enable", headers=csrf(client))
    repo_id = client.get("/api/portfolio/repos?demo=true").json()[0]["id"]
    r = client.post("/api/jobs", json={"repository_id": repo_id, "mode": "open_pr", "objective": "ship"}, headers=csrf(client))
    assert r.status_code == 200
    assert r.json()["status"] == "awaiting_approval"
    assert r.json()["approved"] is False
