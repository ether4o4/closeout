"""Symmetric encryption for secrets at rest (provider keys, tokens).

A Fernet key is derived from ``settings.secret_key`` so operators only manage a
single secret. Encrypted values are stored as opaque strings in the DB; the
plaintext never leaves the worker process and is redacted from logs.
"""
from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings


def _fernet() -> Fernet:
    secret = get_settings().secret_key.encode("utf-8")
    # Derive a stable 32-byte key from the operator secret.
    digest = hashlib.sha256(secret).digest()
    key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt(plaintext: str | None) -> str | None:
    if plaintext is None:
        return None
    return _fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt(token: str | None) -> str | None:
    if token is None:
        return None
    try:
        return _fernet().decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return None


def fingerprint(plaintext: str) -> str:
    """A short, non-reversible fingerprint for displaying which secret is set."""
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()[:12]
