"""Database migration tests — upgrade to head and back down, then up again."""
import os
import subprocess
import tempfile
from pathlib import Path

WORKER_DIR = Path(__file__).resolve().parent.parent


def _alembic(cmd: list[str], db_url: str):
    env = dict(os.environ)
    env["CLOSEOUT_DATABASE_URL"] = db_url
    env["CLOSEOUT_SECRET_KEY"] = "test-secret-key"
    return subprocess.run(["alembic", *cmd], cwd=WORKER_DIR, env=env, capture_output=True, text=True)


def test_migration_up_down_up():
    db_file = Path(tempfile.mkdtemp()) / "mig.db"
    url = f"sqlite:///{db_file}"

    up = _alembic(["upgrade", "head"], url)
    assert up.returncode == 0, up.stderr
    assert db_file.exists()

    # verify tables exist
    import sqlite3
    conn = sqlite3.connect(db_file)
    tables = {r[0] for r in conn.execute("select name from sqlite_master where type='table'")}
    conn.close()
    assert "users" in tables and "repositories" in tables and "alembic_version" in tables

    down = _alembic(["downgrade", "base"], url)
    assert down.returncode == 0, down.stderr

    up2 = _alembic(["upgrade", "head"], url)
    assert up2.returncode == 0, up2.stderr


def test_current_revision_is_head():
    db_file = Path(tempfile.mkdtemp()) / "mig2.db"
    url = f"sqlite:///{db_file}"
    _alembic(["upgrade", "head"], url)
    current = _alembic(["current"], url)
    assert "0001_initial" in (current.stdout + current.stderr)
