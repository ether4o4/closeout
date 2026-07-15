from app.core import crypto, security
from tests.conftest import csrf, register_owner


def test_encrypt_decrypt_roundtrip():
    secret = "ghp_supersecrettoken_1234567890"
    token = crypto.encrypt(secret)
    assert token != secret
    assert secret not in token
    assert crypto.decrypt(token) == secret


def test_decrypt_garbage_returns_none():
    assert crypto.decrypt("not-a-valid-token") is None


def test_fingerprint_is_stable_and_non_reversible():
    fp1 = crypto.fingerprint("abc123")
    fp2 = crypto.fingerprint("abc123")
    assert fp1 == fp2
    assert len(fp1) == 12
    assert "abc123" not in fp1


def test_vault_lock_unlock_cycle():
    security._vault_unlocked_until.clear()
    assert security.is_vault_unlocked(1) is False
    security.unlock_vault(1)
    assert security.is_vault_unlocked(1) is True
    security.lock_vault(1)
    assert security.is_vault_unlocked(1) is False


def test_vault_idle_expiry(monkeypatch):
    import datetime as dt
    security._vault_unlocked_until.clear()
    security.unlock_vault(1)
    # Force expiry into the past.
    security._vault_unlocked_until[1] = security.utcnow() - dt.timedelta(seconds=1)
    assert security.is_vault_unlocked(1) is False


def test_unlock_endpoint_requires_correct_password(client):
    register_owner(client)
    client.post("/api/auth/vault/lock", headers=csrf(client))
    bad = client.post("/api/auth/vault/unlock", json={"password": "wrong"}, headers=csrf(client))
    assert bad.status_code == 401
    good = client.post("/api/auth/vault/unlock", json={"password": "supersecret1"}, headers=csrf(client))
    assert good.status_code == 200
    assert good.json()["unlocked"] is True


def test_stored_credential_is_encrypted_at_rest(client):
    register_owner(client)
    client.post("/api/sources", json={"kind": "github_pat", "name": "gh", "token": "ghp_plainsecret"}, headers=csrf(client))
    from app.db import SessionLocal
    from app.models.user import Credential
    from sqlalchemy import select
    db = SessionLocal()
    cred = db.scalar(select(Credential))
    assert cred is not None
    assert "ghp_plainsecret" not in cred.encrypted_value
    assert crypto.decrypt(cred.encrypted_value) == "ghp_plainsecret"
    db.close()
