from tests.conftest import csrf, register_owner


def test_status_before_owner(client):
    r = client.get("/api/auth/status")
    assert r.status_code == 200
    body = r.json()
    assert body["owner_exists"] is False
    assert body["authenticated"] is False


def test_register_creates_owner_and_authenticates(client):
    register_owner(client)
    r = client.get("/api/auth/status")
    assert r.json()["authenticated"] is True
    assert r.json()["owner_exists"] is True
    # vault is unlocked right after account creation
    assert r.json()["vault_unlocked"] is True


def test_second_register_is_rejected(client):
    register_owner(client)
    r = client.post("/api/auth/register", json={"username": "other", "password": "anotherpass1"})
    assert r.status_code == 409


def test_login_wrong_password(client):
    register_owner(client)
    client.post("/api/auth/logout", headers=csrf(client))
    r = client.post("/api/auth/login", json={"username": "owner", "password": "wrongpass"})
    assert r.status_code == 401


def test_login_success(client):
    register_owner(client)
    client.post("/api/auth/logout", headers=csrf(client))
    r = client.post("/api/auth/login", json={"username": "owner", "password": "supersecret1"})
    assert r.status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_logout_clears_session(client):
    register_owner(client)
    client.post("/api/auth/logout", headers=csrf(client))
    assert client.get("/api/auth/me").status_code == 401


def test_password_is_hashed_with_argon2id(client):
    register_owner(client)
    from app.db import SessionLocal
    from app.models.user import User
    from sqlalchemy import select
    db = SessionLocal()
    user = db.scalar(select(User))
    assert user.password_hash.startswith("$argon2id$")
    assert "supersecret1" not in user.password_hash
    db.close()
