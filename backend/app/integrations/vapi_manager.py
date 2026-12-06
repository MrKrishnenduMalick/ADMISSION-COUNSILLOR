"""Vapi Integration Manager: one active Vapi account, managed from the admin dashboard.

Vapi is where Tara's AI runs (model, voice, transcription, prompt, calls). This module only manages the *connection*:
it stores the account credentials (encrypted), creates or adopts the Tara assistant, and keeps the Tara tools in that
account in step with the backend's tool registry. Tara's backend never calls an AI model.

Rules enforced here
  * Exactly one active connection (row id 'active' in table vapi_integration). Connecting a different account is only
    possible through replace(confirm=True); disconnect also needs confirm=True.
  * The private key is encrypted at rest, never logged and never returned; status() exposes a fingerprint and the last
    four characters only.
  * Each connection gets its own webhook secret. verify_vapi accepts it, so tools in a replaced account stop working.
  * Ownership: Tara only creates, updates or detaches tools whose description carries the Tara-managed marker AND whose
    server URL is this backend. Unrelated tools are never modified or deleted. Nothing is ever deleted in Vapi.
  * Existing assistant (Option B): only model.toolIds is changed (a union). Model, voice, transcriber, prompt and
    every other setting are sent back exactly as Vapi returned them. The assistant's server URL (call events) is only
    changed if the administrator opts in.
  * A step is reported as done only after Vapi (or the backend self-test) confirmed it.
"""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

import httpx

from app.config import settings
from app.integrations import crypto
from app.integrations import tool_registry as R
from app.integrations.vapi_api import VapiClient, VapiError
from app.integrations.vapi_defaults import ASSISTANT_NAME, assistant_payload
from app.store import store

log = logging.getLogger("tara.vapi_manager")
TABLE = "vapi_integration"
AUDIT = "vapi_integration_audit"
ROW_ID = "active"
SELFTEST_PREFIX = "tara-selftest-"
SELFTEST_TOOL = "get_admission_process"
LEGACY_TRANSFER_TYPES = {"transferCall", "handoff"}
UUID_RX = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")

_lock = threading.RLock()            # serialises management operations (connect, sync, replace...)
_cache_lock = threading.Lock()       # protects the cached row only; webhook verification never waits for an operation
_cache: dict[str, Any] = {"row": None, "at": 0.0}
CACHE_SECONDS = 20

# Test hooks: tests replace these to talk to a fake Vapi and to the in-process backend.
client_factory: Callable[[str], VapiClient] = lambda key: VapiClient(key)            # noqa: E731
backend_client_factory: Callable[[str], httpx.Client] = lambda base: httpx.Client(base_url=base, timeout=httpx.Timeout(45.0, connect=15.0))  # noqa: E731


class IntegrationError(Exception):
    def __init__(self, status: int, message: str, steps: list[dict[str, Any]] | None = None):
        self.status, self.message, self.steps = status, message, steps or []
        super().__init__(message)


# ------------------------------------------------------------------ persistence
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def load(fresh: bool = False) -> dict[str, Any] | None:
    with _cache_lock:
        if not fresh and time.time() - _cache["at"] < CACHE_SECONDS:
            return _cache["row"]
    rows = store.select(TABLE, {"id": ROW_ID}, limit=1, order=None)
    with _cache_lock:
        _cache["row"], _cache["at"] = (rows[0] if rows else None), time.time()
        return _cache["row"]


def _save(row: dict[str, Any]) -> dict[str, Any]:
    row = {**row, "id": ROW_ID, "updated_at": _now()}
    out = store.upsert(TABLE, row)
    if out.get("_persisted") is False:
        raise IntegrationError(503, "The connection could not be saved to the database (Supabase). Nothing was changed in "
                                    "Tara's records; check the database and try again.")
    with _cache_lock:
        _cache["row"], _cache["at"] = row, time.time()
    return row


def _clear() -> None:
    store.delete(TABLE, {"id": ROW_ID})
    with _cache_lock:
        _cache["row"], _cache["at"] = None, time.time()


