"""Intent reconstruction from imported conversations and documents.

Parses ChatGPT exports (and simpler transcript formats) and extracts *candidate*
decisions — never treating every brainstormed idea as accepted. Each item is
labeled Proposed / Approved / Rejected / Superseded / Uncertain with the
evidence phrase that triggered it, for the user to confirm or correct.
"""
from __future__ import annotations

import json
import re

from app.models.enums import DecisionStatus

APPROVE = [
    "let's go with", "lets go with", "we'll use", "we will use", "we're using",
    "going with", "decided to", "this is the real", "keep this", "keep the",
    "build it", "ship it", "approved", "yes, do that", "yes do that", "lock it in",
    "final decision", "that's the plan", "make it", "use this", "go with",
]
REJECT = [
    "don't use", "do not use", "drop the", "scrap", "get rid of", "no longer",
    "avoid", "not going to", "won't use", "abandon", "kill the", "remove the",
    "instead of", "reject", "bad idea", "stop using",
]
SUPERSEDE = [
    "actually", "changed my mind", "on second thought", "switch to", "switching to",
    "replace", "migrate to", "move to", "rewrite", "redo", "let's rethink",
]
PROPOSE = [
    "maybe", "what if", "we could", "could use", "thinking about", "idea:",
    "consider", "how about", "i want to", "i'd like to", "planning to", "should we",
]
TECH = [
    "react", "next", "nextjs", "fastapi", "flask", "django", "postgres", "postgresql",
    "sqlite", "mongodb", "redis", "docker", "kubernetes", "typescript", "python",
    "rust", "go", "flutter", "kotlin", "swift", "tailwind", "prisma", "graphql",
    "rest", "grpc", "supabase", "firebase", "sqlalchemy", "vue", "svelte",
]

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def parse_chatgpt_export(raw: str | bytes) -> list[dict]:
    """Return [{title, messages:[{role,text,ts}]}] from a ChatGPT export."""
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="ignore")
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        # Treat as a plain transcript.
        return [{"title": "Transcript", "messages": [{"role": "user", "text": raw, "ts": None}]}]

    conversations = []
    items = data if isinstance(data, list) else [data]
    for conv in items:
        if not isinstance(conv, dict):
            continue
        title = conv.get("title") or "Conversation"
        messages = []
        mapping = conv.get("mapping")
        if isinstance(mapping, dict):
            nodes = []
            for node in mapping.values():
                msg = (node or {}).get("message")
                if not msg:
                    continue
                role = ((msg.get("author") or {}).get("role")) or "user"
                content = msg.get("content") or {}
                parts = content.get("parts") if isinstance(content, dict) else None
                text = ""
                if isinstance(parts, list):
                    text = "\n".join(p for p in parts if isinstance(p, str))
                elif isinstance(content, str):
                    text = content
                if text.strip():
                    nodes.append({"role": role, "text": text, "ts": msg.get("create_time")})
            nodes.sort(key=lambda n: n["ts"] or 0)
            messages = nodes
        elif isinstance(conv.get("messages"), list):
            for m in conv["messages"]:
                if isinstance(m, dict) and m.get("content"):
                    messages.append({
                        "role": m.get("role", "user"),
                        "text": m["content"] if isinstance(m["content"], str) else json.dumps(m["content"]),
                        "ts": m.get("create_time") or m.get("ts"),
                    })
        if messages:
            conversations.append({"title": title, "messages": messages})
    return conversations


def _classify(sentence: str) -> tuple[str, list[str]] | None:
    low = sentence.lower()
    matched = []
    status = None
    # Order matters: supersede/reject dominate approve.
    for phrase in SUPERSEDE:
        if phrase in low:
            matched.append(phrase)
            status = DecisionStatus.SUPERSEDED
            break
    if not status:
        for phrase in REJECT:
            if phrase in low:
                matched.append(phrase)
                status = DecisionStatus.REJECTED
                break
    if not status:
        for phrase in APPROVE:
            if phrase in low:
                matched.append(phrase)
                status = DecisionStatus.APPROVED
                break
    if not status:
        for phrase in PROPOSE:
            if phrase in low:
                matched.append(phrase)
                status = DecisionStatus.PROPOSED
                break
    if not status:
        return None
    if low.strip().endswith("?"):
        status = DecisionStatus.UNCERTAIN
    return status, matched


def _category(sentence: str) -> str:
    low = sentence.lower()
    if any(t in low for t in TECH):
        return "tech_choice"
    if any(w in low for w in ("architecture", "structure", "module", "service", "monorepo", "schema")):
        return "architecture"
    if any(w in low for w in ("name it", "call it", "rename", "named")):
        return "naming"
    if any(w in low for w in ("feature", "add", "support", "screen", "page", "flow")):
        return "feature_decision"
    return "feature_decision"


def _project_hint(text: str) -> str | None:
    # Capitalized multi-word product name or CamelCase token.
    m = re.search(r"\b([A-Z][a-zA-Z0-9]+(?:\s[A-Z][a-zA-Z0-9]+){0,2})\b", text)
    return m.group(1) if m else None


def extract_intent(conversations: list[dict], limit: int = 200) -> list[dict]:
    """Extract candidate decisions from parsed conversations."""
    items: list[dict] = []
    seen: set[str] = set()
    for conv in conversations:
        title = conv.get("title", "")
        for msg in conv.get("messages", []):
            # Weight user messages higher (they express decisions/corrections).
            role = msg.get("role", "user")
            text = msg.get("text", "")
            for sentence in _SENT_SPLIT.split(text):
                s = sentence.strip()
                if len(s) < 12 or len(s) > 320:
                    continue
                res = _classify(s)
                if not res:
                    continue
                status, matched = res
                key = re.sub(r"\W+", " ", s.lower()).strip()[:120]
                if key in seen:
                    continue
                seen.add(key)
                # Assistant-only proposals are weaker evidence -> stay proposed/uncertain
                confidence = "high" if role == "user" and status in (DecisionStatus.APPROVED, DecisionStatus.REJECTED) else "medium"
                if role != "user" and status == DecisionStatus.APPROVED:
                    status = DecisionStatus.PROPOSED
                    confidence = "low"
                items.append({
                    "category": _category(s),
                    "statement": s,
                    "status": status,
                    "project_hint": _project_hint(s) or _project_hint(title),
                    "excerpt": text[:500],
                    "signals": matched,
                    "confidence": confidence,
                    "provenance": f"conversation:{title[:60]}",
                })
                if len(items) >= limit:
                    return items
    return items
