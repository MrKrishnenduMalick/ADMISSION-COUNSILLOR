"""Admin-only API for the Vapi Integration Manager (dashboard > Vapi).

Every response is secret-free: the private key and the connection secret are never returned. Errors carry the steps that
ran, so the dashboard can show exactly where an operation stopped.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.integrations import tool_registry as R
from app.integrations import vapi_manager as M
from app.security import require_admin

router = APIRouter(prefix="/api/admin/integrations/vapi", tags=["integrations"])


class Credentials(BaseModel):
    public_key: str = Field(default="", max_length=200)
    private_key: str = Field(default="", max_length=400)
    server_url: str | None = Field(default=None, max_length=300)


class ReplaceIn(Credentials):
    confirm: bool = False


class ExistingIn(BaseModel):
    assistant_id: str = Field(default="", max_length=120)
    attach_events: bool = False
    confirm_replace_link: bool = False


class CreateIn(BaseModel):
    confirm_replace_link: bool = False


class ConfirmIn(BaseModel):
    confirm: bool = False


def _run(fn, *args: Any, **kw: Any) -> Any:
    try:
        return fn(*args, **kw)
    except M.IntegrationError as e:
        return JSONResponse({"ok": False, "detail": e.message, "steps": e.steps, "status": M.status()}, status_code=e.status)


@router.get("")
def get_status(admin: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    return {"status": M.status(), "history": M.history(20)}


@router.get("/registry")
def registry(admin: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    tmap = (M.load() or {}).get("tool_map") or {}
    return {"tools": [t | {"vapi_tool_id": tmap.get(t["internal_name"], {}).get("id"),
                           "synced_vapi_name": tmap.get(t["internal_name"], {}).get("vapi_name"),
                           "synced_version": tmap.get(t["internal_name"], {}).get("version")} for t in R.public_view()],
            "ownership_marker": R.OWNERSHIP_MARKER}


@router.post("/connect")
def connect(body: Credentials, admin: dict[str, Any] = Depends(require_admin)) -> Any:
    return _run(M.connect, body.public_key, body.private_key, body.server_url, admin["sub"])


@router.post("/assistant/create")
def create(body: CreateIn, admin: dict[str, Any] = Depends(require_admin)) -> Any:
    return _run(M.create_assistant, admin["sub"], body.confirm_replace_link)


@router.post("/assistant/connect")
def connect_existing(body: ExistingIn, admin: dict[str, Any] = Depends(require_admin)) -> Any:
    return _run(M.connect_existing, body.assistant_id, admin["sub"], body.attach_events, body.confirm_replace_link)


@router.post("/sync")
def sync(admin: dict[str, Any] = Depends(require_admin)) -> Any:
    return _run(M.sync, admin["sub"])


@router.post("/test")
def test(admin: dict[str, Any] = Depends(require_admin)) -> Any:
    return _run(M.test_connection, admin["sub"])


@router.post("/disconnect")
def disconnect(body: ConfirmIn, admin: dict[str, Any] = Depends(require_admin)) -> Any:
    return _run(M.disconnect, body.confirm, admin["sub"])


@router.post("/replace")
def replace(body: ReplaceIn, admin: dict[str, Any] = Depends(require_admin)) -> Any:
    return _run(M.replace, body.confirm, body.public_key, body.private_key, body.server_url, admin["sub"])