def _audit(action: str, actor: str, row: dict[str, Any] | None, ok: bool, detail: str) -> None:
    store.insert(AUDIT, {"action": action, "actor": actor, "ok": ok, "detail": detail[:500],
                         "account_fingerprint": (row or {}).get("key_fingerprint"),
                         "assistant_id": (row or {}).get("assistant_id")})


def active_webhook_secret() -> str | None:
    row = load()
    return crypto.decrypt(row.get("webhook_secret_enc")) if row else None


def voice_config() -> dict[str, Any] | None:
    """Public key + assistant id for the browser SDK from the active connection (None if not ready)."""
    row = load()
    if row and row.get("public_key") and row.get("assistant_id"):
        return {"public_key": row["public_key"], "assistant_id": row["assistant_id"], "source": "dashboard"}
    return None


# ------------------------------------------------------------------ step reporting
class Steps:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []

    def ok(self, step: str, detail: str = "") -> None:
        self.items.append({"step": step, "status": "done", "detail": detail})

    def warn(self, step: str, detail: str) -> None:
        self.items.append({"step": step, "status": "warning", "detail": detail})

    def skip(self, step: str, detail: str) -> None:
        self.items.append({"step": step, "status": "skipped", "detail": detail})

    def fail(self, step: str, detail: str) -> None:
        self.items.append({"step": step, "status": "failed", "detail": detail})

    @property
    def failed(self) -> bool:
        return any(i["status"] == "failed" for i in self.items)


def _result(steps: Steps, message: str, **extra: Any) -> dict[str, Any]:
    return {"ok": not steps.failed, "message": message, "steps": steps.items, "status": status(), **extra}


# ------------------------------------------------------------------ validation helpers
def _normalise_server_url(url: str | None) -> str:
    url = (url or settings.public_api_url or "").strip().rstrip("/")
    if not url:
        raise IntegrationError(422, "Enter the backend URL that Vapi should call (your public FastAPI URL, e.g. https://tara-api.onrender.com).")
    if not re.match(r"^https?://[^\s/]+", url):
        raise IntegrationError(422, "The backend URL must start with https://")
    if settings.production and not url.startswith("https://"):
        raise IntegrationError(422, "In production the backend URL must use https://")
    for suffix in ("/api/vapi/tools", "/api/vapi/events", "/api/vapi"):
        if url.endswith(suffix):
            url = url[: -len(suffix)]
    return url


def _check_keys(public_key: str, private_key: str) -> None:
    if not private_key:
        raise IntegrationError(422, "Enter the Vapi private API key.")
    if not public_key:
        raise IntegrationError(422, "Enter the Vapi public key (used by the website's voice button).")
    if public_key.strip() == private_key.strip():
        raise IntegrationError(422, "The public key and the private key are the same. Copy both keys from Vapi > API Keys.")
    if not UUID_RX.match(public_key.strip()):
        raise IntegrationError(422, "The public key does not look like a Vapi public key (a UUID such as 1a2b3c4d-....).")


def _client(row: dict[str, Any]) -> VapiClient:
    key = crypto.decrypt(row.get("private_key_enc"))
    if not key:
        raise IntegrationError(409, "The stored Vapi key cannot be decrypted (the encryption key changed). Replace the Vapi "
                                    "account to enter the keys again.")
    return client_factory(key)


def _require(row: dict[str, Any] | None, assistant: bool = False) -> dict[str, Any]:
    if not row:
        raise IntegrationError(409, "No Vapi account is connected. Connect Vapi first.")
    if assistant and not row.get("assistant_id"):
        raise IntegrationError(409, "No assistant is connected. Create a new Tara assistant or connect an existing one.")
    return row


