"""AI providers, model roles, settings, scoring weights, audit, backup/restore."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import crypto, security
from app.db import get_db, utcnow
from app.engines.scoring import DEFAULT_SHIP_WEIGHTS
from app.models.enums import ModelRole, ProviderKind
from app.models.user import (
    AuditEvent,
    Credential,
    ModelProvider,
    ModelRoleAssignment,
    ModelRun,
    User,
)
from app.schemas import ProviderRequest, RoleAssignmentRequest, WeightsRequest
from app.services.backup_service import export_backup, restore_backup

router = APIRouter(prefix="/api", tags=["config"])


@router.get("/providers")
def list_providers(user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ModelProvider).where(
        ModelProvider.user_id == user.id, ModelProvider.deleted_at.is_(None))).all()
    return {"providers": [{"id": p.id, "kind": p.kind, "name": p.name, "base_url": p.base_url,
                           "default_model": p.default_model, "enabled": p.enabled,
                           "has_key": p.credential_id is not None} for p in rows],
            "kinds": ProviderKind.ALL}


@router.post("/providers")
def create_provider(body: ProviderRequest, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    if body.kind not in ProviderKind.ALL:
        raise HTTPException(status_code=400, detail="Invalid provider kind")
    cred_id = None
    if body.api_key:
        if not security.is_vault_unlocked(user.id):
            raise HTTPException(status_code=423, detail="Unlock the vault before storing an API key")
        cred = Credential(user_id=user.id, kind=f"{body.kind}_key", label=body.name,
                          encrypted_value=crypto.encrypt(body.api_key.strip()),
                          fingerprint=crypto.fingerprint(body.api_key.strip()))
        db.add(cred)
        db.flush()
        cred_id = cred.id
    prov = ModelProvider(user_id=user.id, kind=body.kind, name=body.name, base_url=body.base_url,
                         default_model=body.default_model, credential_id=cred_id, config=body.config or {})
    db.add(prov)
    db.commit()
    db.refresh(prov)
    security.audit(db, user_id=user.id, action="provider.create", subject_type="model_provider", subject_id=prov.id)
    return {"id": prov.id}


@router.delete("/providers/{provider_id}")
def delete_provider(provider_id: int, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    prov = db.get(ModelProvider, provider_id)
    if not prov or prov.user_id != user.id:
        raise HTTPException(status_code=404, detail="Provider not found")
    prov.deleted_at = utcnow()
    db.commit()
    return {"ok": True}


@router.get("/model-roles")
def list_roles(user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ModelRoleAssignment).where(ModelRoleAssignment.user_id == user.id)).all()
    assigned = {r.role: {"provider_id": r.provider_id, "model": r.model} for r in rows}
    return {"roles": ModelRole.ALL, "assignments": assigned}


@router.post("/model-roles")
def set_role(body: RoleAssignmentRequest, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    if body.role not in ModelRole.ALL:
        raise HTTPException(status_code=400, detail="Invalid role")
    row = db.scalar(select(ModelRoleAssignment).where(
        ModelRoleAssignment.user_id == user.id, ModelRoleAssignment.role == body.role))
    if not row:
        row = ModelRoleAssignment(user_id=user.id, role=body.role)
        db.add(row)
    row.provider_id = body.provider_id
    row.model = body.model
    db.commit()
    return {"ok": True}


@router.get("/model-runs")
def model_runs(user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ModelRun).where(ModelRun.user_id == user.id)
                      .order_by(ModelRun.id.desc()).limit(100)).all()
    total_cost = sum(r.cost_estimate_usd for r in rows)
    total_tokens = sum(r.prompt_tokens + r.completion_tokens for r in rows)
    return {"runs": [{"id": r.id, "role": r.role, "provider_kind": r.provider_kind, "model": r.model,
                      "prompt_tokens": r.prompt_tokens, "completion_tokens": r.completion_tokens,
                      "cost_estimate_usd": r.cost_estimate_usd, "created_at": r.created_at,
                      "error": r.error} for r in rows],
            "total_cost_usd": round(total_cost, 4), "total_tokens": total_tokens}


@router.get("/settings")
def get_settings_ep(user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    return {"settings": user.settings or {}, "scoring_weights": user.scoring_weights or DEFAULT_SHIP_WEIGHTS,
            "default_weights": DEFAULT_SHIP_WEIGHTS, "telemetry_enabled": False}


@router.post("/settings/weights")
def set_weights(body: WeightsRequest, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    weights = {**DEFAULT_SHIP_WEIGHTS}
    for k, v in body.weights.items():
        if k in DEFAULT_SHIP_WEIGHTS:
            weights[k] = max(0.0, float(v))
    user.scoring_weights = weights
    db.commit()
    return {"ok": True, "weights": weights, "note": "Re-analyze repositories to apply new weights."}


@router.get("/audit")
def audit_log(user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(AuditEvent).where(AuditEvent.user_id == user.id)
                      .order_by(AuditEvent.id.desc()).limit(100)).all()
    return {"events": [{"id": e.id, "action": e.action, "subject_type": e.subject_type,
                        "subject_id": e.subject_id, "severity": e.severity, "created_at": e.created_at,
                        "detail": e.detail} for e in rows]}


@router.get("/security/overview")
def security_overview(user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    from app.models.repo import Repository
    repos = db.scalars(select(Repository).where(
        Repository.user_id == user.id, Repository.deleted_at.is_(None))).all()
    exposed = sum(len([s for s in (r.security_concerns or []) if s.get("severity") in ("critical", "high")]) for r in repos)
    return {
        "vault_unlocked": security.is_vault_unlocked(user.id),
        "read_only_github_default": True,
        "telemetry_enabled": False,
        "exposed_credential_findings": exposed,
        "repos_scanned": len(repos),
        "encryption": "Fernet (AES-128-CBC + HMAC) for secrets at rest; Argon2id passwords.",
    }


# ---- backup / restore ----
@router.post("/backup")
def backup(passphrase: str = Form(...), user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    if len(passphrase) < 8:
        raise HTTPException(status_code=400, detail="Passphrase must be at least 8 characters")
    path = export_backup(db, user, passphrase)
    security.audit(db, user_id=user.id, action="backup.export", severity="medium")
    return FileResponse(path, media_type="application/octet-stream", filename=path.rsplit("/", 1)[-1])


@router.post("/restore")
async def restore(passphrase: str = Form(...), file: UploadFile = File(...),
                  user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    data = await file.read()
    try:
        counts = restore_backup(db, user, data, passphrase)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    security.audit(db, user_id=user.id, action="backup.restore", severity="medium", detail=counts)
    return {"ok": True, "restored": counts}
