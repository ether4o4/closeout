"""Text utilities: tokenization, similarity, and a deterministic local embedding.

The embedding is a hashing vectorizer — fully offline and stable across runs, so
retrieval and README similarity work without any external model. When a real
embedding provider is configured it can override this, but the default keeps the
whole product functional with zero credentials.
"""
from __future__ import annotations

import hashlib
import math
import re

_WORD_RE = re.compile(r"[a-z0-9]+")
_STOP = {
    "the", "a", "an", "and", "or", "of", "to", "in", "for", "on", "with", "is",
    "are", "be", "this", "that", "it", "as", "at", "by", "from", "we", "you",
    "i", "our", "your", "will", "can", "using", "use", "used", "app", "project",
}

EMBED_DIM = 256


def tokenize(text: str) -> list[str]:
    return [t for t in _WORD_RE.findall((text or "").lower()) if len(t) > 1]


def content_tokens(text: str) -> list[str]:
    return [t for t in tokenize(text) if t not in _STOP]


def token_set(text: str) -> set[str]:
    return set(content_tokens(text))


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def _hash_index(token: str, dim: int) -> int:
    h = hashlib.md5(token.encode("utf-8")).hexdigest()
    return int(h, 16) % dim


def embed(text: str, dim: int = EMBED_DIM) -> list[float]:
    """Deterministic hashing embedding, L2-normalized."""
    vec = [0.0] * dim
    toks = content_tokens(text)
    if not toks:
        return vec
    for tok in toks:
        idx = _hash_index(tok, dim)
        # signed hashing reduces collisions cancelling out systematically
        sign = 1.0 if int(hashlib.md5(("s" + tok).encode()).hexdigest(), 16) % 2 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0:
        return vec
    return [v / norm for v in vec]


def cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    # vectors are pre-normalized from embed(); clamp for float error
    return max(-1.0, min(1.0, dot))


def normalize_name(name: str) -> str:
    """Strip common suffixes/prefixes so 'my-app-v2' ~ 'MyApp' for grouping."""
    n = re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()
    n = re.sub(
        r"\b(v?\d+(\.\d+)*|final|new|old|copy|rewrite|rework|clone|fork|"
        r"backup|test|demo|prototype|poc|mvp|next|legacy|main|master|app|"
        r"mobile|android|ios|web|api|backend|frontend|server|client|ui)\b",
        " ",
        n,
    )
    return re.sub(r"\s+", " ", n).strip()


def name_tokens(name: str) -> set[str]:
    return {t for t in normalize_name(name).split() if len(t) > 1}


def chunk_text(text: str, size: int = 1200, overlap: int = 150) -> list[str]:
    """Split text into overlapping chunks on paragraph/sentence boundaries."""
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= size:
        return [text]
    chunks = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + size, n)
        if end < n:
            # prefer to break on a newline or sentence end near the boundary
            window = text[start:end]
            for sep in ("\n\n", "\n", ". "):
                idx = window.rfind(sep)
                if idx > size * 0.5:
                    end = start + idx + len(sep)
                    break
        chunks.append(text[start:end].strip())
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return [c for c in chunks if c]


def strip_html(html: str) -> str:
    """Very small HTML-to-text: drop scripts/styles/tags, collapse whitespace."""
    html = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html or "")
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    html = (html.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
            .replace("&quot;", '"').replace("&#39;", "'").replace("&nbsp;", " "))
    return re.sub(r"\s+", " ", html).strip()