# ------------------------------------------------------------------ status
def status() -> dict[str, Any]:
    row = load()
    if not row:
        return {"connected": False, "voice_source": "environment" if settings.vapi_public_key and settings.vapi_assistant_id else None,
                "encryption": crypto.key_source() if (settings.integration_encryption_key or settings.session_secret) else "missing",
                "default_server_url": settings.public_api_url, "registry_tools": len(R.definitions())}
    tmap = row.get("tool_map") or {}
    return {
        "connected": True, "public_key": row.get("public_key"), "private_key_hint": row.get("key_hint"),
        "account_fingerprint": row.get("key_fingerprint"), "connected_at": row.get("connected_at"),
        "connected_by": row.get("connected_by"), "server_url": row.get("server_url"),
        "assistant_id": row.get("assistant_id"), "assistant_name": row.get("assistant_name"), "assistant_mode": row.get("assistant_mode"),
        "assistant_status": row.get("assistant_status") or ("not connected" if not row.get("assistant_id") else "unknown"),
        "events_attached": bool(row.get("attach_events")), "tools": {"registry": len(R.definitions()), "mapped": len(tmap),
        "renamed": sorted(k for k, v in tmap.items() if v.get("vapi_name") != k)},
        "last_sync_at": row.get("last_sync_at"), "last_sync_ok": row.get("last_sync_ok"), "last_sync_report": row.get("last_sync_report"),
        "last_test_at": row.get("last_test_at"), "last_test_ok": row.get("last_test_ok"), "last_error": row.get("last_error"),
        "encryption": crypto.key_source(), "registry_tools": len(R.definitions()),
        "secret_rotated_at": row.get("secret_created_at"),
    }


# ------------------------------------------------------------------ connect / disconnect / replace
def _validated_row(public_key: str, private_key: str, server_url: str | None, actor: str, steps: Steps) -> dict[str, Any]:
    public_key, private_key = (public_key or "").strip(), (private_key or "").strip()
    _check_keys(public_key, private_key)
    steps.ok("Check key format", "Public key format is valid. Vapi checks the public key itself when a browser call starts.")
    base = _normalise_server_url(server_url)
    steps.ok("Backend URL", base)
    with client_factory(private_key) as c:
        try:
            c.check_access()
        except VapiError as e:
            steps.fail("Validate private key with Vapi", e.message)
            raise IntegrationError(400 if e.status in (401, 403) else 502, e.message, steps.items) from e
    steps.ok("Validate private key with Vapi", "Vapi accepted the key; it can read assistants and tools in this account.")
    return {"public_key": public_key, "private_key_enc": crypto.encrypt(private_key), "key_hint": crypto.hint(private_key),
            "key_fingerprint": crypto.fingerprint(private_key), "server_url": base, "connected_at": _now(), "connected_by": actor,
            "webhook_secret_enc": crypto.encrypt(secrets.token_urlsafe(32)), "secret_created_at": _now(),
            "assistant_id": None, "assistant_name": None, "assistant_mode": None, "assistant_status": None, "attach_events": False,
            "tool_map": {}, "last_sync_at": None, "last_sync_ok": None, "last_sync_report": None, "last_test_at": None,
            "last_test_ok": None, "last_error": None}


def connect(public_key: str, private_key: str, server_url: str | None, actor: str) -> dict[str, Any]:
    with _lock:
        steps = Steps()
        current = load(fresh=True)
        if current and current.get("key_fingerprint") != crypto.fingerprint((private_key or "").strip()):
            raise IntegrationError(409, "A different Vapi account is already connected. Use 'Replace Vapi account' to switch accounts.")
        row = _validated_row(public_key, private_key, server_url, actor, steps)
        if current:   # same account: keep the assistant, tool mappings and webhook secret; refresh keys and URL
            keep = ("assistant_id", "assistant_name", "assistant_mode", "assistant_status", "attach_events", "tool_map",
                    "webhook_secret_enc", "secret_created_at", "last_sync_at", "last_sync_ok", "last_sync_report", "connected_at")
            row.update({k: current.get(k) for k in keep})
            url_changed = current.get("server_url") != row["server_url"]
        else:
            url_changed = False
        _save(row)
        steps.ok("Save connection", "Credentials encrypted and saved. The private key will not be shown again.")
        _audit("connect", actor, row, True, "same account re-entered" if current else "new connection")
        msg = "Vapi connected. Next: create a new Tara assistant or connect an existing one."
        if current and row.get("assistant_id"):
            msg = "Vapi keys updated." + (" The backend URL changed: run Sync Vapi so the tools call the new URL." if url_changed else "")
        return _result(steps, msg)


