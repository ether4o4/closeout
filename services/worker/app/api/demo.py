"""Demonstration workspace endpoints (clearly labeled, isolated from live data)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import security
from app.db import get_db
from app.demo.workspace import build_demo_workspace, reset_demo_workspace
from app.models.repo import Repository
from app.models.user import User

router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.get("/status")
def demo_status(user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    count = len(db.scalars(select(Repository).where(
        Repository.user_id == user.id, Repository.is_demo.is_(True), Repository.deleted_at.is_(None))).all())
    return {"enabled": count > 0, "repositories": count}


@router.post("/enable")
def enable_demo(user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    result = build_demo_workspace(db, user.id)
    security.audit(db, user_id=user.id, action="demo.enable", detail=result)
    return {"ok": True, "label": "DEMONSTRATION DATA", **result}


@router.post("/reset")
def reset_demo(user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    reset_demo_workspace(db, user.id)
    return {"ok": True}
