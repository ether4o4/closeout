"""Model orchestration: role resolution, retrieval, and audited runs.

Assigns providers to functional roles, retrieves only the relevant context
(chunks + decisions) instead of the whole portfolio, records every call in the
model_runs audit table, and returns clearly-labeled deterministic fallbacks when
no provider is configured for a role.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.ai.base import AIMessage, AIResponse
from app.adapters.ai.base import local_embed
from app.adapters.ai.providers import make_provider
from app.core import crypto, security
from app.models.enums import ProviderKind
from app.models.intent import Decision, DocumentChunk
from app.models.user import Credential, ModelProvider, ModelRoleAssignment, ModelRun
from app.util.text import cosine


def resolve_provider(db: Session, user_id: int, role: str):
    """Return (provider, model, provider_kind) or (None, None, None)."""
    assignment = db.scalar(
        select(ModelRoleAssignment).where(
            ModelRoleAssignment.user_id == user_id, ModelRoleAssignment.role == role
        )
    )
    if not assignment or not assignment.provider_id:
        return None, None, None
    prov = db.get(ModelProvider, assignment.provider_id)
    if not prov or not prov.enabled:
        return None, None, None
    api_key = None
    if prov.credential_id:
        # Only decrypt when the vault is unlocked.
        if security.is_vault_unlocked(user_id):
            cred = db.get(Credential, prov.credential_id)
            if cred:
                api_key = crypto.decrypt(cred.encrypted_value)
    provider = make_provider(prov.kind, api_key=api_key, base_url=prov.base_url,
                             default_model=assignment.model or prov.default_model,
                             config=prov.config or {})
    return provider, (assignment.model or prov.default_model), prov.kind


def retrieve_context(db: Session, user_id: int, query: str, k: int = 6) -> list[dict]:
    """Top-k document chunks by cosine similarity to the query embedding."""
    qvec = local_embed(query)
    chunks = db.scalars(
        select(DocumentChunk).where(DocumentChunk.user_id == user_id).limit(2000)
    ).all()
    scored = []
    for ch in chunks:
        if not ch.embedding:
            continue
        scored.append((cosine(qvec, ch.embedding), ch))
    scored.sort(key=lambda x: -x[0])
    return [{"text": ch.text, "score": round(s, 3), "document_id": ch.document_id}
            for s, ch in scored[:k] if s > 0.05]


def relevant_decisions(db: Session, user_id: int, repository_id: int | None = None,
                       family_id: int | None = None, limit: int = 12) -> list[Decision]:
    q = select(Decision).where(Decision.user_id == user_id, Decision.deleted_at.is_(None))
    rows = db.scalars(q.limit(200)).all()
    def rank(d: Decision):
        score = 0
        if repository_id and d.repository_id == repository_id:
            score += 2
        if family_id and d.family_id == family_id:
            score += 2
        if d.status == "approved":
            score += 1
        return -score
    rows.sort(key=rank)
    return rows[:limit]


def run_role(db: Session, user_id: int, role: str, *, system: str, prompt: str,
             subject_type: str | None = None, subject_id: int | None = None,
             max_tokens: int = 1024) -> AIResponse:
    provider, model, kind = resolve_provider(db, user_id, role)
    if not provider:
        resp = AIResponse(
            text="", model="none", provider_kind="none", is_model_output=False,
            error="No model configured for this role. CLOSEOUT's evidence-based "
                  "output is used instead; configure a provider in Settings to enable "
                  "model-generated narrative.",
        )
        _log_run(db, user_id, role, resp, subject_type, subject_id, prompt)
        return resp

    messages = [AIMessage("system", system), AIMessage("user", prompt)]
    resp = provider.complete(messages, model=model, max_tokens=max_tokens)
    _log_run(db, user_id, role, resp, subject_type, subject_id, prompt)
    return resp


def embed_texts(db: Session, user_id: int, texts: list[str]) -> list[list[float]]:
    provider, model, _ = resolve_provider(db, user_id, "embedding")
    if provider:
        try:
            return provider.embed(texts, model=model)
        except Exception:  # noqa: BLE001 - never let embedding failure break import
            pass
    return [local_embed(t) for t in texts]


def _log_run(db: Session, user_id: int, role: str, resp: AIResponse,
             subject_type: str | None, subject_id: int | None, prompt: str) -> None:
    db.add(ModelRun(
        user_id=user_id, role=role, provider_kind=resp.provider_kind, model=resp.model,
        subject_type=subject_type, subject_id=subject_id,
        prompt_tokens=resp.prompt_tokens, completion_tokens=resp.completion_tokens,
        cost_estimate_usd=resp.cost_estimate_usd, latency_ms=resp.latency_ms,
        request_summary=prompt[:500], conclusion=resp.text[:2000] or None, error=resp.error,
    ))
    db.commit()