def disconnect(confirm: bool, actor: str) -> dict[str, Any]:
    if not confirm:
        raise IntegrationError(400, "Disconnecting needs confirmation.")
    with _lock:
        steps = Steps()
        row = _require(load(fresh=True))
        _clear()
        steps.ok("Remove local connection", "Credentials, assistant link, tool mappings and sync history removed from Tara.")
        steps.skip("Vapi account", "Nothing was deleted in Vapi. The assistant and tools still exist there; their calls to "
                                   "Tara are now refused because the connection secret was removed.")
        _audit("disconnect", actor, row, True, "local connection removed; remote resources kept")
        return _result(steps, "Vapi disconnected. Conversations, students, enquiries and requests are unchanged.")


def replace(confirm: bool, public_key: str, private_key: str, server_url: str | None, actor: str) -> dict[str, Any]:
    """Validate the NEW account first; only then drop the old connection. A failed validation changes nothing."""
    if not confirm:
        raise IntegrationError(400, "Replacing the Vapi account needs confirmation.")
    with _lock:
        steps = Steps()
        old = load(fresh=True)
        if old and old.get("key_fingerprint") == crypto.fingerprint((private_key or "").strip()):
            raise IntegrationError(409, "This is the account that is already connected. Use Connect to update its keys instead.")
        row = _validated_row(public_key, private_key, server_url or (old or {}).get("server_url"), actor, steps)
        if old:
            _clear()
            steps.ok("Remove previous connection", f"Old credentials (key {old.get('key_hint')}), assistant link "
                     f"{old.get('assistant_id') or '(none)'}, tool mappings and sync history removed from Tara.")
            steps.skip("Previous Vapi account", "Nothing was deleted in the old Vapi account. Its assistant and tools remain "
                                                "there but can no longer reach Tara (their secret was retired).")
            _audit("disconnect", actor, old, True, "replaced by another account; remote resources kept")
        _save(row)
        steps.ok("Connect new account", "New credentials encrypted and saved with a new connection secret.")
        _audit("replace", actor, row, True, "new account connected")
        return _result(steps, "Vapi account replaced. Next: create a new Tara assistant or connect an existing one in this account, then Sync.")


# ------------------------------------------------------------------ assistants
def create_assistant(actor: str, confirm_replace_link: bool = False) -> dict[str, Any]:
    """Option A: create the Tara tools, then a new assistant with Tara's defaults and those tools, then verify."""
    with _lock:
        row = _require(load(fresh=True))
        if row.get("assistant_id") and not confirm_replace_link:
            raise IntegrationError(409, f"Assistant {row['assistant_id']} is already connected. Confirm to create a new one "
                                        "instead (the current assistant is not deleted in Vapi).")
        steps = Steps()
        with _client(row) as c:
            try:
                tool_map, report = _sync_tools(c, row, attached_names=set(), steps=steps)
                ids = [v["id"] for v in tool_map.values()]
                secret = crypto.decrypt(row["webhook_secret_enc"])
                created = c.create_assistant(assistant_payload(ids, row["server_url"], secret))
                aid = created.get("id")
                if not aid:
                    raise VapiError("Create assistant", None, "Vapi did not return an assistant id.")
                steps.ok("Create assistant", f"{created.get('name') or ASSISTANT_NAME} ({aid}) created with {len(ids)} tools attached.")
            except VapiError as e:
                steps.fail(e.action, e.message)
                row["last_error"] = e.message
                _save(row)
                raise IntegrationError(502, e.message, steps.items) from e
        row.update({"assistant_id": aid, "assistant_name": created.get("name") or ASSISTANT_NAME, "assistant_mode": "created",
                    "attach_events": True, "tool_map": tool_map, "last_error": None})
        _save(row)
        steps.ok("Save assistant ID", aid)
        _audit("create_assistant", actor, row, True, f"tools created {len(report['created'])}")
    out = sync(actor, _steps=steps, _report=report)
    out["message"] = "New Tara assistant created and connected." if out["ok"] else "Assistant created, but verification found problems (see steps)."
    return out


