"""Source connections, portfolio scans (with SSE progress), uploads, demo."""
from __future__ import annotations

import asyncio
import json
import threading

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.sources.importer import import_document, import_zip_documents
from app.adapters.sources.repos import ingest_local_folder, ingest_zip_repo
from app.config import get_settings
from app.core import crypto, security
from app.db import SessionLocal, get_db
from app.models.enums import SourceKind
from app.models.repo import Repository
from app.models.source import SourceConnection, SourceSyncRun
from app.models.user import Credential, User
from app.schemas import ConnectionOut, CreateConnectionRequest, SyncRunOut
from app.services.scan_service import run_scan

router = APIRouter(prefix="/api/sources", tags=["sources"])
settings = get_settings()

SOURCE_CARDS = [
    {"kind": SourceKind.GITHUB_APP, "title": "GitHub App", "desc": "Read-only OAuth app install (recommended).", "needs": ["app"]},
    {"kind": SourceKind.GITHUB_PAT, "title": "GitHub Token", "desc": "Personal access token fallback. Read-only scopes.", "needs": ["token"]},
    {"kind": SourceKind.LOCAL_GIT, "title": "Local Git / Folder", "desc": "Analyze a repository or folder on this host.", "needs": ["path"]},
    {"kind": SourceKind.ZIP_UPLOAD, "title": "ZIP Archive", "desc": "Upload a zipped repository.", "needs": ["upload"]},
    {"kind": SourceKind.CHATGPT_EXPORT, "title": "ChatGPT Export", "desc": "Reconstruct intent from conversations.", "needs": ["upload"]},
    {"kind": SourceKind.DOCUMENTS, "title": "Documents", "desc": "Markdown, text, JSON, CSV, HTML.", "needs": ["upload"]},
    {"kind": SourceKind.GOOGLE_DRIVE, "title": "Google Drive Export", "desc": "Upload an exported Drive archive.", "needs": ["upload"]},
    {"kind": SourceKind.GMAIL, "title": "Gmail (optional)", "desc": "Import context from an email export.", "needs": ["upload"]},
    {"kind": SourceKind.CALENDAR, "title": "Calendar (optional)", "desc": "Import an .ics calendar export.", "needs": ["upload"]},
    {"kind": SourceKind.PROJECT_NOTES, "title": "Project Notes", "desc": "Generic notes upload.", "needs": ["upload"]},
]


@router.get("/kinds")
def kinds():
    return {"sources": SOURCE_CARDS}


@router.get("", response_model=list[ConnectionOut])
def list_connections(user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(SourceConnection).where(
        SourceConnection.user_id == user.id, SourceConnection.deleted_at.is_(None)
    ).order_by(SourceConnection.id.desc())).all()
    return [ConnectionOut.model_validate(r) for r in rows]


