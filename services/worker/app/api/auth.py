"""Authentication, session, and vault endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import security
from app.db import get_db, utcnow
from app.models.user import User
from app.schemas import (
    AuthStatus,
    LoginRequest,
    RegisterRequest,
    UnlockRequest,
    UserOut,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])
settings = get_settings()


def _set_csrf(response: Response) -> None:
    response.set_cookie(
        "closeout_csrf", security.issue_csrf_token(),
        max_age=settings.session_max_age_seconds, httponly=False,
        secure=settings.cookie_secure, samesite=settings.cookie_samesite, path="/",
    )


@router.get("/status", response_model=AuthStatus)
def status(request: Request, db: Session = Depends(get_db)):
    user = security.get_optional_user(request, db)
    return AuthStatus(
        authenticated=user is not None,
        owner_exists=security.owner_exists(db),
        vault_unlocked=security.is_vault_unlocked(user.id) if user else False,
        user=UserOut.model_validate(user) if user else None,
    )


@router.post("/register", response_model=UserOut)
def register(body: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    if security.owner_exists(db):
        raise HTTPException(status_code=409, detail="An owner account already exists")
    user = User(
        username=body.username.strip().lower(),
        password_hash=security.hash_password(body.password),
        display_name=body.display_name or body.username,
        is_owner=True,
        last_login_at=utcnow(),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    security.set_session_cookie(response, user.id)
    _set_csrf(response)
    security.unlock_vault(user.id)  # owner is unlocked right after creating account
    security.audit(db, user_id=user.id, action="auth.register", ip=request.client.host if request.client else None)
    return UserOut.model_validate(user)


@router.post("/login", response_model=UserOut)
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    from sqlalchemy import select
    user = db.scalar(select(User).where(User.username == body.username.strip().lower()))
    ip = request.client.host if request.client else None
    if not user or not security.verify_password(user.password_hash, body.password):
        security.audit(db, user_id=user.id if user else None, action="auth.login_failed", severity="medium", ip=ip)
        raise HTTPException(status_code=401, detail="Invalid username or password")
    if security.needs_rehash(user.password_hash):
        user.password_hash = security.hash_password(body.password)
    user.last_login_at = utcnow()
    db.commit()
    security.set_session_cookie(response, user.id)
    _set_csrf(response)
    security.unlock_vault(user.id)
    security.audit(db, user_id=user.id, action="auth.login", ip=ip)
    return UserOut.model_validate(user)


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    user = security.get_optional_user(request, db)
    if user:
        security.lock_vault(user.id)
        security.audit(db, user_id=user.id, action="auth.logout")
    security.clear_session_cookie(response)
    response.delete_cookie("closeout_csrf", path="/")
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(security.get_current_user)):
    return UserOut.model_validate(user)


# ---- vault ----
@router.get("/vault")
def vault_status(user: User = Depends(security.get_current_user)):
    return {"unlocked": security.is_vault_unlocked(user.id),
            "idle_timeout_seconds": settings.vault_idle_timeout_seconds}


@router.post("/vault/unlock")
def vault_unlock(body: UnlockRequest, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    if not security.verify_password(user.password_hash, body.password):
        raise HTTPException(status_code=401, detail="Incorrect password")
    security.unlock_vault(user.id)
    security.audit(db, user_id=user.id, action="vault.unlock")
    return {"unlocked": True}


@router.post("/vault/lock")
def vault_lock(user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    security.lock_vault(user.id)
    security.audit(db, user_id=user.id, action="vault.lock")
    return {"unlocked": False}
