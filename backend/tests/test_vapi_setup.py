"""Exercises scripts/setup_vapi.py against a MOCKED Vapi API (no credentials are available in CI).
Proves: tools are generated from the registry, exactly one assistant is created/updated, no transfer/handoff/squad
is created, and --verify catches a legacy transfer tool. It does not prove live calls work."""

import importlib.util
import json
import pathlib
import sys

import httpx

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "setup_vapi.py"


def load():
    spec = importlib.util.spec_from_file_location("setup_vapi", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeVapi:
    def __init__(self):
        self.tools, self.assistants, self.calls = {}, {}, []
        self.tools["old1"] = {"id": "old1", "type": "function", "function": {"name": "transfer_to_core_admissions_agent", "parameters": {}}, "server": {}}

    def handler(self, req: httpx.Request):
        path, method = req.url.path, req.method
        self.calls.append((method, path))
        body = json.loads(req.content or b"{}")
        if path == "/tool" and method == "GET":
            return httpx.Response(200, json=list(self.tools.values()))
        if path == "/tool" and method == "POST":
            tid = f"t{len(self.tools)}"
            self.tools[tid] = {**body, "id": tid}
            return httpx.Response(201, json=self.tools[tid])
        if path.startswith("/tool/") and method == "PATCH":
            tid = path.split("/")[-1]
            self.tools[tid].update(body)
            return httpx.Response(200, json=self.tools[tid])
        if path.startswith("/tool/") and method == "DELETE":
            self.tools.pop(path.split("/")[-1], None)
            return httpx.Response(200, json={})
        if path == "/assistant" and method == "GET":
            return httpx.Response(200, json=list(self.assistants.values()))
        if path == "/assistant" and method == "POST":
            aid = f"a{len(self.assistants) + 1}"
            self.assistants[aid] = {**body, "id": aid}
            return httpx.Response(201, json=self.assistants[aid])
        if path.startswith("/assistant/") and method == "PATCH":
            aid = path.split("/")[-1]
            self.assistants[aid].update(body)
            return httpx.Response(200, json=self.assistants[aid])
        if path.startswith("/assistant/") and method == "GET":
            aid = path.split("/")[-1]
            return httpx.Response(200, json=self.assistants[aid]) if aid in self.assistants else httpx.Response(404)
        if path.startswith("/squad"):
            raise AssertionError("a squad must never be created")
        return httpx.Response(404)


def run(mod, fake, monkeypatch, *args):
    real_client = httpx.Client
    monkeypatch.setattr(mod.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(fake.handler), base_url=kw.get("base_url"), headers=kw.get("headers")))
    monkeypatch.setenv("VAPI_PRIVATE_KEY", "test-key")
    monkeypatch.setenv("VAPI_WEBHOOK_SECRET", "s3cret")
    monkeypatch.setattr(sys, "argv", ["setup_vapi.py", "--server-url", "https://api.example.test", *args])
    try:
        mod.main()
        return 0
    except SystemExit as e:
        return e.code or 0


def test_sync_creates_one_assistant_without_transfers(monkeypatch):
    mod, fake = load(), FakeVapi()
    assert run(mod, fake, monkeypatch) == 0
    assert len(fake.assistants) == 1
    a = next(iter(fake.assistants.values()))
    assert a["server"]["url"] == "https://api.example.test/api/vapi/events" and a["model"]["tools"] == []
    attached = {fake.tools[i]["function"]["name"] for i in a["model"]["toolIds"]}
    from app.tools.registry import VAPI_TOOLS
    assert attached == set(VAPI_TOOLS) and "transfer_to_core_admissions_agent" not in attached
    assert all(fake.tools[i]["server"]["headers"]["x-vapi-secret"] == "s3cret" for i in a["model"]["toolIds"])
    # second run updates in place: still one assistant, no duplicate tools
    n_tools = len(fake.tools)
    assert run(mod, fake, monkeypatch) == 0
    assert len(fake.assistants) == 1 and len(fake.tools) == n_tools
    assert run(mod, fake, monkeypatch, "--verify") == 0


def test_verify_flags_attached_legacy_transfer_tool(monkeypatch):
    mod, fake = load(), FakeVapi()
    run(mod, fake, monkeypatch)
    a = next(iter(fake.assistants.values()))
    a["model"]["toolIds"].append("old1")
    assert run(mod, fake, monkeypatch, "--verify") == 1


def test_prune_legacy_is_opt_in(monkeypatch):
    mod, fake = load(), FakeVapi()
    run(mod, fake, monkeypatch)
    assert "old1" in fake.tools
    run(mod, fake, monkeypatch, "--prune-legacy")
    assert "old1" not in fake.tools
