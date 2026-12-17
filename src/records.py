"""Persistent store for operational records (sites, alerts, tasks, inspections, trials ...).

One additive table, `satra_records(id, ws, kind, payload, created_at, updated_at)`, on SQLite or Supabase. `ws` is the
workspace (organisation or demo workspace); every query is limited to one workspace. Existing tables and the earlier
inspection log (src/storage.py) are not touched. On Streamlit Community Cloud the SQLite file is lost on restart;
configure [supabase] and run db/migrations/2026-12_platform_records.sql for permanent storage.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path

import requests

from .storage import LOCAL_DIR

KINDS = ("site", "alert", "task", "inspection", "photo", "trial", "measure", "event", "org", "user", "observation", "job")
PAGE = 1000


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


class Conflict(Exception):
    """The record already exists, or somebody else changed it since it was read."""


class IsolationNotConfigured(RuntimeError):
    """The database could only be reached with the key that ignores row-level security."""


def _stamp(kind: str, rec: dict) -> dict:
    if kind not in KINDS:
        raise ValueError(f"unknown record kind {kind}")
    t = now()
    return {**rec, "id": rec.get("id") or uuid.uuid4().hex[:12], "created_at": rec.get("created_at") or t, "updated_at": t,
            "rev": int(rec.get("rev") or 0) + 1}


class SQLiteRecords:
    permanent = False

    def __init__(self, folder: Path | str | None = None):
        folder = Path(folder or LOCAL_DIR)
        folder.mkdir(parents=True, exist_ok=True)
        self.db = folder / "ray.db"  # same file as the earlier inspection log; new table only
        with closing(self._con()) as c, c:
            c.execute("CREATE TABLE IF NOT EXISTS satra_records (id TEXT, ws TEXT, kind TEXT, payload TEXT, created_at TEXT, "
                      "updated_at TEXT, PRIMARY KEY (ws, id))")
            c.execute("CREATE INDEX IF NOT EXISTS idx_satra_records ON satra_records(ws, kind, created_at)")

    def _con(self):
        return sqlite3.connect(self.db, timeout=10)

    def put(self, ws: str, kind: str, rec: dict) -> dict:
        rec = _stamp(kind, rec)
        with closing(self._con()) as c, c:
            c.execute("INSERT INTO satra_records VALUES (?,?,?,?,?,?) ON CONFLICT(ws, id) DO UPDATE SET payload=excluded.payload, "
                      "updated_at=excluded.updated_at",
                      (rec["id"], ws, kind, json.dumps(rec, ensure_ascii=False), rec["created_at"], rec["updated_at"]))
        return rec

    def insert(self, ws: str, kind: str, rec: dict) -> dict:
        """Create only: an existing id is never overwritten."""
        rec = _stamp(kind, rec)
        try:
            with closing(self._con()) as c, c:
                c.execute("INSERT INTO satra_records VALUES (?,?,?,?,?,?)",
                          (rec["id"], ws, kind, json.dumps(rec, ensure_ascii=False), rec["created_at"], rec["updated_at"]))
        except sqlite3.IntegrityError as exc:
            raise Conflict(rec["id"]) from exc
        return rec

    def update(self, ws: str, kind: str, rec: dict) -> dict:
        """Write only if the stored revision is still the one `rec` was read with."""
        seen, rec = rec.get("rev"), _stamp(kind, rec)
        with closing(self._con()) as c, c:
            n = c.execute("UPDATE satra_records SET payload=?, updated_at=? WHERE ws=? AND id=? AND json_extract(payload, '$.rev') IS ?",
                          (json.dumps(rec, ensure_ascii=False), rec["updated_at"], ws, rec["id"], seen)).rowcount
        if n != 1:
            raise Conflict(rec["id"])
        return rec

    def list(self, ws: str, kind: str) -> list[dict]:
        with closing(self._con()) as c:
            rows = c.execute("SELECT payload FROM satra_records WHERE ws=? AND kind=? ORDER BY created_at DESC, rowid DESC", (ws, kind))
            return [json.loads(r[0]) for r in rows]

    def get(self, ws: str, rid: str) -> dict | None:
        with closing(self._con()) as c:
            r = c.execute("SELECT payload FROM satra_records WHERE ws=? AND id=?", (ws, rid)).fetchone()
            return json.loads(r[0]) if r else None


class SupabaseRecords:
    permanent = True

    def __init__(self, url: str, service_key: str, anon_key: str | None = None, jwt_secret: str | None = None):
        self.anon_key, self.jwt_secret = anon_key, jwt_secret
        self.url = url.rstrip("/") + "/rest/v1/satra_records"
        self.h = {"apikey": service_key, "Authorization": f"Bearer {service_key}", "Content-Type": "application/json"}

    def _auth(self, ws: str) -> dict:
        """Organisation data goes ONLY through a one-workspace token, so the database itself refuses other tenants
        (db/migrations/2026-12_tenant_rls.sql). Only the accounts and demonstration workspaces use the server key,
        which bypasses row-level security. Without the token secrets organisation data is refused, never served."""
        if not ws.startswith("org-"):
            return self.h
        if not (self.jwt_secret and self.anon_key):
            raise IsolationNotConfigured("set [supabase] anon_key and jwt_secret to store organisation data")
        enc = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()  # noqa: E731
        now_s = int(time.time())
        body = ".".join(enc(json.dumps(x, separators=(",", ":")).encode()) for x in
                        ({"alg": "HS256", "typ": "JWT"}, {"role": "satra_app", "ws": ws, "iat": now_s, "exp": now_s + 120}))
        token = body + "." + enc(hmac.new(self.jwt_secret.encode(), body.encode(), hashlib.sha256).digest())
        return {**self.h, "apikey": self.anon_key, "Authorization": f"Bearer {token}"}

    def _call(self, method: str, ws: str, headers: dict | None = None, **kw):
        r = requests.request(method, self.url, timeout=20, headers={**self._auth(ws), **(headers or {})}, **kw)
        r.raise_for_status()
        return r.json() if r.content else []

    def put(self, ws: str, kind: str, rec: dict) -> dict:
        rec = _stamp(kind, rec)
        self._call("POST", ws, headers={"Prefer": "resolution=merge-duplicates"}, params={"on_conflict": "ws,id"},
                   json={"id": rec["id"], "ws": ws, "kind": kind, "payload": rec, "created_at": rec["created_at"],
                         "updated_at": rec["updated_at"]})
        return rec

    def insert(self, ws: str, kind: str, rec: dict) -> dict:
        rec = _stamp(kind, rec)
        try:
            self._call("POST", ws, json={"id": rec["id"], "ws": ws, "kind": kind, "payload": rec, "created_at": rec["created_at"],
                                     "updated_at": rec["updated_at"]})
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 409:
                raise Conflict(rec["id"]) from exc
            raise
        return rec

    def update(self, ws: str, kind: str, rec: dict) -> dict:
        seen, rec = rec.get("rev"), _stamp(kind, rec)
        changed = self._call("PATCH", ws, headers={"Prefer": "return=representation"},
                             params={"ws": f"eq.{ws}", "id": f"eq.{rec['id']}", "payload->>rev": "is.null" if seen is None else f"eq.{seen}"},
                             json={"payload": rec, "updated_at": rec["updated_at"]})
        if not changed:
            raise Conflict(rec["id"])
        return rec

    def list(self, ws: str, kind: str) -> list[dict]:
        out: list[dict] = []
        while True:  # the REST API returns at most 1000 rows per request
            page = self._call("GET", ws, params={"select": "payload", "ws": f"eq.{ws}", "kind": f"eq.{kind}",
                                             "order": "created_at.desc,id", "limit": PAGE, "offset": len(out)})
            out += [r["payload"] for r in page]
            if len(page) < PAGE:
                return out

    def get(self, ws: str, rid: str) -> dict | None:
        r = self._call("GET", ws, params={"select": "payload", "ws": f"eq.{ws}", "id": f"eq.{rid}"})
        return r[0]["payload"] if r else None


def table_missing(exc: Exception) -> bool:
    """True when the database answered that satra_records does not exist (the migration has not been run)."""
    return isinstance(exc, requests.HTTPError) and exc.response is not None and exc.response.status_code == 404


def make_records(supabase_cfg: dict | None):
    sb = supabase_cfg or {}
    if sb.get("url") and sb.get("service_key"):
        return SupabaseRecords(sb["url"], sb["service_key"], sb.get("anon_key"), sb.get("jwt_secret"))
    return SQLiteRecords()
