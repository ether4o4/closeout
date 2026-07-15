"""Authentication, sessions, CSRF, and the credential vault lock.

Local-first owner model: passwords hashed with Argon2id, sessions carried in a
signed timed cookie, CSRF via a signed double-submit token. The vault (decryption
of stored secrets) auto-locks after an idle timeout and must be unlocked with the
owner password before secrets can be used.
"""
from __future__ import annotations

import datetime as dt
import secrets

from argon2 import PasswordHasher
from argon2 import exceptions as argon2_exc
from fastapi import Cookie, Depends, HTTPException, Request, Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, utcnow
from app.models.user import AuditEvent, User

settings = get_settings()
_ph = PasswordHasher()  # Argon2id defaults
_session_serializer = URLSafeTimedSerializer(settings.secret_key, salt="closeout-session")
_csrf_serializer = URLSafeTimedSerializer(settings.secret_key, salt="closeout-csrf")

# In-process vault unlock state: user_id -> unlock-expiry (single-container model).
_vault_unlocked_until: dict[int, dt.datetime] = {}


# ---- passwords ---------------------------------------------------------------

def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(hashed: str, password: str) -> bool:
    try:
        return _ph.verify(hashed, password)
    except (argon2_exc.VerifyMismatchError, argon2_exc.InvalidHashError, argon2_exc.VerificationError):
        return False


def needs_rehash(hashed: str) -> bool:
    try:
        return _ph.check_needs_rehash(hashed)
    except argon2_exc.InvalidHashError:
        return True


# ---- sessions ----------------------------------------------------------------

def create_session_token(user_id: int) -> str:
    return _session_serializer.dumps({"uid": user_id})


def read_session_token(token: str) -> int | None:
    try:
        data = _session_serializer.loads(token, max_age=settings.session_max_age_seconds)
        return int(data["uid"])
    except (BadSignature, SignatureExpired, KeyError, ValueError, TypeError):
        return None


def set_session_cookie(response: Response, user_id: int) -> None:
    response.set_cookie(
        settings.session_cookie,
        create_session_token(user_id),
        max_age=settings.session_max_age_seconds,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(settings.session_cookie, path="/")


# ---- CSRF (signed double-submit) ---------------------------------------------

def issue_csrf_token() -> str:
    return _csrf_serializer.dumps(secrets.token_urlsafe(16))


def valid_csrf_token(token: str | None) -> bool:
    if not token:
        return False
    try:
        _csrf_serializer.loads(token, max_age=settings.session_max_age_seconds)
        return True
    except (BadSignature, SignatureExpired):
        return False


# ---- dependencies ------------------------------------------------------------

def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    token = request.cookies.get(settings.session_cookie)
    uid = read_session_token(token) if token else None
    if not uid:
        raise HTTPException(status_code=401, detail="Not authenticated")
    user = db.get(User, uid)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    token = request.cookies.get(settings.session_cookie)
    uid = read_session_token(token) if token else None
    return db.get(User, uid) if uid else None


def require_csrf(request: Request) -> None:
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    header = request.headers.get("x-csrf-token")
    cookie = request.cookies.get("closeout_csrf")
    if not valid_csrf_token(header) or header != cookie:
        raise HTTPException(status_code=403, detail="CSRF validation failed")


# ---- vault -------------------------------------------------------------------

def unlock_vault(user_id: int) -> None:
    _vault_unlocked_until[user_id] = utcnow() + dt.timedelta(
        seconds=settings.vault_idle_timeout_seconds
    )


def lock_vault(user_id: int) -> None:
    _vault_unlocked_until.pop(user_id, None)


def touch_vault(user_id: int) -> None:
    """Extend the idle window if the vault is currently unlocked."""
    if is_vault_unlocked(user_id):
        unlock_vault(user_id)


def is_vault_unlocked(user_id: int) -> bool:
    exp = _vault_unlocked_until.get(user_id)
    if not exp:
        return False
    if utcnow() > exp:
        _vault_unlocked_until.pop(user_id, None)
        return False
    return True


def require_vault(user: User = Depends(get_current_user)) -> User:
    if not is_vault_unlocked(user.id):
        raise HTTPException(status_code=423, detail="Vault is locked")
    touch_vault(user.id)
    return user


# ---- audit -------------------------------------------------------------------

def audit(db: Session, *, user_id: int | None, action: str, subject_type: str | None = None,
          subject_id: int | None = None, severity: str = "info", ip: str | None = None,
          detail: dict | None = None) -> None:
    db.add(AuditEvent(
        user_id=user_id, action=action, subject_type=subject_type,
        subject_id=subject_id, severity=severity, ip=ip, detail=detail or {},
    ))
    db.commit()


def owner_exists(db: Session) -> bool:
    return db.scalar(select(User).limit(1)) is not None
