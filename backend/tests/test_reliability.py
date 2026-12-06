"""Reliability: production never silently uses memory; health is honest; public rate limits; request stages and notification retry."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap

import httpx
from fastapi.testclient import TestClient

from app.config import settings
from app.engine import assistance
from app.engine.memory import Session
from app.main import app
from app.security import issue_token
from app.store import StoreUnavailable, SupabaseStore, UnavailableStore

client = TestClient(app)
STAFF = {"Authorization": "Bearer " + issue_token("Reliability Tester")["token"]}
BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _run_production(code: str) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("SUPABASE", "VAPI_", "DASHBOARD", "SESSION_SECRET", "ADMIN"))}
    env.update(APP_ENV="production", VAPI_WEBHOOK_SECRET="x" * 20, DASHBOARD_PASSWORD="p" * 12, SESSION_SECRET="s" * 40, ADMIN_PASSWORD="a" * 12,
               INTEGRATION_ENCRYPTION_KEY="")
    out = subprocess.run([sys.executable, "-c", textwrap.dedent(code)], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-2000:]
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_production_without_database_fails_closed():
    res = _run_production("""
        import json
        from fastapi.testclient import TestClient
        from app.main import app
        from app.store import store
        c = TestClient(app)
        h = c.get("/health"); live = c.get("/live"); start = c.post("/api/sessions", json={})
        print(json.dumps({"kind": store.kind, "health": h.status_code, "status": h.json()["status"], "live": live.status_code,
                          "start": start.status_code, "error": start.json().get("error", "")}))
    """)
    assert res["kind"] == "unavailable" and res["health"] == 503 and res["status"] == "unavailable" and res["live"] == 200
    assert res["start"] == 503 and "database" in res["error"]


def test_unavailable_store_refuses_writes():
    st = UnavailableStore()
    for call in (lambda: st.insert("t", {"a": 1}), lambda: st.upsert("t", {"id": 1}), lambda: st.update("t", {"id": 1}, {"a": 2})):
        try:
            call()
            raise AssertionError("write was accepted")
        except StoreUnavailable:
            pass
    assert st.select("t") == [] and st.errors == 3


def test_supabase_failure_in_production_is_not_kept_in_memory(monkeypatch):
    st = SupabaseStore("http://127.0.0.1:9", "key")
    monkeypatch.setattr(settings, "app_env", "production")
    out = st.insert("assistance_requests", {"id": "r1", "x": 1})
    assert out["_persisted"] is False and "assistance_requests" not in st.tables and st.errors == 1
    monkeypatch.setattr(settings, "app_env", "development")
    out = st.insert("assistance_requests", {"id": "r2", "x": 1})
    assert out["_persisted"] is False and len(st.tables["assistance_requests"]) == 1     # dev keeps the local fallback


def test_health_and_live_in_development():
    h = client.get("/health")
    assert h.status_code == 200 and h.json()["store"] == "memory" and "store_reachable" in h.json()
    assert client.get("/live").json() == {"status": "alive"}


def test_public_endpoints_are_rate_limited():
    ip = {"X-Forwarded-For": "203.0.113.77"}
    codes = [client.post("/api/sessions", json={}, headers=ip).status_code for _ in range(22)]
    assert codes[:20] == [200] * 20 and codes[-1] == 429
    assert client.post("/api/sessions", json={}, headers={"X-Forwarded-For": "203.0.113.78"}).status_code == 200   # per IP


def _request(monkeypatch, webhook_ok: bool | None) -> str:
    calls = []

    def fake_post(url, **kw):
        calls.append(url)
        return httpx.Response(200 if webhook_ok else 500, request=httpx.Request("POST", url))
    monkeypatch.setattr(settings, "notify_webhook_url", "https://hooks.example.com/x" if webhook_ok is not None else None)
    monkeypatch.setattr(assistance.httpx, "post", fake_post)
    s = Session()
    import random
    phone = "98" + "".join(random.choice("0123456789") for _ in range(8))
    res = assistance.create_request(s, name="Stage Test", phone=phone, reason_code="callback_request", summary="test", preferred_time=None)
    assert res["ok"]
    return res["reference"]


def test_stages_reflect_only_what_happened(monkeypatch):
    ref = _request(monkeypatch, None)
    view = client.get(f"/api/dashboard/requests/{ref}", headers=STAFF).json()["request"]
    assert view["stage"] == "recorded" and view["stage_label"] == "Recorded"
    client.patch(f"/api/dashboard/requests/{ref}", headers=STAFF, json={"assigned_to": "Asha"})
    assert client.get(f"/api/dashboard/requests/{ref}", headers=STAFF).json()["request"]["stage"] == "staff_assigned"
    client.patch(f"/api/dashboard/requests/{ref}", headers=STAFF, json={"callback_scheduled_at": "2026-12-06T10:30+05:30"})
    assert client.get(f"/api/dashboard/requests/{ref}", headers=STAFF).json()["request"]["stage"] == "callback_scheduled"
    client.patch(f"/api/dashboard/requests/{ref}", headers=STAFF, json={"status": "in_progress"})
    client.patch(f"/api/dashboard/requests/{ref}", headers=STAFF, json={"status": "resolved"})
    assert client.get(f"/api/dashboard/requests/{ref}", headers=STAFF).json()["request"]["stage"] == "resolved"


def test_failed_notification_is_pending_and_can_be_retried(monkeypatch):
    ref = _request(monkeypatch, False)
    view = client.get(f"/api/dashboard/requests/{ref}", headers=STAFF).json()["request"]
    assert view["notification_status"] == "failed" and view["stage"] == "notification_pending" and view["notification_error"] == "HTTP 500"
    r = client.post(f"/api/dashboard/requests/{ref}/notify", headers=STAFF)
    assert r.status_code == 200 and r.json()["ok"] is False and "failed again" in r.json()["error"]
    monkeypatch.setattr(assistance.httpx, "post", lambda url, **kw: httpx.Response(204, request=httpx.Request("POST", url)))
    r = client.post(f"/api/dashboard/requests/{ref}/notify", headers=STAFF)
    assert r.json()["ok"] is True and r.json()["request"]["stage"] == "notification_delivered"
    assert client.post(f"/api/dashboard/requests/{ref}/notify", headers=STAFF).status_code == 409     # already delivered
    events = client.get(f"/api/dashboard/requests/{ref}", headers=STAFF).json()["events"]
    assert [e["event_type"] for e in events if e["event_type"].startswith("notification_")][-1] == "notification_delivered"


def test_retry_without_channel_is_refused(monkeypatch):
    ref = _request(monkeypatch, None)
    assert client.post(f"/api/dashboard/requests/{ref}/notify", headers=STAFF).status_code == 409


def test_vapi_client_times_out_cleanly(monkeypatch):
    from app.integrations.vapi_api import VapiClient, VapiError

    def boom(request):
        raise httpx.ReadTimeout("slow", request=request)
    c = VapiClient("k", http=httpx.Client(base_url="https://vapi.test", transport=httpx.MockTransport(boom)))
    try:
        c.check_access()
        raise AssertionError("no error")
    except VapiError as e:
        assert "did not respond in time" in e.message and "k" not in e.message.split()
