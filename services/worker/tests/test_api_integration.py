"""End-to-end API integration over the demonstration workspace."""
from tests.conftest import csrf, register_owner


def _enable_demo(client):
    r = client.post("/api/demo/enable", headers=csrf(client))
    assert r.status_code == 200, r.text
    return r.json()


def test_full_demo_flow(client):
    register_owner(client)
    result = _enable_demo(client)
    assert result["repositories"] == 12
    assert result["families"] == 3

    # portfolio inventory
    repos = client.get("/api/portfolio/repos?demo=true").json()
    assert len(repos) == 12
    strong = next(r for r in repos if r["name"] == "pulse-dashboard")
    assert strong["ship_score"] and strong["ship_score"] > 60

    # families with evidence
    fams = client.get("/api/families?demo=true").json()["families"]
    assert len(fams) == 3
    fam = client.get(f"/api/families/{fams[0]['id']}").json()
    assert all(m["evidence"] for m in fam["members"])
    assert fam["feature_matrix"]["rows"] is not None

    # dossier + transparent scores
    dossier = client.get(f"/api/portfolio/repos/{strong['id']}/dossier").json()
    assert dossier["smallest_credible_release"]
    assert dossier["current_reality"]
    scores = client.get(f"/api/portfolio/repos/{strong['id']}/scores").json()
    assert scores["ship_score"] is not None
    assert "buildability" in scores["components"]

    # claim vs reality on the misleading README repo
    mis = next(r for r in repos if r["name"] == "aurora-notes-v2")
    dv = client.get(f"/api/portfolio/repos/{mis['id']}/dossier").json()
    statuses = {c["status"] for c in dv["claim_vs_reality"]}
    assert statuses & {"unsupported", "partial", "contradicted"}

    # today: ship next + a single next action
    today = client.get("/api/today?demo=true").json()
    assert today["ship_next"] is not None
    assert today["next_action"] is not None

    # recommendations distinguish categories
    recs = client.get("/api/recommendations?demo=true").json()
    assert recs["recommendations"][0]["rank"] == 1
    assert "most_complete" in recs["categories"]


def test_intent_confirmation_creates_decision(client):
    register_owner(client)
    _enable_demo(client)
    items = client.get("/api/intent/items?demo=true").json()
    approved = next(i for i in items if i["status"] == "approved")
    r = client.post(f"/api/intent/items/{approved['id']}/confirm", json={"status": "approved"}, headers=csrf(client))
    assert r.status_code == 200
    assert r.json()["decision_id"] is not None


def test_contradiction_check_warns(client):
    register_owner(client)
    _enable_demo(client)
    r = client.post("/api/decisions/check?statement=Switch%20Aurora%20Notes%20to%20MongoDB&demo=true", headers=csrf(client))
    assert r.status_code == 200
    assert r.json()["has_conflict"] is True


def test_prompt_forge_is_execution_ready(client):
    register_owner(client)
    _enable_demo(client)
    repos = client.get("/api/portfolio/repos?demo=true").json()
    rid = repos[0]["id"]
    r = client.post("/api/prompt-forge", json={"repository_id": rid, "target": "claude_code"}, headers=csrf(client))
    assert r.status_code == 200
    prompt = r.json()["prompt"]
    for section in ("Objective", "Acceptance criteria", "Forbidden shortcuts", "Required final report"):
        assert section in prompt


def test_analyze_job_runs_host_safe(client):
    register_owner(client)
    _enable_demo(client)
    repos = client.get("/api/portfolio/repos?demo=true").json()
    rid = repos[0]["id"]
    r = client.post("/api/jobs", json={"repository_id": rid, "mode": "analyze", "objective": "inspect"}, headers=csrf(client))
    assert r.status_code == 200
    job_id = r.json()["id"]
    from app.db import SessionLocal
    from app.queue.worker import run_once
    db = SessionLocal()
    assert run_once(db) is True
    db.close()
    detail = client.get(f"/api/jobs/{job_id}").json()
    assert detail["status"] == "succeeded"


def test_release_and_backup(client):
    register_owner(client)
    _enable_demo(client)
    repos = client.get("/api/portfolio/repos?demo=true").json()
    rid = repos[0]["id"]
    rc = client.post("/api/releases", json={"repository_id": rid, "version": "0.1.0"}, headers=csrf(client))
    assert rc.status_code == 200
    assert len(rc.json()["checklist"]) > 0

    backup = client.post("/api/backup", data={"passphrase": "backup-pass-123"}, headers=csrf(client))
    assert backup.status_code == 200
    assert len(backup.content) > 100