def connect_existing(assistant_id: str, actor: str, attach_events: bool = False, confirm_replace_link: bool = False) -> dict[str, Any]:
    """Option B: adopt an assistant already in this account. Only its tool list is ever changed."""
    assistant_id = (assistant_id or "").strip()
    if not assistant_id:
        raise IntegrationError(422, "Enter the Assistant ID from the Vapi dashboard.")
    with _lock:
        row = _require(load(fresh=True))
        if row.get("assistant_id") and row["assistant_id"] != assistant_id and not confirm_replace_link:
            raise IntegrationError(409, f"Assistant {row['assistant_id']} is already connected. Confirm to switch to "
                                        f"{assistant_id} (nothing is deleted in Vapi).")
        steps = Steps()
        with _client(row) as c:
            try:
                a = c.get_assistant(assistant_id)
            except VapiError as e:
                msg = ("No assistant with this ID exists in the connected Vapi account. Check the ID, and that it belongs to "
                       "this account.") if e.status in (400, 404) else e.message
                steps.fail("Find assistant in this account", msg)
                raise IntegrationError(404 if e.status in (400, 404) else 502, msg, steps.items) from e
        steps.ok("Find assistant in this account", f"{a.get('name') or '(unnamed)'} ({assistant_id})")
        model = a.get("model") or {}
        steps.ok("Inspect assistant", f"Model {model.get('provider')}/{model.get('model')}, voice "
                 f"{(a.get('voice') or {}).get('provider')}, {len(model.get('toolIds') or [])} tools attached. These settings will not be changed.")
        if row.get("assistant_id") != assistant_id:
            # tool ids from a previously linked assistant stay valid (same account), so the map is kept
            row["assistant_status"] = None
        row.update({"assistant_id": assistant_id, "assistant_name": a.get("name"), "assistant_mode": "existing",
                    "attach_events": bool(attach_events), "last_error": None})
        _save(row)
        steps.ok("Save assistant ID", assistant_id)
        _audit("connect_existing", actor, row, True, f"attach_events={bool(attach_events)}")
    out = sync(actor, _steps=steps)
    out["message"] = "Existing assistant connected and Tara tools attached." if out["ok"] else "Assistant connected, but Sync found problems (see steps)."
    return out


# ------------------------------------------------------------------ sync
def _attached_functions(c: VapiClient, a: dict[str, Any], remote: dict[str, dict[str, Any]]) -> dict[str, str]:
    """function name -> tool id ('inline' for inline model.tools) for everything attached to the assistant."""
    out: dict[str, str] = {}
    model = a.get("model") or {}
    for tid in model.get("toolIds") or []:
        t = remote.get(tid)
        if t and (t.get("function") or {}).get("name"):
            out[t["function"]["name"]] = tid
    for t in model.get("tools") or []:
        name = (t.get("function") or {}).get("name")
        if name:
            out[name] = "inline"
    return out


def _owned(t: dict[str, Any], server_url: str) -> bool:
    return R.is_tara_managed(t) and str((t.get("server") or {}).get("url", "")).startswith(server_url)


