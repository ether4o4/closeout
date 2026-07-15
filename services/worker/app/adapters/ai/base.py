"""AI provider abstraction.

A clean adapter interface so any provider (OpenAI-compatible, Anthropic, Gemini,
OpenRouter, Ollama, custom) plugs in identically. A deterministic local embedding
provider ships by default so retrieval works with zero credentials. Model output
is always tagged so it stays distinguishable from programmatic evidence.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.util.text import embed as local_embed


@dataclass
class AIMessage:
    role: str  # system | user | assistant
    content: str


@dataclass
class AIResponse:
    text: str
    model: str
    provider_kind: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_estimate_usd: float = 0.0
    latency_ms: int | None = None
    error: str | None = None
    is_model_output: bool = True  # False for deterministic fallbacks
    raw: dict = field(default_factory=dict)


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class AIProvider:
    kind = "base"

    def __init__(self, *, api_key: str | None = None, base_url: str | None = None,
                 default_model: str | None = None, config: dict | None = None):
        self.api_key = api_key
        self.base_url = base_url
        self.default_model = default_model
        self.config = config or {}

    def complete(self, messages: list[AIMessage], *, model: str | None = None,
                 max_tokens: int = 1024, temperature: float = 0.2) -> AIResponse:
        raise NotImplementedError

    def embed(self, texts: list[str], *, model: str | None = None) -> list[list[float]]:
        # Default: deterministic offline embedding.
        return [local_embed(t) for t in texts]


class LocalEmbeddingProvider(AIProvider):
    """Zero-credential deterministic embeddings (hashing vectorizer)."""

    kind = "local_embedding"

    def complete(self, messages, *, model=None, max_tokens=1024, temperature=0.2) -> AIResponse:
        return AIResponse(
            text="", model="local", provider_kind=self.kind,
            error="Local embedding provider does not support text completion.",
            is_model_output=False,
        )

    def embed(self, texts, *, model=None):
        return [local_embed(t) for t in texts]
