"""A small in-process imitation of the Vapi REST API (assistants + tools), used to test the Integration Manager.

It models what matters for the workflows: several accounts keyed by private key, 401 for unknown keys, 404 for an
assistant in a different account, PATCH merging top-level fields, and a log of every request so tests can prove that
nothing was deleted and that an existing assistant's settings were not rewritten.

It is NOT Vapi: passing these tests shows Tara's logic is right against the documented API shapes, not that a live
account works. Run standalone for browser tests:  python -m tests.fake_vapi --port 8900
"""

from __future__ import annotations

import copy
import uuid
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Request


class FakeVapi:
    def __init__(self, accounts: dict[str, str] | None = None):
        # private key -> account name
        self.accounts = accounts or {"priv-key-account-A-0001": "A", "priv-key-account-B-0002": "B"}
        self.data: dict[str, dict[str, dict[str, Any]]] = {a: {"assistants": {}, "tools": {}} for a in self.accounts.values()}
        self.log: list[tuple[str, str, str, Any]] = []     # (account, method, path, body)
        self.app = self._build()

    # helpers for tests
    def account(self, name: str) -> dict[str, dict[str, Any]]:
        return self.data[name]

    def add_assistant(self, account: str, **fields: Any) -> dict[str, Any]:
        aid = fields.pop("id", None) or str(uuid.uuid4())
        a = {"id": aid, "name": "Existing", "model": {"provider": "openai", "model": "gpt-4o", "toolIds": [],
             "messages": [{"role": "system", "content": "My own prompt"}]}, "voice": {"provider": "vapi", "voiceId": "Elliot"}, **fields}
        self.data[account]["assistants"][aid] = a
        return a

    def add_tool(self, account: str, name: str, description: str = "someone else's tool", url: str = "https://other.example.com/hook",
                 type_: str = "function") -> dict[str, Any]:
        tid = str(uuid.uuid4())
        t = {"id": tid, "type": type_, "function": {"name": name, "description": description, "parameters": {"type": "object", "properties": {}}},
             "server": {"url": url}}
        self.data[account]["tools"][tid] = t
        return t

    def calls(self, method: str | None = None, account: str | None = None) -> list[tuple[str, str, str, Any]]:
        return [c for c in self.log if (method is None or c[1] == method) and (account is None or c[0] == account)]

    def _build(self) -> FastAPI:
        app = FastAPI()

        def acct(authorization: str | None) -> str:
            key = (authorization or "").removeprefix("Bearer ").strip()
            if key not in self.accounts:
                raise HTTPException(401, "Invalid Key. Hot tip, you may be using the private key instead of the public key, or vice versa.")
            return self.accounts[key]

        async def record(request: Request, a: str) -> Any:
            body = await request.json() if (await request.body()) else None
            self.log.append((a, request.method, request.url.path, copy.deepcopy(body)))
            return body

        @app.get("/assistant")
        async def list_assistants(request: Request, authorization: str | None = Header(default=None)):
            a = acct(authorization); await record(request, a)
            return list(self.data[a]["assistants"].values())

        @app.get("/assistant/{aid}")
        async def get_assistant(aid: str, request: Request, authorization: str | None = Header(default=None)):
            a = acct(authorization); await record(request, a)
            if aid not in self.data[a]["assistants"]:
                raise HTTPException(404, "Couldn't Get Assistant. Assistant Not Found")
            return self.data[a]["assistants"][aid]

        @app.post("/assistant", status_code=201)
        async def create_assistant(request: Request, authorization: str | None = Header(default=None)):
            a = acct(authorization); body = await record(request, a)
            for tid in (body.get("model") or {}).get("toolIds", []):
                if tid not in self.data[a]["tools"]:
                    raise HTTPException(400, f"tool {tid} not found")
            aid = str(uuid.uuid4())
            self.data[a]["assistants"][aid] = {**body, "id": aid}
            return self.data[a]["assistants"][aid]

        @app.patch("/assistant/{aid}")
        async def update_assistant(aid: str, request: Request, authorization: str | None = Header(default=None)):
            a = acct(authorization); body = await record(request, a)
            if aid not in self.data[a]["assistants"]:
                raise HTTPException(404, "Assistant Not Found")
            for tid in (body.get("model") or {}).get("toolIds", []):
                if tid not in self.data[a]["tools"]:
                    raise HTTPException(400, f"tool {tid} not found")
            self.data[a]["assistants"][aid].update(body)
            return self.data[a]["assistants"][aid]

        @app.delete("/assistant/{aid}")
        async def delete_assistant(aid: str, request: Request, authorization: str | None = Header(default=None)):
            a = acct(authorization); await record(request, a)
            return self.data[a]["assistants"].pop(aid, {})

        @app.get("/tool")
        async def list_tools(request: Request, authorization: str | None = Header(default=None)):
            a = acct(authorization); await record(request, a)
            return list(self.data[a]["tools"].values())

        @app.post("/tool", status_code=201)
        async def create_tool(request: Request, authorization: str | None = Header(default=None)):
            a = acct(authorization); body = await record(request, a)
            tid = str(uuid.uuid4())
            self.data[a]["tools"][tid] = {**body, "id": tid}
            return self.data[a]["tools"][tid]

        @app.patch("/tool/{tid}")
        async def update_tool(tid: str, request: Request, authorization: str | None = Header(default=None)):
            a = acct(authorization); body = await record(request, a)
            if tid not in self.data[a]["tools"]:
                raise HTTPException(404, "Tool Not Found")
            if "type" in body:
                raise HTTPException(400, "property type should not exist")
            self.data[a]["tools"][tid].update(body)
            return self.data[a]["tools"][tid]

        @app.delete("/tool/{tid}")
        async def delete_tool(tid: str, request: Request, authorization: str | None = Header(default=None)):
            a = acct(authorization); await record(request, a)
            return self.data[a]["tools"].pop(tid, {})

        return app


if __name__ == "__main__":
    import argparse

    import uvicorn
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8900)
    args = ap.parse_args()
    fake = FakeVapi()
    own = fake.add_tool("B", "get_fee_details", description="An unrelated tool the owner made")
    a = fake.add_assistant("B", id="0b0b0b0b-0000-4000-8000-00000000000b", name="My existing assistant")
    a["model"]["toolIds"].append(own["id"])
    print("Fake Vapi keys:", ", ".join(fake.accounts))
    uvicorn.run(fake.app, host="127.0.0.1", port=args.port, log_level="warning")
