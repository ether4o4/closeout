"""Imported documents, extracted intent, and the Decision Ledger."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import security
from app.db import get_db, utcnow
from app.models.enums import DecisionStatus
from app.models.intent import Decision, ExtractedIntentItem, ImportedDocument
from app.models.user import User
from app.schemas import (
    ConfirmIntentRequest,
    DecisionOut,
    DecisionRequest,
    IntentItemOut,
)
from app.util.text import cosine, embed, token_set, jaccard

router = APIRouter(prefix="/api", tags=["intent"])


@router.get("/documents")
def list_documents(demo: bool = False, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    docs = db.scalars(select(ImportedDocument).where(
        ImportedDocument.user_id == user.id, ImportedDocument.is_demo == demo,
        ImportedDocument.deleted_at.is_(None)).order_by(ImportedDocument.id.desc())).all()
    return {"documents": [{"id": d.id, "kind": d.kind, "title": d.title, "chunk_count": d.chunk_count,
                           "byte_size": d.byte_size, "processed": d.processed} for d in docs]}


@router.get("/intent/items", response_model=list[IntentItemOut])
def list_intent(demo: bool = False, only_unreviewed: bool = False,
                user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    q = select(ExtractedIntentItem).where(
        ExtractedIntentItem.user_id == user.id, ExtractedIntentItem.is_demo == demo)
    if only_unreviewed:
        q = q.where(ExtractedIntentItem.reviewed.is_(False))
    rows = db.scalars(q.order_by(ExtractedIntentItem.reviewed, ExtractedIntentItem.id.desc()).limit(300)).all()
    return [IntentItemOut.model_validate(r) for r in rows]


@router.post("/intent/items/{item_id}/confirm")
def confirm_intent(item_id: int, body: ConfirmIntentRequest,
                   user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    item = db.get(ExtractedIntentItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Intent item not found")
    if body.status not in DecisionStatus.ALL:
        raise HTTPException(status_code=400, detail="Invalid status")
    item.status = body.status
    item.reviewed = True
    item.repository_id = body.repository_id or item.repository_id
    item.family_id = body.family_id or item.family_id
    decision_id = None
    if body.status == DecisionStatus.APPROVED:
        dec = Decision(
            user_id=user.id, is_demo=item.is_demo, statement=item.statement,
            status=DecisionStatus.APPROVED, decided_on=utcnow(), source=item.provenance or "conversation import",
            reasoning=body.reasoning, repository_id=item.repository_id, family_id=item.family_id,
            origin_intent_id=item.id, confidence=item.confidence, tags=[item.category],
        )
        db.add(dec)
        db.flush()
        decision_id = dec.id
        item.accepted_decision_id = dec.id
    db.commit()
    security.audit(db, user_id=user.id, action="intent.confirm", subject_type="intent_item",
                   subject_id=item.id, detail={"status": body.status})
    return {"ok": True, "decision_id": decision_id}


@router.get("/decisions", response_model=list[DecisionOut])
def list_decisions(demo: bool = False, q: str | None = None,
                   user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Decision).where(
        Decision.user_id == user.id, Decision.is_demo == demo, Decision.deleted_at.is_(None))
        .order_by(Decision.id.desc())).all()
    if q:
        rows = [d for d in rows if q.lower() in d.statement.lower()]
    return [DecisionOut.model_validate(d) for d in rows]


@router.post("/decisions", response_model=DecisionOut)
def create_decision(body: DecisionRequest, user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    dec = Decision(user_id=user.id, statement=body.statement, status=body.status, decided_on=utcnow(),
                   reasoning=body.reasoning, repository_id=body.repository_id, family_id=body.family_id,
                   alternatives=body.alternatives, source="manual")
    db.add(dec)
    db.commit()
    db.refresh(dec)
    security.audit(db, user_id=user.id, action="decision.create", subject_type="decision", subject_id=dec.id)
    return DecisionOut.model_validate(dec)


@router.post("/decisions/{decision_id}/supersede")
def supersede_decision(decision_id: int, by_statement: str,
                       user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    dec = db.get(Decision, decision_id)
    if not dec or dec.user_id != user.id:
        raise HTTPException(status_code=404, detail="Decision not found")
    new = Decision(user_id=user.id, is_demo=dec.is_demo, statement=by_statement, status=DecisionStatus.APPROVED,
                   decided_on=utcnow(), repository_id=dec.repository_id, family_id=dec.family_id, source="manual")
    db.add(new)
    db.flush()
    dec.status = DecisionStatus.SUPERSEDED
    dec.superseded_by_id = new.id
    db.commit()
    return {"ok": True, "new_decision_id": new.id}


@router.post("/decisions/check")
def check_contradiction(statement: str, demo: bool = False,
                        user: User = Depends(security.get_current_user), db: Session = Depends(get_db)):
    """Warn when a proposed statement overlaps a settled decision (avoid reopening)."""
    vec = embed(statement)
    stoks = token_set(statement)
    rows = db.scalars(select(Decision).where(
        Decision.user_id == user.id, Decision.is_demo == demo, Decision.deleted_at.is_(None),
        Decision.status.in_([DecisionStatus.APPROVED, DecisionStatus.REJECTED]))).all()
    related = []
    for d in rows:
        sim = max(cosine(vec, embed(d.statement)), jaccard(stoks, token_set(d.statement)))
        if sim >= 0.45:
            related.append({"decision_id": d.id, "statement": d.statement, "status": d.status,
                            "similarity": round(sim, 3),
                            "warning": f"This overlaps a {d.status} decision — do not reopen without a concrete reason."})
    related.sort(key=lambda x: -x["similarity"])
    return {"related_decisions": related[:5], "has_conflict": bool(related)}
