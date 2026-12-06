"""Synchronise the single Vapi assistant (Tara) and its tools from the backend tool registry — command-line fallback.

PREFERRED: use the admin dashboard (Dashboard > Vapi), which stores the account securely, creates or connects the
assistant, syncs tools idempotently and verifies the backend. This script remains for automation and for deployments
configured purely through environment variables (VAPI_PUBLIC_KEY / VAPI_ASSISTANT_ID / VAPI_WEBHOOK_SECRET). It uses the
same tool definitions and assistant defaults as the dashboard (app/integrations/).

The registry (app/tools/registry.py) is the single source of truth: only tools marked vapi=True are attached.
There is no squad, no second assistant, and no transfer/handoff tool.

Run from backend/ (PowerShell shown; use `export` on macOS/Linux):

    $env:VAPI_PRIVATE_KEY="..."; $env:VAPI_WEBHOOK_SECRET="<same as Render>"
    python scripts/setup_vapi.py --server-url https://adamas-counsellor-api.onrender.com --dry-run   # write vapi/*.json only
    python scripts/setup_vapi.py --server-url https://adamas-counsellor-api.onrender.com --diff      # compare with your Vapi org
    python scripts/setup_vapi.py --server-url https://adamas-counsellor-api.onrender.com             # create/update tools + Tara
    python scripts/setup_vapi.py --server-url https://adamas-counsellor-api.onrender.com --verify    # check the live assistant
    python scripts/setup_vapi.py --server-url ... --prune-legacy   # ALSO delete old transfer/handoff tools from the org (opt-in)

A successful sync is not proof that live calls work: after syncing, place a test call and confirm that tool calls
appear in the dashboard's conversation view (tool logs).
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys

import httpx

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.integrations import tool_registry as R  # noqa: E402
from app.integrations import vapi_defaults as D  # noqa: E402
from app.prompts import PRIMARY_PROMPT  # noqa: E402,F401
from app.tools.registry import SCHEMAS, VAPI_TOOLS  # noqa: E402

API = "https://api.vapi.ai"
OUT = pathlib.Path(__file__).resolve().parents[2] / "vapi"
ASSISTANT_NAME = D.ASSISTANT_NAME
VOICE_PROVIDER, VOICE_ID = D.VOICE["provider"], D.VOICE["voiceId"]
MODEL = D.MODEL   # Vapi-hosted; no backend LLM key is used
LEGACY_TOOLS = {"transfer_to_core_admissions_agent", "save_transfer_event", "get_handoff_context", "create_specialist_case",
                "handoff_to_core_admissions_specialist", "evaluate_escalation", "analyze_message"}
FIRST_MESSAGE = D.FIRST_MESSAGE
SENSITIVE = ("secret", "token", "api_key", "apikey", "authorization", "password", "credential")


def redact_payload(value: object) -> object:
    if isinstance(value, dict):
        return {k: ("<REDACTED>" if any(p in str(k).casefold() for p in SENSITIVE) else redact_payload(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_payload(v) for v in value]
    return value


def check_response(response: httpx.Response, action: str, request_payload: dict | None = None) -> None:
    if response.is_error:
        print("\n" + "=" * 65 + "\nVAPI REQUEST FAILED\nACTION:", action, "\nHTTP STATUS:", response.status_code, "\nURL:", response.request.url)
        print("VAPI RESPONSE BODY:\n" + (response.text or "<empty response body>"))
        if request_payload is not None:
            print("REQUEST PAYLOAD (secrets redacted):\n" + json.dumps(redact_payload(request_payload), indent=2))
        print("=" * 65)
        raise SystemExit(f"Error: Vapi rejected '{action}' with HTTP {response.status_code}.")


def function_tool(name: str, server_url: str, secret: str | None) -> dict:
    return R.vapi_body(R.by_internal()[name], name, server_url, secret)


def assistant_payload(tool_ids: list[str], server_url: str, secret: str | None) -> dict:
    return D.assistant_payload(tool_ids, server_url, secret)


def write_definitions(tool_bodies: dict[str, dict], server_url: str, secret: str | None) -> None:
    OUT.mkdir(exist_ok=True)
    for stale in ("squad.json", "specialist_assistant.json"):
        (OUT / stale).unlink(missing_ok=True)
    (OUT / "tools.json").write_text(json.dumps(redact_payload(list(tool_bodies.values())), indent=2), encoding="utf-8")
    (OUT / "assistant.json").write_text(json.dumps(redact_payload(assistant_payload([f"<id of {n}>" for n in tool_bodies], server_url, secret)), indent=2), encoding="utf-8")
    (OUT / "primary_assistant.json").unlink(missing_ok=True)


def fetch_tools(client: httpx.Client) -> dict[str, dict]:
    r = client.get("/tool", params={"limit": 1000})
    check_response(r, "Fetch existing tools")
    return {t.get("function", {}).get("name"): t for t in r.json() if t.get("function", {}).get("name")}


def find_assistant(client: httpx.Client) -> dict | None:
    wanted = os.getenv("VAPI_ASSISTANT_ID") or os.getenv("VAPI_PRIMARY_ASSISTANT_ID")
    if wanted:
        r = client.get(f"/assistant/{wanted}")
        if r.status_code == 200:
            return r.json()
    r = client.get("/assistant", params={"limit": 1000})
    check_response(r, "Fetch existing assistants")
    return next((a for a in r.json() if a.get("name") == ASSISTANT_NAME), None)


def verify(client: httpx.Client, server_url: str) -> int:
    """Read the live configuration and report problems. Returns the number of problems found."""
    problems: list[str] = []
    a = find_assistant(client)
    if not a:
        print("No Tara assistant found."); return 1
    print("Assistant:", a.get("name"), a.get("id"))
    if (a.get("server") or {}).get("url") != f"{server_url}/api/vapi/events":
        problems.append(f"assistant server URL is {(a.get('server') or {}).get('url')!r}, expected {server_url}/api/vapi/events")
    model = a.get("model") or {}
    inline = model.get("tools") or []
    if any(t.get("type") in ("transferCall", "handoff") for t in inline):
        problems.append("assistant has an inline transfer/handoff tool")
    by_id = {t["id"]: t for t in fetch_tools(client).values()}
    attached = [by_id.get(tid) for tid in model.get("toolIds", [])]
    names = {t["function"]["name"] for t in attached if t}
    if any(t and t.get("type") in ("transferCall", "handoff") for t in attached):
        problems.append("a transfer/handoff tool is attached")
    if names & LEGACY_TOOLS:
        problems.append(f"legacy tools attached: {sorted(names & LEGACY_TOOLS)}")
    missing = set(VAPI_TOOLS) - names
    if missing:
        problems.append(f"registry tools not attached: {sorted(missing)}")
    for t in attached:
        if t and (t.get("server") or {}).get("url") != f"{server_url}/api/vapi/tools":
            problems.append(f"tool {t['function']['name']} points to {(t.get('server') or {}).get('url')}")
        if t and t["function"]["name"] in SCHEMAS and t["function"].get("parameters") != SCHEMAS[t["function"]["name"]]["parameters"]:
            problems.append(f"tool {t['function']['name']} schema differs from the registry (run sync)")
    voice = a.get("voice") or {}
    print("Voice:", voice.get("provider"), voice.get("voiceId"), "| Model:", model.get("provider"), model.get("model"), "| Tools attached:", len(names))
    for p in problems:
        print("PROBLEM:", p)
    print("VERIFY:", "OK" if not problems else f"{len(problems)} problem(s)")
    return len(problems)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--server-url", required=True, help="Public FastAPI base URL")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--diff", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--prune-legacy", action="store_true", help="Delete legacy transfer/handoff tools from the Vapi org")
    args = ap.parse_args()
    server_url = args.server_url.rstrip("/")
    secret = os.getenv("VAPI_WEBHOOK_SECRET")
    key = os.getenv("VAPI_PRIVATE_KEY")
    names = sorted(VAPI_TOOLS)
    bodies = {n: function_tool(n, server_url, secret) for n in names}
    write_definitions(bodies, server_url, secret)
    print(f"Registry tools for Tara: {len(names)}. Definitions written to {OUT}")
    if args.dry_run or not key:
        if not key:
            print("VAPI_PRIVATE_KEY is not set — no Vapi API calls were made.")
        return
    with httpx.Client(base_url=API, headers={"Authorization": f"Bearer {key}"}, timeout=30) as client:
        if args.verify:
            raise SystemExit(1 if verify(client, server_url) else 0)
        existing = fetch_tools(client)
        if args.diff:
            for n in names:
                cur = existing.get(n)
                state = "new" if not cur else ("same" if cur.get("function", {}).get("parameters") == SCHEMAS[n]["parameters"] and cur.get("function", {}).get("description") == SCHEMAS[n]["description"] else "changed")
                print(f"{state:8} {n}")
            for n in sorted(set(existing) & LEGACY_TOOLS):
                print(f"legacy   {n} (exists in org; will not be attached)")
            return
        ids: dict[str, str] = {}
        for n, body in bodies.items():
            if n in existing:
                r = client.patch(f"/tool/{existing[n]['id']}", json={k: v for k, v in body.items() if k != "type"})
                check_response(r, f"Update tool {n}")
            else:
                r = client.post("/tool", json=body)
                check_response(r, f"Create tool {n}")
            ids[n] = r.json()["id"]
            print(f"OK: {n} -> {ids[n]}")
        payload = assistant_payload([ids[n] for n in names], server_url, secret)
        a = find_assistant(client)
        if a:
            r = client.patch(f"/assistant/{a['id']}", json=payload)
            check_response(r, "Update Tara assistant", payload)
        else:
            r = client.post("/assistant", json=payload)
            check_response(r, "Create Tara assistant", payload)
        aid = r.json()["id"]
        if args.prune_legacy:
            for n in sorted(set(existing) & LEGACY_TOOLS):
                rr = client.delete(f"/tool/{existing[n]['id']}")
                print(("Deleted legacy tool " if rr.status_code < 300 else "Could not delete ") + n)
        print("\n" + "=" * 65 + f"\nTARA SYNCHRONISED\nAssistant: {ASSISTANT_NAME}\nAssistant ID: {aid}\nTools attached: {len(ids)}")
        print(f"\nSet on Render: VAPI_ASSISTANT_ID={aid}\nNo squad, second assistant or transfer tool was created.\n" + "=" * 65)
        verify(client, server_url)


if __name__ == "__main__":
    main()