def _sync_tools(c: VapiClient, row: dict[str, Any], attached_names: set[str] | dict[str, str], steps: Steps,
                remote_list: list[dict[str, Any]] | None = None) -> tuple[dict[str, dict[str, Any]], dict[str, list]]:
    """Create missing Tara tools and update Tara-managed ones whose definition, URL or secret changed. Idempotent."""
    server_url = row["server_url"]
    secret = crypto.decrypt(row["webhook_secret_enc"])
    secret_fp = hashlib.sha256((secret or "").encode()).hexdigest()[:10]
    remote_list = remote_list if remote_list is not None else c.list_tools()
    remote = {t["id"]: t for t in remote_list if t.get("id")}
    owned_by_name: dict[str, dict[str, Any]] = {}
    for t in remote.values():
        if _owned(t, server_url):
            owned_by_name.setdefault(t["function"]["name"], t)
    old_map: dict[str, dict[str, Any]] = row.get("tool_map") or {}
    attached = dict(attached_names) if isinstance(attached_names, dict) else {n: "?" for n in attached_names}
    report: dict[str, list] = {"created": [], "updated": [], "unchanged": [], "renamed": [], "skipped_inactive": []}
    new_map: dict[str, dict[str, Any]] = {}
    for d in R.definitions():
        name = d["internal_name"]
        if not d["active"]:
            report["skipped_inactive"].append(name)
            continue
        existing = None
        prev = old_map.get(name)
        if prev and prev.get("id") in remote and _owned(remote[prev["id"]], server_url):
            existing = remote[prev["id"]]
        vapi_name = (existing or {}).get("function", {}).get("name") or name
        if not existing:
            existing = owned_by_name.get(name) or owned_by_name.get(R.CONFLICT_PREFIX + name)
            if existing:
                vapi_name = existing["function"]["name"]
        # a non-Tara function with the same name attached to the assistant: never touch it, use a prefixed name
        holder = attached.get(vapi_name)
        if vapi_name == name and holder and (not existing or holder != existing["id"]):
            vapi_name = R.CONFLICT_PREFIX + name
            report["renamed"].append({"tool": name, "as": vapi_name, "reason": "the assistant already has an unrelated tool with this name"})
            existing = owned_by_name.get(vapi_name)
        body = R.vapi_body(d, vapi_name, server_url, secret)
        if existing:
            fn = existing.get("function") or {}
            same = (fn.get("description") == body["function"]["description"] and fn.get("parameters") == body["function"]["parameters"]
                    and (existing.get("server") or {}).get("url") == body["server"]["url"]
                    and (prev or {}).get("secret_fp") == secret_fp and fn.get("name") == vapi_name)
            if same:
                report["unchanged"].append(vapi_name)
                tid = existing["id"]
            else:
                c.update_tool(existing["id"], body)
                report["updated"].append(vapi_name)
                tid = existing["id"]
        else:
            created = c.create_tool(body)
            tid = created.get("id")
            if not tid:
                raise VapiError("Create tool", None, f"Vapi did not return an id for {vapi_name}.")
            report["created"].append(vapi_name)
            remote[tid] = created
        new_map[name] = {"id": tid, "vapi_name": vapi_name, "version": d["version"], "secret_fp": secret_fp}
    steps.ok("Sync tools", f"{len(report['created'])} created, {len(report['updated'])} updated, {len(report['unchanged'])} already up to date"
             + (f"; {len(report['renamed'])} created under a 'tara_' name to avoid clashing with your own tools" if report["renamed"] else ""))
    return new_map, report


