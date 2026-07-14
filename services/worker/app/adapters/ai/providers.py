"""Concrete AI provider adapters. All make real API calls when configured."""
from __future__ import annotations

import time

import httpx

from app.adapters.ai.base import AIMessage, AIProvider, AIResponse, estimate_tokens
from app.models.enums import ProviderKind

# Rough price table (USD per 1K tokens) for cost estimates. Clearly approximate.
PRICE_PER_1K = {
    "gpt-4o": (0.005, 0.015), "gpt-4o-mini": (0.00015, 0.0006),
    "gpt-4.1": (0.002, 0.008), "o3-mini": (0.0011, 0.0044),
    "claude-3-5-sonnet": (0.003, 0.015), "claude-3-5-haiku": (0.0008, 0.004),
    "claude-3-opus": (0.015, 0.075), "gemini-1.5-pro": (0.00125, 0.005),
    "gemini-1.5-flash": (0.000075, 0.0003), "default": (0.001, 0.003),
}


def _price(model: str, pt: int, ct: int) -> float:
    key = next((k for k in PRICE_PER_1K if k in (model or "").lower()), "default")
    pin, pout = PRICE_PER_1K[key]
    return round(pt / 1000 * pin + ct / 1000 * pout, 6)


class OpenAICompatibleProvider(AIProvider):
    """OpenAI /chat/completions — also covers OpenRouter and custom gateways."""

    kind = ProviderKind.OPENAI

    def complete(self, messages, *, model=None, max_tokens=1024, temperature=0.2) -> AIResponse:
        model = model or self.default_model or "gpt-4o-mini"
        base = (self.base_url or "https://api.openai.com/v1").rstrip("/")
        payload = {
            "model": model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "max_tokens": max_tokens, "temperature": temperature,
        }
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if self.config.get("referer"):
            headers["HTTP-Referer"] = self.config["referer"]
        start = time.time()
        try:
            resp = httpx.post(f"{base}/chat/completions", json=payload, headers=headers, timeout=120)
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as e:
            return AIResponse(text="", model=model, provider_kind=self.kind, error=str(e)[:300])
        text = (data.get("choices") or [{}])[0].get("message", {}).get("content", "")
        usage = data.get("usage", {})
        pt = usage.get("prompt_tokens", estimate_tokens(" ".join(m.content for m in messages)))
        ct = usage.get("completion_tokens", estimate_tokens(text))
        return AIResponse(text=text, model=model, provider_kind=self.kind,
                          prompt_tokens=pt, completion_tokens=ct, cost_estimate_usd=_price(model, pt, ct),
                          latency_ms=int((time.time() - start) * 1000), raw=usage)

    def embed(self, texts, *, model=None):
        if not self.api_key:
            return super().embed(texts)
        base = (self.base_url or "https://api.openai.com/v1").rstrip("/")
        try:
            resp = httpx.post(f"{base}/embeddings",
                              json={"model": model or "text-embedding-3-small", "input": texts},
                              headers={"Authorization": f"Bearer {self.api_key}"}, timeout=60)
            resp.raise_for_status()
            return [d["embedding"] for d in resp.json()["data"]]
        except (httpx.HTTPError, ValueError, KeyError):
            return super().embed(texts)


class OpenRouterProvider(OpenAICompatibleProvider):
    kind = ProviderKind.OPENROUTER

    def __init__(self, **kw):
        super().__init__(**kw)
        self.base_url = self.base_url or "https://openrouter.ai/api/v1"


class OllamaProvider(OpenAICompatibleProvider):
    kind = ProviderKind.OLLAMA

    def __init__(self, **kw):
        super().__init__(**kw)
        self.base_url = self.base_url or "http://localhost:11434/v1"
        self.api_key = self.api_key or "ollama"


class AnthropicProvider(AIProvider):
    kind = ProviderKind.ANTHROPIC

    def complete(self, messages, *, model=None, max_tokens=1024, temperature=0.2) -> AIResponse:
        model = model or self.default_model or "claude-3-5-sonnet-20241022"
        base = (self.base_url or "https://api.anthropic.com").rstrip("/")
        system = "\n".join(m.content for m in messages if m.role == "system")
        turns = [{"role": m.role, "content": m.content} for m in messages if m.role in ("user", "assistant")]
        payload = {"model": model, "max_tokens": max_tokens, "temperature": temperature, "messages": turns}
        if system:
            payload["system"] = system
        headers = {"x-api-key": self.api_key or "", "anthropic-version": "2023-06-01",
                   "content-type": "application/json"}
        start = time.time()
        try:
            resp = httpx.post(f"{base}/v1/messages", json=payload, headers=headers, timeout=120)
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as e:
            return AIResponse(text="", model=model, provider_kind=self.kind, error=str(e)[:300])
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        usage = data.get("usage", {})
        pt = usage.get("input_tokens", 0)
        ct = usage.get("output_tokens", 0)
        return AIResponse(text=text, model=model, provider_kind=self.kind, prompt_tokens=pt,
                          completion_tokens=ct, cost_estimate_usd=_price(model, pt, ct),
                          latency_ms=int((time.time() - start) * 1000), raw=usage)


class GeminiProvider(AIProvider):
    kind = ProviderKind.GEMINI

    def complete(self, messages, *, model=None, max_tokens=1024, temperature=0.2) -> AIResponse:
        model = model or self.default_model or "gemini-1.5-flash"
        base = (self.base_url or "https://generativelanguage.googleapis.com").rstrip("/")
        contents = [{"role": "user" if m.role != "assistant" else "model",
                     "parts": [{"text": m.content}]} for m in messages if m.role != "system"]
        system = "\n".join(m.content for m in messages if m.role == "system")
        payload = {"contents": contents,
                   "generationConfig": {"maxOutputTokens": max_tokens, "temperature": temperature}}
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        url = f"{base}/v1beta/models/{model}:generateContent?key={self.api_key or ''}"
        start = time.time()
        try:
            resp = httpx.post(url, json=payload, timeout=120)
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as e:
            return AIResponse(text="", model=model, provider_kind=self.kind, error=str(e)[:300])
        cand = (data.get("candidates") or [{}])[0]
        text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []))
        meta = data.get("usageMetadata", {})
        pt = meta.get("promptTokenCount", 0)
        ct = meta.get("candidatesTokenCount", 0)
        return AIResponse(text=text, model=model, provider_kind=self.kind, prompt_tokens=pt,
                          completion_tokens=ct, cost_estimate_usd=_price(model, pt, ct),
                          latency_ms=int((time.time() - start) * 1000), raw=meta)


PROVIDER_CLASSES = {
    ProviderKind.OPENAI: OpenAICompatibleProvider,
    ProviderKind.ANTHROPIC: AnthropicProvider,
    ProviderKind.GEMINI: GeminiProvider,
    ProviderKind.OPENROUTER: OpenRouterProvider,
    ProviderKind.OLLAMA: OllamaProvider,
    ProviderKind.CUSTOM: OpenAICompatibleProvider,
}


def make_provider(kind: str, *, api_key=None, base_url=None, default_model=None, config=None) -> AIProvider:
    from app.adapters.ai.base import LocalEmbeddingProvider
    if kind == ProviderKind.LOCAL_EMBEDDING:
        return LocalEmbeddingProvider()
    cls = PROVIDER_CLASSES.get(kind, OpenAICompatibleProvider)
    return cls(api_key=api_key, base_url=base_url, default_model=default_model, config=config)
