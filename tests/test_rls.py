"""Tenant isolation enforced by PostgreSQL itself (row-level security), on a real temporary server.

Needs the optional packages pixeltable-pgserver and psycopg; skipped without them. Claims are set the way Supabase's
API layer sets them. This does not exercise a live Supabase project.
"""
import json
import pathlib

import pytest

pgserver = pytest.importorskip("pixeltable_pgserver")
psycopg = pytest.importorskip("psycopg")

MIGRATIONS = pathlib.Path(__file__).resolve().parents[1] / "db" / "migrations"


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    server = pgserver.get_server(tmp_path_factory.mktemp("pg"), cleanup_mode="stop")
    with psycopg.connect(server.get_uri(), autocommit=True) as c:
        for name in ("2026-12_platform_records.sql", "2026-12_tenant_rls.sql", "2026-12_tenant_rls.sql"):  # re-runnable
            c.execute((MIGRATIONS / name).read_text(encoding="utf-8"))
        for ws, rid in (("org-a", "1"), ("org-b", "1"), ("_accounts", "user-x")):
            c.execute("insert into satra_records (id, ws, kind, payload) values (%s, %s, 'event', '{}')", (rid, ws))
    yield server
    server.cleanup()


def tenant(db, ws):
    c = psycopg.connect(db.get_uri(), autocommit=True)
    c.execute("set role satra_app")
    if ws is not None:
        c.execute("select set_config('request.jwt.claims', %s, false)", (json.dumps({"ws": ws}),))
    return c


def test_a_tenant_reads_only_its_own_rows(db):
    with tenant(db, "org-a") as c:
        assert c.execute("select ws from satra_records").fetchall() == [("org-a",)]
        assert c.execute("select count(*) from satra_records where ws in ('org-b', '_accounts')").fetchone() == (0,)


def test_a_tenant_cannot_write_into_or_change_another(db):
    with tenant(db, "org-a") as c:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("insert into satra_records (id, ws, kind, payload) values ('2', 'org-b', 'event', '{}')")
        assert c.execute("update satra_records set kind = 'x' where ws = 'org-b'").rowcount == 0
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("update satra_records set ws = 'org-b' where ws = 'org-a'")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("delete from satra_records")


@pytest.mark.parametrize("ws", [None, "", "_accounts"])
def test_no_token_or_a_non_tenant_workspace_sees_nothing(db, ws):
    with tenant(db, ws) as c:
        assert c.execute("select count(*) from satra_records").fetchone() == (0,)