@router.post("", response_model=ConnectionOut)
def create_connection(body: CreateConnectionRequest, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    cred_id = None
    if body.token:
        if not security.is_vault_unlocked(user.id):
            raise HTTPException(status_code=423, detail="Unlock the vault before storing a credential")
        token = body.token.strip()
        cred = Credential(user_id=user.id, kind=f"{body.kind}_token", label=body.name,
                          encrypted_value=crypto.encrypt(token), fingerprint=crypto.fingerprint(token),
                          scope="read-only" if body.read_only else "read-write")
        db.add(cred)
        db.flush()
        cred_id = cred.id

    conn = SourceConnection(user_id=user.id, kind=body.kind, name=body.name,
                            read_only=body.read_only, credential_id=cred_id, config=body.config or {})
    db.add(conn)
    db.flush()

    # local folder: ingest immediately as a repository
    if body.kind == SourceKind.LOCAL_GIT and body.path:
        try:
            info = ingest_local_folder(body.path)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        db.add(Repository(user_id=user.id, connection_id=conn.id, name=info["name"],
                          full_name=info["name"], clone_path=info["clone_path"],
                          default_branch=info["default_branch"], last_commit_at=info["last_commit_at"],
                          visibility="private"))
    db.commit()
    db.refresh(conn)
    security.audit(db, user_id=user.id, action="source.connect", subject_type="connection", subject_id=conn.id,
                   detail={"kind": body.kind, "read_only": body.read_only})
    return ConnectionOut.model_validate(conn)


def _run_scan_thread(connection_id: int, run_id: int):
    db = SessionLocal()
    try:
        conn = db.get(SourceConnection, connection_id)
        run = db.get(SourceSyncRun, run_id)
        if conn and run:
            try:
                run_scan(db, conn, run)
            except Exception:  # noqa: BLE001 - already recorded on the run
                pass
    finally:
        db.close()


@router.post("/{connection_id}/scan", response_model=SyncRunOut)
def start_scan(connection_id: int, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    conn = db.get(SourceConnection, connection_id)
    if not conn or conn.user_id != user.id:
        raise HTTPException(status_code=404, detail="Connection not found")
    if conn.kind in (SourceKind.GITHUB_APP, SourceKind.GITHUB_PAT) and not security.is_vault_unlocked(user.id):
        raise HTTPException(status_code=423, detail="Unlock the vault to scan GitHub")
    run = SourceSyncRun(connection_id=conn.id, user_id=user.id, status="queued", progress=0)
    db.add(run)
    db.commit()
    db.refresh(run)
    threading.Thread(target=_run_scan_thread, args=(conn.id, run.id), daemon=True).start()
    security.audit(db, user_id=user.id, action="source.scan", subject_type="connection", subject_id=conn.id)
    return SyncRunOut.model_validate(run)


@router.get("/sync/{run_id}", response_model=SyncRunOut)
def sync_status(run_id: int, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    run = db.get(SourceSyncRun, run_id)
    if not run or run.user_id != user.id:
        raise HTTPException(status_code=404, detail="Sync run not found")
    return SyncRunOut.model_validate(run)


@router.get("/sync/{run_id}/stream")
async def sync_stream(run_id: int, user: User = Depends(security.get_current_user)):
    async def gen():
        while True:
            db = SessionLocal()
            try:
                run = db.get(SourceSyncRun, run_id)
                if not run or run.user_id != user.id:
                    yield f"event: error\ndata: {json.dumps({'error': 'not found'})}\n\n"
                    return
                payload = {"id": run.id, "status": run.status, "stage": run.stage,
                           "progress": run.progress, "stages": run.stages,
                           "repositories_found": run.repositories_found, "error": run.error}
                yield f"data: {json.dumps(payload)}\n\n"
                if run.status in ("succeeded", "failed"):
                    return
            finally:
                db.close()
            await asyncio.sleep(0.6)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/upload/repo", response_model=ConnectionOut)
async def upload_repo(name: str = Form(...), file: UploadFile = File(...),
                      user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    data = await file.read()
    conn = SourceConnection(user_id=user.id, kind=SourceKind.ZIP_UPLOAD, name=name, read_only=True)
    db.add(conn)
    db.flush()
    info = ingest_zip_repo(name, data, settings.data_dir / "repos")
    db.add(Repository(user_id=user.id, connection_id=conn.id, name=info["name"], full_name=info["name"],
                      clone_path=info["clone_path"], default_branch=info["default_branch"],
                      last_commit_at=info["last_commit_at"], visibility="private"))
    db.commit()
    db.refresh(conn)
    return ConnectionOut.model_validate(conn)


@router.post("/upload/documents")
async def upload_documents(kind: str = Form("documents"), files: list[UploadFile] = File(...),
                           user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    conn = db.scalar(select(SourceConnection).where(
        SourceConnection.user_id == user.id, SourceConnection.kind == kind, SourceConnection.deleted_at.is_(None)))
    if not conn:
        conn = SourceConnection(user_id=user.id, kind=kind, name=f"{kind} import", read_only=True)
        db.add(conn)
        db.flush()
    imported = 0
    for f in files:
        data = await f.read()
        lower = f.filename.lower()
        if lower.endswith(".zip"):
            docs = import_zip_documents(db, user_id=user.id, zip_bytes=data, connection_id=conn.id)
            imported += len(docs)
        else:
            ct = "json" if lower.endswith(".json") else "csv" if lower.endswith(".csv") else \
                 "html" if lower.endswith((".html", ".htm")) else "markdown" if lower.endswith(".md") else "text"
            doc_kind = "chatgpt" if (kind == SourceKind.CHATGPT_EXPORT or lower.endswith("conversations.json")) else kind
            import_document(db, user_id=user.id, kind=doc_kind, title=f.filename, raw=data, content_type=ct, connection_id=conn.id)
            imported += 1
    db.commit()
    security.audit(db, user_id=user.id, action="source.import_documents", subject_id=conn.id, detail={"count": imported})
    return {"imported": imported, "connection_id": conn.id}


@router.delete("/{connection_id}")
def delete_connection(connection_id: int, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    conn = db.get(SourceConnection, connection_id)
    if not conn or conn.user_id != user.id:
        raise HTTPException(status_code=404, detail="Connection not found")
    from app.db import utcnow
    conn.deleted_at = utcnow()
    for r in db.scalars(select(Repository).where(Repository.connection_id == conn.id)).all():
        r.deleted_at = utcnow()
    db.commit()
    return {"ok": True}