def sync(actor: str, _steps: Steps | None = None, _report: dict[str, list] | None = None) -> dict[str, Any]:
    with _lock:
        row = _require(load(fresh=True), assistant=True)
        steps = _steps or Steps()
        report: dict[str, Any] = {}
        with _client(row) as c:
            try:
                remote_list = c.list_tools()
                remote = {t["id"]: t for t in remote_list if t.get("id")}
                a = c.get_assistant(row["assistant_id"])
                steps.ok("Fetch assistant", f"{a.get('name')} ({row['assistant_id']})")
                attached = _attached_functions(c, a, remote)
                tool_map, report = _sync_tools(c, row, attached, steps, remote_list) if _report is None else (row["tool_map"], _report)
                remote = {t["id"]: t for t in c.list_tools() if t.get("id")} if (report.get("created") and _report is None) else remote
                # ---- attach: union of what is there (minus stale Tara-managed ids) and the Tara tools
                model = dict(a.get("model") or {})
                current_ids = list(model.get("toolIds") or [])
                wanted = [v["id"] for v in tool_map.values()]
                stale = [tid for tid in current_ids if tid not in wanted and tid in remote and _owned(remote[tid], row["server_url"])]
                new_ids = [tid for tid in current_ids if tid not in stale] + [tid for tid in wanted if tid not in current_ids]
                patch: dict[str, Any] = {}
                if new_ids != current_ids:
                    model["toolIds"] = new_ids
                    patch["model"] = model
                secret = crypto.decrypt(row["webhook_secret_enc"])
                events_url = row["server_url"] + R.EVENTS_ENDPOINT
                if row.get("attach_events"):
                    srv = a.get("server") or {}
                    if srv.get("url") != events_url or (srv.get("headers") or {}).get("x-vapi-secret") != secret:
                        patch["server"] = {**srv, "url": events_url, "headers": {**(srv.get("headers") or {}), "x-vapi-secret": secret}}
                        if not a.get("serverMessages"):
                            patch["serverMessages"] = ["end-of-call-report", "status-update", "transcript", "tool-calls"]
                if patch:
                    c.update_assistant(row["assistant_id"], patch)
                added = len([t for t in wanted if t not in current_ids])
                steps.ok("Attach tools to assistant", f"{added} attached, {len(stale)} retired Tara tools detached, "
                         f"{len([t for t in current_ids if t not in wanted and t not in stale])} of your other tools left as they were")
                if row.get("attach_events"):
                    steps.ok("Call events", "Assistant sends transcripts and end-of-call reports to " + events_url
                             if "server" in patch else "Call events already go to " + events_url)
                else:
                    steps.skip("Call events", "The assistant's own server URL was left unchanged (existing assistant). Tools work; "
                                              "transcripts and end-of-call reports reach Tara only if you opt in.")
                if (a.get("artifactPlan") or {}).get("recordingEnabled", True) is not False:
                    steps.warn("Call recording", "Vapi records call audio on this assistant (its default). Students may share personal or wellbeing "
                                                 "details on calls, and Tara can't erase recordings stored in Vapi. Consider turning recording off "
                                                 "in Vapi (Assistant › Artifact plan) or using your account's retention settings. Tara did not change this.")
                legacy = [n for n, tid in attached.items() if tid in remote and remote[tid].get("type") in LEGACY_TRANSFER_TYPES]
                legacy += [t.get("type") for t in (model.get("tools") or []) if t.get("type") in LEGACY_TRANSFER_TYPES]
                if legacy:
                    steps.warn("Transfer tools", f"The assistant has call-transfer tools ({', '.join(map(str, legacy))}). Tara does not "
                                                 "transfer calls; remove them in Vapi if they are not intended. They were not changed.")
                # ---- verify against Vapi's own view
                a2 = c.get_assistant(row["assistant_id"])
                ids2 = set((a2.get("model") or {}).get("toolIds") or [])
                missing = [k for k, v in tool_map.items() if v["id"] not in ids2]
                remote2 = {t["id"]: t for t in c.list_tools() if t.get("id")}
                bad_url = [v["vapi_name"] for v in tool_map.values()
                           if (remote2.get(v["id"], {}).get("server") or {}).get("url") != row["server_url"] + R.ENDPOINT]
                bad_schema = [v["vapi_name"] for k, v in tool_map.items()
                              if (remote2.get(v["id"], {}).get("function") or {}).get("parameters") != R.by_internal()[k]["parameters"]]
                if missing or bad_url or bad_schema:
                    steps.fail("Verify in Vapi", "; ".join(filter(None, [
                        f"not attached: {', '.join(missing)}" if missing else "",
                        f"wrong URL: {', '.join(bad_url)}" if bad_url else "",
                        f"schema differs: {', '.join(bad_schema)}" if bad_schema else ""])))
                else:
                    steps.ok("Verify in Vapi", f"All {len(tool_map)} Tara tools are attached, point to {row['server_url']}{R.ENDPOINT} and match the registry.")
                row["assistant_name"] = a2.get("name") or row.get("assistant_name")
            except VapiError as e:
                steps.fail(e.action, e.message)
                row.update({"last_error": e.message, "last_sync_at": _now(), "last_sync_ok": False,
                            "last_sync_report": {"steps": steps.items}})
                _save(row)
                _audit("sync", actor, row, False, e.message)
                raise IntegrationError(502, e.message, steps.items) from e
        row["tool_map"] = tool_map
        _save(row)
        backend_ok = _backend_selftest(row, steps)
        ok = not steps.failed
        row.update({"last_sync_at": _now(), "last_sync_ok": ok, "assistant_status": "ready" if ok else "needs attention",
                    "last_error": None if ok else next(i["detail"] for i in steps.items if i["status"] == "failed"),
                    "last_sync_report": {"steps": steps.items, **{k: v for k, v in report.items()}}})
        _save(row)
        _audit("sync", actor, row, ok, "ok" if ok else row["last_error"] or "")
        return _result(steps, "Sync complete. Tara's tools are attached and the backend answered." if ok and backend_ok
                       else "Sync finished with problems (see steps).", report=report)


