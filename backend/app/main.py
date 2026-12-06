from __future__ import annotations

import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.routers import chat, dashboard, integrations, vapi
from app.security import client_ip, rate_limit
from app.store import StoreUnavailable, store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("tara")

CONFIG = settings.validate()
for w in CONFIG["warnings"]:
    log.warning("config: %s", w)
for e in CONFIG["errors"]:
    log.error("config: %s", e)

app = FastAPI(title="Tara — Adamas University AI Admission Counsellor", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_origin_regex=settings.cors_origin_regex,
                   allow_methods=["GET", "POST", "PATCH", "OPTIONS"], allow_headers=["Authorization", "Content-Type", "x-vapi-secret"])


# Public, unauthenticated endpoints get a per-IP budget (Vapi webhooks are authenticated by secret; staff by token).
PUBLIC_LIMITS = [  # (method, path regex, limit, window seconds)
    ("POST", r"^/api/sessions/?$", 20, 600),                 # new conversations
    ("POST", r"^/api/sessions/[^/]+/messages$", 40, 60),     # chat messages
    ("POST", r"^/api/sessions/[^/]+/", 30, 60),              # link-vapi, end, ...
    ("GET", r"^/api/(sessions|requests|public|knowledge)/", 120, 60),
]


def _public_limit(request: Request) -> JSONResponse | None:
    import re as _re
    for method, rx, limit, window in PUBLIC_LIMITS:
        if request.method == method and _re.match(rx, request.url.path):
            if not rate_limit(f"{method}:{rx}:{client_ip(request)}", limit, window):
                return JSONResponse({"error": "Too many requests. Please wait a minute and try again."}, status_code=429, headers={"Retry-After": str(window)})
            return None
    return None


@app.middleware("http")
async def request_log(request: Request, call_next):
    rid = uuid.uuid4().hex[:10]
    started = time.perf_counter()
    limited = _public_limit(request)
    if limited:
        return limited
    try:
        response = await call_next(request)
    except StoreUnavailable as e:
        log.error("rid=%s %s %s refused: %s", rid, request.method, request.url.path, e)
        return JSONResponse({"error": "The service can't save data right now because its database isn't configured. Please try again later.",
                             "request_id": rid}, status_code=503)
    except Exception:  # noqa: BLE001
        log.exception("unhandled error rid=%s %s %s", rid, request.method, request.url.path)
        return JSONResponse({"error": "Internal error. Please try again.", "request_id": rid}, status_code=500)
    # paths only — never bodies, query strings or headers (they may hold personal data or tokens)
    log.info("rid=%s %s %s %s %.0fms", rid, request.method, request.url.path, response.status_code, (time.perf_counter() - started) * 1000)
    response.headers["x-request-id"] = rid
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    return JSONResponse({"error": "Invalid request", "details": [{"field": ".".join(str(x) for x in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]}, status_code=422)


app.include_router(chat.router)
app.include_router(vapi.router)
app.include_router(dashboard.router)
app.include_router(integrations.router)


_PING = {"at": 0.0, "ok": True}


def _db_reachable() -> bool:
    if time.time() - _PING["at"] > 15:
        _PING["ok"], _PING["at"] = store.ping(), time.time()
    return _PING["ok"]


@app.get("/live")
def live() -> dict[str, str]:
    """Liveness only: the process is up."""
    return {"status": "alive"}


@app.get("/health")
def health() -> JSONResponse:
    """Readiness. In production: 503 when configuration is invalid or the database is missing or unreachable, so a broken
    deploy fails its health check instead of quietly running on memory."""
    st = store.health()
    reachable = _db_reachable()
    unhealthy = settings.production and (bool(CONFIG["errors"]) or st["kind"] != "supabase" or not reachable)
    degraded = bool(CONFIG["errors"]) or st["errors"] > 0 or not reachable
    body = {"status": "unavailable" if unhealthy else "degraded" if degraded else "ok", "store": st["kind"], "store_reachable": reachable,
            "store_errors": st["errors"], "config": settings.summary(), "config_errors": CONFIG["errors"], "config_warnings": CONFIG["warnings"]}
    return JSONResponse(body, status_code=503 if unhealthy else 200)
