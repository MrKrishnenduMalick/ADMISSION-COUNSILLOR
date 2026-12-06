"""Persistence. Supabase (PostgREST over HTTPS) when SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY are set,
otherwise an in-memory store so local development and the tests run with no setup.

Failures are counted and reported by /health instead of being silently hidden.
For assistance requests the caller is told whether the write actually reached the database.

Production never runs on memory silently:
  * APP_ENV=production without Supabase -> UnavailableStore: every write raises StoreUnavailable (the API answers 503) and
    /health returns 503, so a misconfigured deploy fails its health check.
  * Supabase configured but a write fails -> in production nothing is kept in memory; the row comes back with
    "_persisted": False, the error is counted, and /health reports it. (Development keeps the in-memory fallback.)
"""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from typing import Any

import httpx

from app.config import settings

log = logging.getLogger("tara.store")


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _jsonable(row: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(row, default=str))


def _match(row: dict[str, Any], where: dict[str, Any] | None) -> bool:
    for k, v in (where or {}).items():
        if isinstance(v, (list, tuple, set)):
            if row.get(k) not in v:
                return False
        elif row.get(k) != v:
            return False
    return True


class MemoryStore:
    kind = "memory"

    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {}
        self.lock = threading.Lock()
        self.errors = 0
        self.last_error: str | None = None

    # ---- writes
    def insert(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        row = _jsonable({"id": row.get("id") or uuid.uuid4().hex, "created_at": _now(), **row})
        with self.lock:
            self.tables.setdefault(table, []).append(row)
        return row

    def upsert(self, table: str, row: dict[str, Any], key: str = "id") -> dict[str, Any]:
        row = _jsonable(row)
        with self.lock:
            rows = self.tables.setdefault(table, [])
            for i, r in enumerate(rows):
                if r.get(key) == row.get(key):
                    rows[i] = {**r, **row}
                    return rows[i]
            row.setdefault("id", uuid.uuid4().hex)
            row.setdefault("created_at", _now())
            rows.append(row)
            return row

    def update(self, table: str, where: dict[str, Any], values: dict[str, Any]) -> list[dict[str, Any]]:
        values = _jsonable(values)
        out = []
        with self.lock:
            for i, r in enumerate(self.tables.get(table, [])):
                if _match(r, where):
                    self.tables[table][i] = {**r, **values}
                    out.append(self.tables[table][i])
        return out

    def delete(self, table: str, where: dict[str, Any]) -> int:
        """Delete matching rows. `where` must not be empty (no accidental whole-table deletes)."""
        if not where:
            raise ValueError("delete requires a filter")
        with self.lock:
            rows = self.tables.get(table, [])
            keep = [r for r in rows if not _match(r, where)]
            self.tables[table] = keep
            return len(rows) - len(keep)

    # ---- reads
    def select(self, table: str, where: dict[str, Any] | None = None, limit: int = 500, order: str | None = "created_at.desc") -> list[dict[str, Any]]:
        with self.lock:
            rows = [dict(r) for r in self.tables.get(table, []) if _match(r, where)]
        if order:
            col, _, direction = order.partition(".")
            rows.sort(key=lambda r: str(r.get(col) or ""), reverse=direction == "desc")
        return rows[:limit]

    def count(self, table: str, where: dict[str, Any] | None = None) -> int:
        return len(self.select(table, where, limit=10**9, order=None))

    def health(self) -> dict[str, Any]:
        return {"kind": self.kind, "errors": self.errors, "last_error": self.last_error}

    def ping(self) -> bool:
        return True


class StoreUnavailable(RuntimeError):
    pass


class UnavailableStore(MemoryStore):
    """Production without a database: refuse to pretend. Reads return nothing; writes raise."""
    kind = "unavailable"

    def _refuse(self, op: str, table: str) -> None:
        self.errors += 1
        self.last_error = f"{op} {table}: no database configured"
        raise StoreUnavailable("The database is not configured on this server (SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY).")

    def insert(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        self._refuse("insert", table)
        return row

    def upsert(self, table: str, row: dict[str, Any], key: str = "id") -> dict[str, Any]:
        self._refuse("upsert", table)
        return row

    def update(self, table: str, where: dict[str, Any], values: dict[str, Any]) -> list[dict[str, Any]]:
        self._refuse("update", table)
        return []

    def delete(self, table: str, where: dict[str, Any]) -> int:
        self._refuse("delete", table)
        return 0

    def select(self, table: str, where: dict[str, Any] | None = None, limit: int = 500, order: str | None = "created_at.desc") -> list[dict[str, Any]]:
        return []

    def ping(self) -> bool:
        return False


class SupabaseStore(MemoryStore):
    kind = "supabase"

    def __init__(self, url: str, key: str) -> None:
        super().__init__()
        self.base = url.rstrip("/") + "/rest/v1"
        self.client = httpx.Client(timeout=6.0, headers={"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"})

    def _fail(self, op: str, table: str, e: Exception) -> None:
        self.errors += 1
        self.last_error = f"{op} {table}: {str(e)[:160]}"
        log.error("supabase %s %s failed: %s", op, table, str(e)[:300])

    def _ok(self, r: httpx.Response) -> Any:
        if r.status_code >= 300:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
        return r.json() if r.content else None

    @staticmethod
    def _filters(where: dict[str, Any] | None) -> dict[str, Any]:
        params: dict[str, Any] = {}
        for k, v in (where or {}).items():
            if isinstance(v, (list, tuple, set)):
                params[k] = "in.(" + ",".join(str(x) for x in v) + ")"
            elif v is None:
                params[k] = "is.null"
            else:
                params[k] = f"eq.{v}"
        return params

    def insert(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        row = _jsonable(row)
        try:
            out = self._ok(self.client.post(f"{self.base}/{table}", json=row, headers={"Prefer": "return=representation"}))
            return out[0] if out else row
        except Exception as e:  # noqa: BLE001
            self._fail("insert", table, e)
            if settings.production:
                return {**row, "_persisted": False}          # never keep production data only in memory
            return {**super().insert(table, row), "_persisted": False}

    def upsert(self, table: str, row: dict[str, Any], key: str = "id") -> dict[str, Any]:
        row = _jsonable(row)
        try:
            out = self._ok(self.client.post(f"{self.base}/{table}?on_conflict={key}", json=row,
                                            headers={"Prefer": "resolution=merge-duplicates,return=representation"}))
            return out[0] if out else row
        except Exception as e:  # noqa: BLE001
            self._fail("upsert", table, e)
            if settings.production:
                return {**row, "_persisted": False}          # never keep production data only in memory
            return {**super().upsert(table, row, key), "_persisted": False}

    def update(self, table: str, where: dict[str, Any], values: dict[str, Any]) -> list[dict[str, Any]]:
        try:
            return self._ok(self.client.patch(f"{self.base}/{table}", params=self._filters(where), json=_jsonable(values),
                                              headers={"Prefer": "return=representation"})) or []
        except Exception as e:  # noqa: BLE001
            self._fail("update", table, e)
            return []

    def delete(self, table: str, where: dict[str, Any]) -> int:
        if not where:
            raise ValueError("delete requires a filter")
        try:
            return len(self._ok(self.client.delete(f"{self.base}/{table}", params=self._filters(where), headers={"Prefer": "return=representation"})) or [])
        except Exception as e:  # noqa: BLE001
            self._fail("delete", table, e)
            return 0

    def select(self, table: str, where: dict[str, Any] | None = None, limit: int = 500, order: str | None = "created_at.desc") -> list[dict[str, Any]]:
        params: dict[str, Any] = {"select": "*", "limit": limit, **self._filters(where)}
        if order:
            params["order"] = order
        try:
            return self._ok(self.client.get(f"{self.base}/{table}", params=params)) or []
        except Exception as e:  # noqa: BLE001
            self._fail("select", table, e)
            return []

    def count(self, table: str, where: dict[str, Any] | None = None) -> int:
        try:
            r = self.client.head(f"{self.base}/{table}", params={"select": "id", **self._filters(where)}, headers={"Prefer": "count=exact"})
            if r.status_code >= 300:
                raise RuntimeError(f"HTTP {r.status_code}")
            return int(r.headers.get("content-range", "*/0").split("/")[-1])
        except Exception as e:  # noqa: BLE001
            self._fail("count", table, e)
            return 0

    def ping(self) -> bool:
        try:
            return self.client.get(f"{self.base}/courses", params={"select": "id", "limit": 1}).status_code < 300
        except Exception:  # noqa: BLE001
            return False


def make_store() -> MemoryStore:
    if settings.supabase_url and settings.supabase_key:
        log.info("Using Supabase store")
        return SupabaseStore(settings.supabase_url, settings.supabase_key)
    if settings.production:
        log.error("APP_ENV=production but Supabase is not configured: refusing writes (no silent in-memory storage)")
        return UnavailableStore()
    log.info("Using in-memory store (set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY to persist)")
    return MemoryStore()


store = make_store()
