"""Central registry of the Tara tools that Vapi may call.

Built from the backend's own tool implementations (app/tools/registry.py), so every entry has a working handler.
Each definition carries what Vapi needs plus the metadata used for safe synchronisation:

    internal_name   name of the backend handler
    vapi_name       function name created in Vapi (normally the same; "tara_<name>" if the account already has an
                    unrelated tool with that name — see vapi_manager)
    description     what the assistant's model sees
    parameters      JSON schema of the arguments
    endpoint        FastAPI path that executes it (POST /api/vapi/tools, Vapi's tool-calls format)
    method          HTTP method
    required        required parameters
    auth            how Vapi authenticates to the endpoint
    version         content hash of name + description + schema; changes whenever the definition changes
    active          whether Sync attaches it

Ownership: every tool Tara creates in Vapi carries OWNERSHIP_MARKER at the end of its description and points at this
backend's endpoint. Sync only ever updates tools that carry the marker.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from app.tools.registry import SCHEMAS, TOOLS, VAPI_TOOLS

ENDPOINT = "/api/vapi/tools"
EVENTS_ENDPOINT = "/api/vapi/events"
OWNERSHIP_MARKER = "[Tara-managed tool"
CONFLICT_PREFIX = "tara_"
INACTIVE: set[str] = set()          # internal names switched off without removing code (none at present)


def _version(schema: dict[str, Any]) -> str:
    return hashlib.sha1(json.dumps(schema, sort_keys=True).encode()).hexdigest()[:10]


def definitions() -> list[dict[str, Any]]:
    out = []
    for name in VAPI_TOOLS:
        if name not in TOOLS:          # defensive: never advertise a tool without a handler
            continue
        schema = SCHEMAS[name]
        out.append({
            "internal_name": name, "vapi_name": name, "description": schema["description"],
            "parameters": schema["parameters"], "endpoint": ENDPOINT, "method": "POST",
            "required": list(schema["parameters"].get("required", [])),
            "auth": "x-vapi-secret header (per-connection secret)", "version": _version(schema),
            "active": name not in INACTIVE,
        })
    return out


def by_internal() -> dict[str, dict[str, Any]]:
    return {d["internal_name"]: d for d in definitions()}


def internal_name_for(vapi_name: str | None) -> str | None:
    """Map a function name received from Vapi back to the backend handler (handles conflict-prefixed names)."""
    if not vapi_name:
        return None
    if vapi_name in VAPI_TOOLS:
        return vapi_name
    if vapi_name.startswith(CONFLICT_PREFIX) and vapi_name[len(CONFLICT_PREFIX):] in VAPI_TOOLS:
        return vapi_name[len(CONFLICT_PREFIX):]
    return None


def marked_description(d: dict[str, Any]) -> str:
    return f"{d['description']} {OWNERSHIP_MARKER} v{d['version']}]"


def vapi_body(d: dict[str, Any], vapi_name: str, server_url: str, secret: str | None) -> dict[str, Any]:
    """Tool body in Vapi's 'function' tool format."""
    server: dict[str, Any] = {"url": server_url.rstrip("/") + d["endpoint"], "timeoutSeconds": 20}
    if secret:
        server["headers"] = {"x-vapi-secret": secret}
    return {"type": "function", "async": False,
            "function": {"name": vapi_name, "description": marked_description(d), "parameters": d["parameters"]},
            "server": server, "messages": [{"type": "request-start", "blocking": False, "content": ""}]}


def is_tara_managed(tool: dict[str, Any]) -> bool:
    return OWNERSHIP_MARKER in str((tool.get("function") or {}).get("description", ""))


def public_view() -> list[dict[str, Any]]:
    return [{k: v for k, v in d.items() if k != "parameters"} | {"parameter_names": sorted(d["parameters"].get("properties", {}))}
            for d in definitions()]