# ------------------------------------------------------------------ test connection
def _backend_selftest(row: dict[str, Any], steps: Steps) -> bool:
    """POST a synthetic Vapi tool call to the public backend URL exactly as Vapi would (same URL, same secret)."""
    url = row["server_url"]
    name = (row.get("tool_map") or {}).get(SELFTEST_TOOL, {}).get("vapi_name", SELFTEST_TOOL)
    body = {"message": {"type": "tool-calls", "call": {"id": SELFTEST_PREFIX + uuid.uuid4().hex[:8]},
                        "toolCallList": [{"id": "selftest", "type": "function", "function": {"name": name, "arguments": {}}}]}}
    try:
        with backend_client_factory(url) as h:
            r = h.post(R.ENDPOINT, json=body, headers={"x-vapi-secret": crypto.decrypt(row["webhook_secret_enc"]) or ""})
        if r.status_code == 401:
            steps.fail("Backend receives tool calls", f"{url}{R.ENDPOINT} refused the connection secret (401). Is that URL this deployment?")
            return False
        if r.status_code >= 400:
            steps.fail("Backend receives tool calls", f"{url}{R.ENDPOINT} answered HTTP {r.status_code}.")
            return False
        results = (r.json() or {}).get("results") or []
        if not results or '"ok": false' in str(results[0].get("result", "")).lower().replace("'", '"'):
            steps.fail("Backend receives tool calls", "The backend answered but the test tool did not return a result.")
            return False
        steps.ok("Backend receives tool calls", f"{url}{R.ENDPOINT} accepted the secret and ran {name}.")
        return True
    except httpx.HTTPError as e:
        steps.fail("Backend receives tool calls", f"Could not reach {url} ({type(e).__name__}). A Render free instance can take up to a "
                                                  "minute to wake; try again, and check the URL.")
        return False


def test_connection(actor: str) -> dict[str, Any]:
    with _lock:
        row = _require(load(fresh=True))
        steps = Steps()
        with _client(row) as c:
            try:
                c.check_access()
                steps.ok("Vapi account", "The private key is valid.")
                if row.get("assistant_id"):
                    a = c.get_assistant(row["assistant_id"])
                    steps.ok("Assistant", f"{a.get('name')} ({row['assistant_id']}) exists in this account.")
                    ids = set((a.get("model") or {}).get("toolIds") or [])
                    tmap = row.get("tool_map") or {}
                    missing = [k for k, v in tmap.items() if v["id"] not in ids]
                    if not tmap:
                        steps.fail("Tara tools attached", "No tools have been synced yet. Run Sync Vapi.")
                    elif missing:
                        steps.fail("Tara tools attached", f"{len(missing)} not attached ({', '.join(missing[:5])}). Run Sync Vapi.")
                    else:
                        steps.ok("Tara tools attached", f"{len(tmap)} of {len(tmap)}")
                else:
                    steps.skip("Assistant", "No assistant connected yet.")
            except VapiError as e:
                steps.fail(e.action, e.message)
        _backend_selftest(row, steps)
        ok = not steps.failed
        row.update({"last_test_at": _now(), "last_test_ok": ok,
                    "last_error": None if ok else next(i["detail"] for i in steps.items if i["status"] == "failed")})
        if row.get("assistant_id"):
            row["assistant_status"] = "ready" if ok else "needs attention"
        _save(row)
        _audit("test", actor, row, ok, "ok" if ok else row["last_error"] or "")
        return _result(steps, "Connection test passed." if ok else "Connection test found problems (see steps).")


def history(limit: int = 30) -> list[dict[str, Any]]:
    return store.select(AUDIT, limit=limit)
