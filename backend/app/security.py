"""Staff authentication for the admission dashboard, webhook verification and PII redaction.

Staff log in with DASHBOARD_PASSWORD and receive a short-lived HMAC-signed bearer token
(no third-party auth service needed). Tokens carry the staff member's display name so status changes
and notes are attributed in the audit trail.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import threading
import time
from typing import Any

import logging

from fastapi import Header, HTTPException, Request

from app.config import settings

log = logging.getLogger("tara.security")
TOKEN_TTL_SECONDS = 12 * 3600
_attempts: dict[str, list[float]] = {}
_lock = threading.Lock()


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def dashboard_ready() -> bool:
    return bool(settings.dashboard_password and settings.session_secret)


def check_login_rate(client: str, limit: int = 8, window: int = 900) -> None:
    now = time.time()
    with _lock:
        recent = [t for t in _attempts.get(client, []) if now - t < window]
        if len(recent) >= limit:
            raise HTTPException(429, "Too many login attempts. Try again in a few minutes.")
        recent.append(now)
        _attempts[client] = recent


_buckets: dict[str, list[float]] = {}


def client_ip(request: Request) -> str:
    """The caller's IP. Render and Vercel put the real client first in X-Forwarded-For."""
    fwd = request.headers.get("x-forwarded-for", "")
    return (fwd.split(",")[0].strip() if fwd else "") or (request.client.host if request.client else "unknown")


def rate_limit(key: str, limit: int, window: int) -> bool:
    """Sliding-window counter per key (in-process; one Render instance). Returns False when the limit is exceeded."""
    now = time.time()
    with _lock:
        recent = [t for t in _buckets.get(key, []) if now - t < window]
        if len(recent) >= limit:
            _buckets[key] = recent
            return False
        recent.append(now)
        _buckets[key] = recent
        if len(_buckets) > 50000:      # bound memory under abuse
            for k in list(_buckets)[:10000]:
                _buckets.pop(k, None)
        return True


def issue_token(staff_name: str, role: str = "staff") -> dict[str, Any]:
    payload = {"sub": staff_name, "role": role, "exp": int(time.time()) + TOKEN_TTL_SECONDS, "v": 1}
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64(hmac.new(settings.session_secret.encode(), body.encode(), hashlib.sha256).digest())  # type: ignore[union-attr]
    return {"token": f"{body}.{sig}", "expires_at": payload["exp"], "staff_name": staff_name, "role": role}


def verify_token(token: str) -> dict[str, Any]:
    try:
        body, sig = token.split(".", 1)
        expected = _b64(hmac.new(settings.session_secret.encode(), body.encode(), hashlib.sha256).digest())  # type: ignore[union-attr]
        if not hmac.compare_digest(sig, expected):
            raise ValueError("bad signature")
        payload = json.loads(_unb64(body))
        if payload.get("exp", 0) < time.time():
            raise ValueError("expired")
        return payload
    except Exception as e:  # noqa: BLE001
        raise HTTPException(401, "Your session has expired or is invalid. Please sign in again.") from e


def require_staff(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """FastAPI dependency protecting every staff/dashboard endpoint."""
    if not dashboard_ready():
        raise HTTPException(503, "The staff dashboard is not configured. Set DASHBOARD_PASSWORD and SESSION_SECRET.")
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Sign in to the staff dashboard first.")
    return verify_token(authorization.split(" ", 1)[1].strip())


def verify_password(password: str) -> bool:
    return bool(settings.dashboard_password) and hmac.compare_digest(password.encode(), settings.dashboard_password.encode())  # type: ignore[union-attr]


def role_for_password(password: str) -> str | None:
    """'admin' for ADMIN_PASSWORD, 'staff' for DASHBOARD_PASSWORD, None otherwise."""
    if settings.admin_password and hmac.compare_digest(password.encode(), settings.admin_password.encode()):
        return "admin"
    return "staff" if verify_password(password) else None


def is_admin(user: dict[str, Any]) -> bool:
    if settings.admin_password:
        return user.get("role") == "admin"
    return not settings.production      # development without ADMIN_PASSWORD: every signed-in user may manage Vapi


def require_admin(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """Integration management (Vapi credentials, assistant, tools) is restricted to the admin role."""
    user = require_staff(authorization)
    if settings.production and not settings.admin_password:
        raise HTTPException(503, "The Vapi Integration Manager needs ADMIN_PASSWORD to be set on the server.")
    if not is_admin(user):
        raise HTTPException(403, "Only an administrator can manage the Vapi integration. Sign in with the admin password.")
    return user


def _accepted_vapi_secrets() -> list[str]:
    secrets_: list[str] = []
    if settings.vapi_webhook_secret:
        secrets_.append(settings.vapi_webhook_secret)
    try:  # secret generated for the dashboard-managed connection (rotates when the account is replaced)
        from app.integrations.vapi_manager import active_webhook_secret
        s = active_webhook_secret()
        if s:
            secrets_.append(s)
    except Exception:  # noqa: BLE001
        log.exception("could not read the active Vapi connection secret")
    return secrets_


def verify_vapi(request: Request) -> None:
    accepted = _accepted_vapi_secrets()
    if not accepted:
        if settings.production:
            raise HTTPException(503, "Webhook secret not configured")
        return  # development: open, reported as a warning in /health
    got = request.headers.get("x-vapi-secret") or request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    if not got or not any(hmac.compare_digest(got.encode(), s.encode()) for s in accepted):
        raise HTTPException(401, "Invalid webhook secret")


# ------------------------------------------------------------------ PII helpers
PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PII_KEYS = {"phone", "email", "name", "student_name", "contact", "contact_phone", "contact_email"}


def phone_hash(phone: str) -> str:
    salt = (settings.session_secret or "tara-dev-salt").encode()
    return hashlib.sha256(salt + phone.encode()).hexdigest()[:32]


def mask_phone(phone: str | None) -> str | None:
    if not phone:
        return phone
    digits = re.sub(r"\D", "", phone)
    return ("•" * max(0, len(digits) - 4)) + digits[-4:]


def redact_text(text: str) -> str:
    return EMAIL_RE.sub("[email]", PHONE_RE.sub("[phone]", text))


def redact(value: Any) -> Any:
    """Recursively remove contact details before logging or persisting tool arguments."""
    if isinstance(value, dict):
        return {k: ("[redacted]" if k in PII_KEYS and v else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return redact_text(value)
    return value
