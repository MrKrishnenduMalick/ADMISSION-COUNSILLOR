"""Vapi Integration Manager against a FAKE Vapi API (tests/fake_vapi.py). No live Vapi credentials are used.

Covers workflow A (create a new assistant), workflow B (connect an existing assistant without changing its settings),
idempotent sync, name conflicts, account replacement A -> B, disconnect, roles, encryption and secret hygiene.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.integrations import crypto
from app.integrations import tool_registry as R
from app.integrations import vapi_manager as M
from app.integrations.vapi_api import VapiClient
from app.main import app
from app.security import issue_token
from app.store import store
from tests.fake_vapi import FakeVapi

KEY_A, KEY_B = "priv-key-account-A-0001", "priv-key-account-B-0002"
PUB_A, PUB_B = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
SERVER = "https://tara-api.test"
N_TOOLS = len([d for d in R.definitions() if d["active"]])
client = TestClient(app)


@pytest.fixture(autouse=True)
def env(monkeypatch):
    fake = FakeVapi()
    monkeypatch.setattr(settings, "admin_password", "admin-password-456")
    monkeypatch.setattr(M, "client_factory", lambda key: VapiClient(key, http=TestClient(
        fake.app, base_url="http://vapi.test", headers={"Authorization": f"Bearer {key}"})))
    monkeypatch.setattr(M, "backend_client_factory", lambda base: TestClient(app, base_url=base))
    for t in (M.TABLE, M.AUDIT):
        store.tables.pop(t, None)
    M._cache.update(row=None, at=0.0)
    yield fake
    for t in (M.TABLE, M.AUDIT):
        store.tables.pop(t, None)
    M._cache.update(row=None, at=0.0)


def H(role: str = "admin") -> dict[str, str]:
    return {"Authorization": "Bearer " + issue_token(f"{role} user", role)["token"]}


def call(path: str, body: dict | None = None, role: str = "admin"):
    return client.post(f"/api/admin/integrations/vapi{path}", json=body or {}, headers=H(role))


def connect(key=KEY_A, pub=PUB_A):
    return call("/connect", {"public_key": pub, "private_key": key, "server_url": SERVER})


def assert_secret_free(resp_json, *secrets):
    text = json.dumps(resp_json)
    for s in secrets:
        assert s and s not in text


def current_secret() -> str:
    return crypto.decrypt(M.load(fresh=True)["webhook_secret_enc"])


def tool_call(name: str, secret: str, call_id: str = "call-x"):
    return client.post("/api/vapi/tools", headers={"x-vapi-secret": secret}, json={"message": {
        "type": "tool-calls", "call": {"id": call_id},
        "toolCallList": [{"id": "1", "type": "function", "function": {"name": name, "arguments": {"course": "B.Tech CSE"}}}]}})


# ------------------------------------------------------------------ connect
def test_invalid_private_key_is_rejected_and_nothing_saved(env):
    r = call("/connect", {"public_key": PUB_A, "private_key": "wrong-key-123", "server_url": SERVER})
    assert r.status_code == 400 and "private" in r.json()["detail"].lower()
    assert [s["status"] for s in r.json()["steps"]][-1] == "failed"
    assert M.load(fresh=True) is None and r.json()["status"]["connected"] is False


def test_public_key_format_and_key_mixup_are_caught(env):
    assert call("/connect", {"public_key": "not-a-uuid", "private_key": KEY_A, "server_url": SERVER}).status_code == 422
    assert call("/connect", {"public_key": KEY_A, "private_key": KEY_A, "server_url": SERVER}).status_code == 422
    assert call("/connect", {"public_key": PUB_A, "private_key": KEY_A, "server_url": "ftp://x"}).status_code == 422


def test_connect_encrypts_key_and_never_returns_it(env):
    r = connect()
    assert r.status_code == 200 and r.json()["ok"]
    row = store.tables[M.TABLE][0]
    assert KEY_A not in json.dumps(row) and crypto.decrypt(row["private_key_enc"]) == KEY_A
    st = client.get("/api/admin/integrations/vapi", headers=H()).json()
    assert st["status"]["connected"] and st["status"]["private_key_hint"] == "…0001"
    assert_secret_free(r.json(), KEY_A, current_secret())
    assert_secret_free(st, KEY_A, current_secret())
    assert {"step": "Save connection", "status": "done"}.items() <= {**r.json()["steps"][-1]}.items()


# ------------------------------------------------------------------ workflow A
def test_workflow_a_create_new_assistant(env):
    connect()
    r = call("/assistant/create")
    body = r.json()
    assert r.status_code == 200 and body["ok"], body
    acct = env.account("A")
    assert len(acct["assistants"]) == 1 and len(acct["tools"]) == N_TOOLS
    a = next(iter(acct["assistants"].values()))
    assert body["status"]["assistant_id"] == a["id"] and body["status"]["assistant_mode"] == "created"
    assert set(a["model"]["toolIds"]) == set(acct["tools"])
    assert a["server"]["url"] == SERVER + "/api/vapi/events" and a["server"]["headers"]["x-vapi-secret"] == current_secret()
    assert a["artifactPlan"]["recordingEnabled"] is False
    assert not any(s["step"] == "Call recording" for s in body["steps"])
    assert all(R.is_tara_managed(t) and t["server"]["url"] == SERVER + "/api/vapi/tools" for t in acct["tools"].values())
    assert body["status"]["assistant_status"] == "ready" and body["status"]["last_sync_ok"] is True
    assert any(s["step"] == "Backend receives tool calls" and s["status"] == "done" for s in body["steps"])
    assert_secret_free(body, KEY_A, current_secret())
    # tools created in Vapi are callable on the backend with the connection secret
    out = tool_call("get_fee_details", current_secret())
    assert out.status_code == 200 and "not available" not in out.text and "error" not in out.json()["results"][0]["result"][:40]


def test_sync_is_idempotent(env):
    connect(); call("/assistant/create")
    before = len(env.log)
    r = call("/sync")
    assert r.json()["ok"] and r.json()["report"]["created"] == [] and r.json()["report"]["updated"] == []
    new = env.log[before:]
    assert not [c for c in new if c[1] in ("POST", "PATCH", "DELETE")]
    assert len(env.account("A")["tools"]) == N_TOOLS and len(env.account("A")["assistants"]) == 1


def test_sync_updates_only_changed_tara_tools(env, monkeypatch):
    connect(); call("/assistant/create")
    defs = R.definitions()
    defs[0] = {**defs[0], "description": defs[0]["description"] + " (revised)", "version": "changed01"}
    monkeypatch.setattr(R, "definitions", lambda: defs)
    monkeypatch.setattr(R, "by_internal", lambda: {d["internal_name"]: d for d in defs})
    r = call("/sync")
    assert r.json()["ok"] and r.json()["report"]["updated"] == [defs[0]["internal_name"]] and r.json()["report"]["created"] == []


def test_retired_tara_tool_is_detached_not_deleted_and_foreign_tools_untouched(env, monkeypatch):
    connect(); call("/assistant/create")
    a = next(iter(env.account("A")["assistants"].values()))
    mine = env.add_tool("A", "my_crm_lookup")
    a["model"]["toolIds"].append(mine["id"])
    defs = R.definitions()[1:]          # first registry tool retired
    monkeypatch.setattr(R, "definitions", lambda: defs)
    monkeypatch.setattr(R, "by_internal", lambda: {d["internal_name"]: d for d in defs})
    r = call("/sync")
    assert r.json()["ok"], r.json()
    ids = a["model"]["toolIds"]
    assert mine["id"] in ids and len(ids) == N_TOOLS            # N-1 Tara tools + the owner's own tool
    assert len(env.account("A")["tools"]) == N_TOOLS + 1          # nothing deleted
    assert not env.calls("DELETE")
    assert env.account("A")["tools"][mine["id"]]["function"]["description"] == "someone else's tool"


# ------------------------------------------------------------------ workflow B
def test_workflow_b_existing_assistant_keeps_its_settings(env):
    own = env.add_tool("B", "get_fee_details", description="Owner's own fee tool")
    other = env.add_tool("B", "book_meeting")
    a = env.add_assistant("B", name="Front desk", model={"provider": "anthropic", "model": "some-model", "temperature": 0.7,
                          "toolIds": [own["id"], other["id"]], "messages": [{"role": "system", "content": "Owner prompt"}]},
                          voice={"provider": "cartesia", "voiceId": "v1"}, transcriber={"provider": "deepgram", "language": "en"},
                          firstMessage="Hi from the owner", server={"url": "https://owner.example.com/events"})
    original = json.loads(json.dumps(a))
    connect(KEY_B, PUB_B)
    r = call("/assistant/connect", {"assistant_id": a["id"]})
    body = r.json()
    assert r.status_code == 200 and body["ok"], body
    now = env.account("B")["assistants"][a["id"]]
    for k in ("name", "voice", "transcriber", "firstMessage", "server"):
        assert now[k] == original[k], k
    assert {k: v for k, v in now["model"].items() if k != "toolIds"} == {k: v for k, v in original["model"].items() if k != "toolIds"}
    assert now["model"]["toolIds"][:2] == [own["id"], other["id"]] and len(now["model"]["toolIds"]) == 2 + N_TOOLS
    # the owner's tool is untouched; Tara's version was created under a prefixed name
    assert env.account("B")["tools"][own["id"]]["function"] == original_tool_fn(own)
    assert {"tool": "get_fee_details", "as": "tara_get_fee_details", "reason": "the assistant already has an unrelated tool with this name"} in body["report"]["renamed"]
    assert not [c for c in env.calls("PATCH") if c[2] in (f"/tool/{own['id']}", f"/tool/{other['id']}")]
    patches = [c for c in env.calls("PATCH") if c[2] == f"/assistant/{a['id']}"]
    assert len(patches) == 1 and set(patches[0][3]) == {"model"}        # only the tool list changed
    assert any(s["step"] == "Call events" and s["status"] == "skipped" for s in body["steps"])
    assert any(s["step"] == "Call recording" and s["status"] == "warning" for s in body["steps"])   # warned, not changed
    assert "artifactPlan" not in now
    # Vapi calls the prefixed name; the backend maps it to the real handler
    out = tool_call("tara_get_fee_details", current_secret())
    assert out.status_code == 200 and "not available" not in out.text


def original_tool_fn(t):
    return {"name": t["function"]["name"], "description": t["function"]["description"], "parameters": {"type": "object", "properties": {}}}


def test_workflow_b_sync_twice_adds_nothing(env):
    a = env.add_assistant("B")
    connect(KEY_B, PUB_B); call("/assistant/connect", {"assistant_id": a["id"]})
    n_tools = len(env.account("B")["tools"])
    r = call("/sync")
    assert r.json()["ok"] and len(env.account("B")["tools"]) == n_tools
    assert len(env.account("B")["assistants"][a["id"]]["model"]["toolIds"]) == N_TOOLS


def test_workflow_b_opt_in_events_sets_server_url_only(env):
    a = env.add_assistant("B")
    connect(KEY_B, PUB_B)
    r = call("/assistant/connect", {"assistant_id": a["id"], "attach_events": True})
    now = env.account("B")["assistants"][a["id"]]
    assert r.json()["ok"] and now["server"]["url"] == SERVER + "/api/vapi/events"
    assert now["model"]["provider"] == "openai" and now["model"]["model"] == "gpt-4o" and now["voice"]["voiceId"] == "Elliot"


def test_assistant_from_another_account_is_refused(env):
    a_in_b = env.add_assistant("B")
    connect(KEY_A, PUB_A)
    r = call("/assistant/connect", {"assistant_id": a_in_b["id"]})
    assert r.status_code == 404 and "this account" in r.json()["detail"]
    assert M.load(fresh=True)["assistant_id"] is None and not env.calls("POST", "A")


def test_switching_linked_assistant_needs_confirmation(env):
    connect(); call("/assistant/create")
    other = env.add_assistant("A")
    assert call("/assistant/connect", {"assistant_id": other["id"]}).status_code == 409
    assert call("/assistant/create").status_code == 409
    r = call("/assistant/connect", {"assistant_id": other["id"], "confirm_replace_link": True})
    assert r.json()["ok"] and r.json()["status"]["assistant_id"] == other["id"]
    assert len(env.account("A")["tools"]) == N_TOOLS          # tools reused, not duplicated


# ------------------------------------------------------------------ replacement A -> B
def test_replace_account_a_with_b(env):
    connect(); call("/assistant/create")
    a_assistant = next(iter(env.account("A")["assistants"]))
    old_secret = current_secret()
    # history exists before the switch
    sid = client.post("/api/sessions", json={}).json()["session_id"]
    client.post(f"/api/sessions/{sid}/messages", json={"text": "What is the BTech CSE fee?"}).raise_for_status()
    convs_before = store.count("conversations")
    assert tool_call("get_fee_details", old_secret).status_code == 200

    assert call("/connect", {"public_key": PUB_B, "private_key": KEY_B, "server_url": SERVER}).status_code == 409
    assert call("/replace", {"public_key": PUB_B, "private_key": KEY_B}).status_code == 400            # no confirmation
    bad = call("/replace", {"confirm": True, "public_key": PUB_B, "private_key": "nope-not-a-key"})
    assert bad.status_code == 400 and M.load(fresh=True)["key_fingerprint"] == crypto.fingerprint(KEY_A)   # A still connected

    r = call("/replace", {"confirm": True, "public_key": PUB_B, "private_key": KEY_B})
    body = r.json()
    assert r.status_code == 200 and body["ok"], body
    st = body["status"]
    assert st["account_fingerprint"] == crypto.fingerprint(KEY_B) and st["assistant_id"] is None and st["tools"]["mapped"] == 0
    assert st["last_sync_at"] is None
    # A is inactive: its secret no longer works; nothing was deleted in A
    assert tool_call("get_fee_details", old_secret).status_code == 401
    assert a_assistant in env.account("A")["assistants"] and len(env.account("A")["tools"]) == N_TOOLS
    assert not env.calls("DELETE")
    assert old_secret != current_secret()
    # history preserved
    assert store.count("conversations") == convs_before and any(c.get("session_id") == sid or c.get("id") == sid for c in store.select("conversations"))
    # B can now be set up
    r2 = call("/assistant/create")
    assert r2.json()["ok"] and len(env.account("B")["assistants"]) == 1
    assert client.get("/api/public/config").json()["voice"]["public_key"] == PUB_B
    assert_secret_free(body, KEY_A, KEY_B, old_secret, current_secret())
    actions = [h["action"] for h in client.get("/api/admin/integrations/vapi", headers=H()).json()["history"]]
    assert "replace" in actions and "disconnect" in actions


def test_disconnect_needs_confirmation_and_keeps_remote(env):
    connect(); call("/assistant/create")
    assert call("/disconnect", {}).status_code == 400
    r = call("/disconnect", {"confirm": True})
    assert r.json()["ok"] and r.json()["status"]["connected"] is False
    assert len(env.account("A")["assistants"]) == 1 and not env.calls("DELETE")
    assert call("/sync").status_code == 409


# ------------------------------------------------------------------ failures are reported honestly
def test_unreachable_backend_fails_sync(env, monkeypatch):
    import httpx

    def down(base):
        raise httpx.ConnectError("down")
    connect(); call("/assistant/create")
    monkeypatch.setattr(M, "backend_client_factory", down)
    r = call("/sync")
    assert r.json()["ok"] is False and "complete" not in r.json()["message"].lower()
    assert r.json()["status"]["assistant_status"] == "needs attention"
    t = call("/test")
    assert t.json()["ok"] is False


def test_vapi_error_during_create_saves_no_assistant(env, monkeypatch):
    connect()
    orig = VapiClient.create_assistant

    def boom(self, body):
        from app.integrations.vapi_api import VapiError
        raise VapiError("Create assistant", 500, "Vapi had a server error (500). Try again shortly.")
    monkeypatch.setattr(VapiClient, "create_assistant", boom)
    r = call("/assistant/create")
    assert r.status_code == 502 and r.json()["ok"] is False
    assert r.json()["status"]["assistant_id"] is None
    assert r.json()["steps"][-1]["status"] == "failed"
    monkeypatch.setattr(VapiClient, "create_assistant", orig)
    r2 = call("/assistant/create")            # retry reuses the tools created on the first attempt
    assert r2.json()["ok"] and len(env.account("A")["tools"]) == N_TOOLS


def test_test_connection_reports_missing_tools(env):
    connect(); call("/assistant/create")
    a = next(iter(env.account("A")["assistants"].values()))
    a["model"]["toolIds"] = a["model"]["toolIds"][:3]
    r = call("/test")
    assert r.json()["ok"] is False and any("not attached" in s["detail"] for s in r.json()["steps"])
    assert call("/sync").json()["ok"] and call("/test").json()["ok"]


# ------------------------------------------------------------------ access control
def test_only_admin_can_manage(env, monkeypatch):
    assert client.get("/api/admin/integrations/vapi").status_code == 401
    assert client.get("/api/admin/integrations/vapi", headers=H("staff")).status_code == 403
    assert client.get("/api/admin/integrations/vapi", headers=H("admin")).status_code == 200
    monkeypatch.setattr(settings, "admin_password", None)
    monkeypatch.setattr(settings, "app_env", "production")
    assert client.get("/api/admin/integrations/vapi", headers=H("admin")).status_code == 503


def test_admin_password_login_gives_admin_role(env):
    r = client.post("/api/admin/login", json={"staff_name": "Registrar", "password": "admin-password-456"})
    assert r.status_code == 200 and r.json()["role"] == "admin"
    me = client.get("/api/admin/me", headers={"Authorization": "Bearer " + r.json()["token"]}).json()
    assert me["role"] == "admin" and me["can_manage_integration"] is True


def test_registry_entries_are_complete(env):
    tools = call("/registry").json() if False else client.get("/api/admin/integrations/vapi/registry", headers=H()).json()["tools"]
    assert len(tools) == N_TOOLS
    for t in tools:
        assert {"internal_name", "vapi_name", "description", "endpoint", "method", "required", "auth", "version", "active"} <= set(t)
        assert t["endpoint"] == "/api/vapi/tools" and t["method"] == "POST"


def test_unknown_or_unrelated_tool_names_are_not_executed(env):
    connect(); call("/assistant/create")
    r = tool_call("book_meeting", current_secret())
    assert "not available" in r.text
