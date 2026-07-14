import os
import tempfile

# Configure the environment BEFORE importing the app.
_tmp_db = tempfile.mkdtemp()
os.environ.setdefault("CLOSEOUT_DATABASE_URL", f"sqlite:///{_tmp_db}/test.db")
os.environ.setdefault("CLOSEOUT_DATA_DIR", tempfile.mkdtemp())
os.environ.setdefault("CLOSEOUT_SECRET_KEY", "test-secret-key-not-for-production")
os.environ.setdefault("CLOSEOUT_RUN_INPROCESS_WORKER", "false")
os.environ.setdefault("CLOSEOUT_SANDBOX_ENABLED", "false")
os.environ["CLOSEOUT_AUTH_RATE_LIMIT_MAX_REQUESTS"] = "100000"
os.environ["CLOSEOUT_RATE_LIMIT_MAX_REQUESTS"] = "100000"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.core import security as _security  # noqa: E402


def _reset_db():
    with engine.connect() as conn:
        if engine.dialect.name == "sqlite":
            conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        Base.metadata.drop_all(bind=conn)
        Base.metadata.create_all(bind=conn)
        conn.commit()


@pytest.fixture()
def client():
    _reset_db()
    _security._vault_unlocked_until.clear()
    return TestClient(app)


def csrf(client: TestClient) -> dict:
    token = client.cookies.get("closeout_csrf")
    return {"X-CSRF-Token": token} if token else {}


def register_owner(client: TestClient, username="owner", password="supersecret1"):
    r = client.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return r
