"""Minimal Vapi REST client (https://api.vapi.ai) used by the Integration Manager and scripts/setup_vapi.py.

The private API key is sent only as the bearer credential to Vapi; it never appears in errors, logs or responses.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.config import settings

TIMEOUT = httpx.Timeout(20.0, connect=10.0)


class VapiError(Exception):
    def __init__(self, action: str, status: int | None, message: str):
        self.action, self.status, self.message = action, status, message
        super().__init__(f"{action}: {message}")

    def public(self) -> dict[str, Any]:
        return {"action": self.action, "status": self.status, "message": self.message}


def _explain(status: int, body: str) -> str:
    if status == 401:
        return "Vapi rejected the private API key (401). Check that you pasted the PRIVATE key from the Vapi dashboard."
    if status == 403:
        return "The key is valid but lacks permission for this operation (403)."
    if status == 404:
        return "Not found in this Vapi account (404)."
    if status == 429:
        return "Vapi rate limit reached (429). Wait a minute and try again."
    if status >= 500:
        return f"Vapi had a server error ({status}). Try again shortly."
    return f"Vapi returned HTTP {status}: {body[:300]}"


class VapiClient:
    def __init__(self, private_key: str, base_url: str | None = None, http: httpx.Client | None = None):
        """`http` lets tests pass a pre-built client (e.g. a TestClient for a fake Vapi); it must already carry the key."""
        self._client = http or httpx.Client(base_url=(base_url or settings.vapi_api_base).rstrip("/"), timeout=TIMEOUT,
                                            headers={"Authorization": f"Bearer {private_key}"})

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "VapiClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _req(self, action: str, method: str, path: str, **kw: Any) -> Any:
        try:
            r = self._client.request(method, path, **kw)
        except httpx.TimeoutException as e:
            raise VapiError(action, None, "Vapi did not respond in time. Check your network and try again.") from e
        except httpx.HTTPError as e:
            raise VapiError(action, None, f"Could not reach Vapi ({type(e).__name__}).") from e
        if r.status_code >= 400:
            raise VapiError(action, r.status_code, _explain(r.status_code, r.text))
        return r.json() if r.content else {}

    # ---- account
    def check_access(self) -> dict[str, bool]:
        """A valid private key can list assistants and tools. Returns which permissions worked (raises on auth failure)."""
        self._req("Validate key (assistants)", "GET", "/assistant", params={"limit": 1})
        self._req("Validate key (tools)", "GET", "/tool", params={"limit": 1})
        return {"assistants": True, "tools": True}

    # ---- assistants
    def get_assistant(self, assistant_id: str) -> dict[str, Any]:
        return self._req("Fetch assistant", "GET", f"/assistant/{assistant_id}")

    def create_assistant(self, body: dict[str, Any]) -> dict[str, Any]:
        return self._req("Create assistant", "POST", "/assistant", json=body)

    def update_assistant(self, assistant_id: str, body: dict[str, Any]) -> dict[str, Any]:
        return self._req("Update assistant", "PATCH", f"/assistant/{assistant_id}", json=body)

    # ---- tools
    def list_tools(self) -> list[dict[str, Any]]:
        out = self._req("List tools", "GET", "/tool", params={"limit": 1000})
        return out if isinstance(out, list) else out.get("results", [])

    def create_tool(self, body: dict[str, Any]) -> dict[str, Any]:
        return self._req("Create tool", "POST", "/tool", json=body)

    def update_tool(self, tool_id: str, body: dict[str, Any]) -> dict[str, Any]:
        return self._req("Update tool", "PATCH", f"/tool/{tool_id}", json={k: v for k, v in body.items() if k != "type"})
