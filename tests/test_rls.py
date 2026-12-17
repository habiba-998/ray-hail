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
        # Supabase gives its public API roles every privilege on new tables; reproduce that, so the test means something
        c.execute("create role anon nologin; create role authenticated nologin")
        c.execute("grant usage on schema public to anon, authenticated")
        c.execute("alter default privileges in schema public grant all on tables to anon, authenticated")
        # this embedded server ships no pgcrypto; gen_random_uuid() is built in since PostgreSQL 13
        schema = (MIGRATIONS.parent / "schema.sql").read_text(encoding="utf-8")
        c.execute(schema.replace('create extension if not exists "pgcrypto";', ""))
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


@pytest.mark.parametrize("role", ["anon", "authenticated"])
def test_the_public_api_roles_can_do_nothing_on_any_table(db, role):
    with psycopg.connect(db.get_uri(), autocommit=True) as c:
        tables = [r[0] for r in c.execute("select tablename from pg_tables where schemaname = 'public' order by 1")]
        unprotected = c.execute("select relname from pg_class where relnamespace = 'public'::regnamespace "
                                "and relkind = 'r' and not relrowsecurity").fetchall()
        assert len(tables) >= 16 and unprotected == []
        c.execute(f"set role {role}")
        for t in tables:
            for sql in (f"select * from {t}", f"delete from {t}", f"insert into {t} default values"):
                with pytest.raises(psycopg.errors.InsufficientPrivilege):
                    c.execute(sql)


def test_the_tenant_role_cannot_touch_any_other_table(db):
    with tenant(db, "org-a") as c:
        others = [r[0] for r in c.execute("select tablename from pg_tables where schemaname = 'public' and tablename <> 'satra_records'")]
        for t in others:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                c.execute(f"select * from {t}")


def test_the_tenant_role_has_no_special_power(db):
    with psycopg.connect(db.get_uri(), autocommit=True) as c:
        attrs = c.execute("select rolcanlogin, rolsuper, rolbypassrls, rolcreaterole, rolcreatedb, rolinherit "
                          "from pg_roles where rolname = 'satra_app'").fetchone()
        member_of = c.execute("select count(*) from pg_auth_members m join pg_roles r on r.oid = m.member "
                              "where r.rolname = 'satra_app'").fetchone()[0]
    assert attrs == (False,) * 6 and member_of == 0


def test_the_migration_refuses_an_over_privileged_tenant_role(db):
    sql = (MIGRATIONS / "2026-12_tenant_rls.sql").read_text(encoding="utf-8")
    with psycopg.connect(db.get_uri(), autocommit=True) as c:
        c.execute("alter role satra_app bypassrls")
        try:
            with pytest.raises(psycopg.errors.RaiseException):
                c.execute(sql)
        finally:
            c.execute("alter role satra_app nobypassrls")
