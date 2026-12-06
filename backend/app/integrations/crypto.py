"""Encryption at rest for integration credentials (Fernet: AES-128-CBC + HMAC-SHA256).

Key: INTEGRATION_ENCRYPTION_KEY (a Fernet key, recommended in production) or, if unset, a key derived from SESSION_SECRET.
Rotating whichever key is in use makes stored credentials unreadable; the dashboard then asks for the Vapi keys again.
"""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings


def _fernet() -> Fernet:
    if settings.integration_encryption_key:
        return Fernet(settings.integration_encryption_key.encode())
    if not settings.session_secret:
        raise RuntimeError("Set INTEGRATION_ENCRYPTION_KEY or SESSION_SECRET to store Vapi credentials.")
    key = base64.urlsafe_b64encode(hashlib.sha256(b"tara-integration:" + settings.session_secret.encode()).digest())
    return Fernet(key)


def key_source() -> str:
    return "INTEGRATION_ENCRYPTION_KEY" if settings.integration_encryption_key else "derived from SESSION_SECRET"


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str | None) -> str | None:
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        return None


def fingerprint(secret: str) -> str:
    """Identifies an account key without storing or revealing it."""
    return hashlib.sha256(b"vapi-key:" + secret.encode()).hexdigest()[:12]


def hint(secret: str) -> str:
    return f"…{secret[-4:]}" if len(secret) >= 8 else "…"
