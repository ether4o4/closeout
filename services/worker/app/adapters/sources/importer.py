"""Import pipeline for documents and conversation archives.

Handles ChatGPT exports, Markdown/text/JSON/CSV/HTML, project notes, and ZIP
bundles. Produces ImportedDocument + DocumentChunk (with local embeddings) and,
for conversations/notes, ExtractedIntentItem candidates for the user to confirm.
"""
from __future__ import annotations

import csv
import io
import json
import zipfile

from sqlalchemy.orm import Session

from app.adapters.ai.orchestrator import embed_texts
from app.engines.intent import extract_intent, parse_chatgpt_export
from app.models.intent import DocumentChunk, ExtractedIntentItem, ImportedDocument
from app.util.text import chunk_text, embed, strip_html


def _to_text(kind: str, content_type: str, raw: bytes) -> tuple[str, dict]:
    text = raw.decode("utf-8", errors="ignore") if isinstance(raw, bytes) else raw
    meta: dict = {}
    ct = (content_type or "").lower()
    if ct.endswith("html") or ct == "html":
        return strip_html(text), meta
    if ct == "csv":
        try:
            reader = csv.reader(io.StringIO(text))
            rows = list(reader)
            meta["rows"] = len(rows)
            return "\n".join(", ".join(r) for r in rows), meta
        except csv.Error:
            return text, meta
    if ct == "json":
        try:
            data = json.loads(text)
            return json.dumps(data, indent=2)[:200_000], meta
        except (json.JSONDecodeError, ValueError):
            return text, meta
    return text, meta


def import_document(db: Session, *, user_id: int, kind: str, title: str, raw: bytes | str,
                    content_type: str = "text", connection_id: int | None = None,
                    is_demo: bool = False, extract: bool = True) -> ImportedDocument:
    raw_bytes = raw.encode("utf-8") if isinstance(raw, str) else raw
    doc = ImportedDocument(
        user_id=user_id, connection_id=connection_id, is_demo=is_demo, kind=kind,
        title=title[:300], content_type=content_type, byte_size=len(raw_bytes),
    )
    db.add(doc)
    db.flush()

    intent_source = None
    if kind in ("chatgpt", "conversation") or content_type == "chatgpt":
        conversations = parse_chatgpt_export(raw_bytes)
        intent_source = conversations
        text = "\n\n".join(
            f"[{m['role']}] {m['text']}" for c in conversations for m in c["messages"]
        )
        doc.meta = {"conversations": len(conversations)}
    else:
        text, meta = _to_text(kind, content_type, raw_bytes)
        doc.meta = meta

    # chunk + embed
    chunks = chunk_text(text)
    vectors = embed_texts(db, user_id, chunks) if chunks else []
    for i, (chunk, vec) in enumerate(zip(chunks, vectors)):
        db.add(DocumentChunk(
            document_id=doc.id, user_id=user_id, ordinal=i, text=chunk,
            tokens=max(1, len(chunk) // 4), embedding=vec,
        ))
    doc.chunk_count = len(chunks)

    # extract intent candidates
    if extract:
        if intent_source is None and kind in ("notes", "project_notes", "markdown", "text"):
            intent_source = [{"title": title, "messages": [{"role": "user", "text": text, "ts": None}]}]
        if intent_source:
            for item in extract_intent(intent_source):
                db.add(ExtractedIntentItem(
                    user_id=user_id, document_id=doc.id, is_demo=is_demo,
                    category=item["category"], statement=item["statement"][:2000],
                    status=item["status"], project_hint=item.get("project_hint"),
                    excerpt=item.get("excerpt"), signals=item.get("signals", []),
                    confidence=item.get("confidence"), provenance=item.get("provenance"),
                ))

    doc.processed = True
    db.commit()
    db.refresh(doc)
    return doc


def import_zip_documents(db: Session, *, user_id: int, zip_bytes: bytes,
                         connection_id: int | None = None, is_demo: bool = False) -> list[ImportedDocument]:
    """Import supported text documents found inside a ZIP archive."""
    out = []
    ext_map = {".md": "markdown", ".txt": "text", ".json": "json", ".csv": "csv", ".html": "html", ".htm": "html"}
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        for name in zf.namelist():
            if name.endswith("/"):
                continue
            lower = name.lower()
            ext = next((e for e in ext_map if lower.endswith(e)), None)
            if not ext:
                continue
            try:
                data = zf.read(name)
            except (KeyError, RuntimeError):
                continue
            kind = "chatgpt" if lower.endswith("conversations.json") else ext_map[ext]
            out.append(import_document(
                db, user_id=user_id, kind=kind, title=name.rsplit("/", 1)[-1],
                raw=data, content_type=ext_map[ext], connection_id=connection_id, is_demo=is_demo,
            ))
    return out
