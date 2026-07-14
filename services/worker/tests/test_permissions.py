from tests.conftest import csrf, register_owner


def test_unauthenticated_requests_are_rejected(client):
    assert client.get("/api/portfolio/repos").status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_mutating_request_without_csrf_is_forbidden(client):
    register_owner(client)
    # No CSRF header -> 403 from the CSRF middleware.
    r = client.post("/api/decisions", json={"statement": "x", "status": "approved"})
    assert r.status_code == 403


def test_mutating_request_with_csrf_succeeds(client):
    register_owner(client)
    r = client.post("/api/decisions", json={"statement": "Use Postgres", "status": "approved"}, headers=csrf(client))
    assert r.status_code == 200


def test_storing_credential_requires_unlocked_vault(client):
    register_owner(client)
    # Lock the vault, then try to store a provider key.
    client.post("/api/auth/vault/lock", headers=csrf(client))
    r = client.post("/api/providers", json={"kind": "openai", "name": "k", "api_key": "sk-secret"}, headers=csrf(client))
    assert r.status_code == 423  # vault locked


def test_github_scan_requires_unlocked_vault(client):
    register_owner(client)
    # create a github connection (token stored while unlocked)
    r = client.post("/api/sources", json={"kind": "github_pat", "name": "gh", "token": "ghp_x"}, headers=csrf(client))
    assert r.status_code == 200
    conn_id = r.json()["id"]
    client.post("/api/auth/vault/lock", headers=csrf(client))
    r2 = client.post(f"/api/sources/{conn_id}/scan", headers=csrf(client))
    assert r2.status_code == 423
