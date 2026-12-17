"""Cross-tenant attack test against a REAL Supabase TEST project, through its REST API.

Before running, apply in that project's SQL editor, in order:
    db/schema.sql
    db/migrations/2026-12_platform_records.sql
    db/migrations/2026-12_tenant_rls.sql
Then set these in your own terminal (never commit them or paste them into a chat):
    SATRA_TEST_SUPABASE_URL, SATRA_TEST_SERVICE_KEY, SATRA_TEST_ANON_KEY, SATRA_TEST_JWT_SECRET
    SATRA_TEST_CONFIRM=this-is-a-test-project
and run:  python -m tests.supabase_isolation

It registers two throwaway organisations, attacks one with the other's token and with the public key alone, prints
PASS / FAIL with the HTTP status of every attempt, and deletes only the rows it created. No secret is printed.
"""
import base64
import json
import os
import sys
import uuid

import requests

from src import accounts
from src.records import SupabaseRecords

NAMES = ("SATRA_TEST_SUPABASE_URL", "SATRA_TEST_SERVICE_KEY", "SATRA_TEST_ANON_KEY", "SATRA_TEST_JWT_SECRET")
OTHER_TABLES = ("field_observations", "data_sources", "crops", "crop_growth_stages", "diseases", "pests", "disease_images", "users", "farms", "zones")
FAIL = []


def check(ok: bool, msg: str) -> None:
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok:
        FAIL.append(msg)


def main() -> int:
    if any(not os.environ.get(n) for n in NAMES) or os.environ.get("SATRA_TEST_CONFIRM") != "this-is-a-test-project":
        print("BLOCKED: set " + ", ".join(NAMES) + " and SATRA_TEST_CONFIRM=this-is-a-test-project (a TEST project only).")
        return 2
    url, service, anon, secret = (os.environ[n] for n in NAMES)
    db = SupabaseRecords(url, service, anon, secret)
    rest = url.rstrip("/") + "/rest/v1/"
    run = uuid.uuid4().hex[:6]
    users, workspaces = [], []
    try:
        for k in ("a", "b"):
            u = accounts.register(db, org_name=f"Isolation test {k} {run}", username=f"iso-{k}-{run}", name=k, password=uuid.uuid4().hex)
            users.append(u)
            workspaces.append(u["ws"])
            db.put(u["ws"], "site", {"id": "probe", "name": f"secret-of-{k}"})
        a, b = workspaces
        token_a = db._auth(a)
        public = {"apikey": anon, "Authorization": f"Bearer {anon}"}

        def call(method, headers, table="satra_records", **kw):
            return requests.request(method, rest + table, timeout=20,
                                    headers={"Content-Type": "application/json", "Prefer": "return=representation", **headers}, **kw)

        def nothing(r) -> bool:  # refused outright, or a success that touched no row
            return r.status_code in (401, 403, 404) or (r.ok and r.json() == [])

        r = call("GET", token_a, params={"select": "ws"})
        check(r.ok and r.json() and {x["ws"] for x in r.json()} == {a}, f"A reads its own rows and only those (HTTP {r.status_code})")
        for label, headers in (("A's token", token_a), ("public key alone", public)):
            row = {"id": "intruder", "ws": b, "kind": "site", "payload": {}}
            for verb, kw in (("GET", {"params": {"ws": f"eq.{b}"}}), ("POST", {"json": row}),
                             ("PATCH", {"params": {"ws": f"eq.{b}"}, "json": {"kind": "stolen"}}),
                             ("DELETE", {"params": {"ws": f"eq.{b}"}})):
                r = call(verb, headers, **kw)
                check(nothing(r), f"{label}: {verb} on organisation B rejected (HTTP {r.status_code})")
        r = call("PATCH", token_a, params={"ws": f"eq.{a}"}, json={"ws": b})
        check(nothing(r), f"A cannot move its row into B by changing the organisation id (HTTP {r.status_code})")
        head, body, sig = token_a["Authorization"].removeprefix("Bearer ").split(".")
        claims = json.loads(base64.urlsafe_b64decode(body + "=="))
        forged = base64.urlsafe_b64encode(json.dumps({**claims, "ws": b}).encode()).rstrip(b"=").decode()
        r = call("GET", {"apikey": anon, "Authorization": f"Bearer {head}.{forged}.{sig}"}, params={"select": "ws"})
        check(r.status_code in (401, 403), f"an edited token is refused (HTTP {r.status_code})")
        r = call("GET", token_a, params={"ws": "eq._accounts"})
        check(nothing(r), f"A cannot read accounts or password hashes (HTTP {r.status_code})")
        for t in OTHER_TABLES:
            r = call("GET", public, table=t, params={"limit": "1"})
            check(nothing(r), f"public key: nothing readable in {t} (HTTP {r.status_code})")
        check(db.get(b, "probe")["name"] == "secret-of-b", "organisation B's record is unchanged")
    finally:
        h = {"apikey": service, "Authorization": f"Bearer {service}"}
        for ws in workspaces:
            requests.delete(rest + "satra_records", headers=h, params={"ws": f"eq.{ws}"}, timeout=20)
        ids = [f"user-{u['username']}" for u in users] + [f"org-{u['org']}" for u in users]
        for i in ids:
            requests.delete(rest + "satra_records", headers=h, params={"ws": f"eq.{accounts.WS}", "id": f"eq.{i}"}, timeout=20)
    print("\nALL PASS" if not FAIL else f"\n{len(FAIL)} FAILURE(S)")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
