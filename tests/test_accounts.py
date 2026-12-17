"""Accounts, tenant isolation, authorisation, concurrent writes. Run: python -m pytest tests -q"""
import base64
import datetime as dt
import json

import pytest
import requests

from src import access, accounts, ops, service
from src.accounts import AccountError
from src.ops import OpsError
from src.records import Conflict, IsolationNotConfigured, SQLiteRecords, SupabaseRecords

PW = "correct-horse-battery"
SITE = {"id": "s1", "data_class": "REAL"}
TODAY = dt.date.today().isoformat()


@pytest.fixture
def store(tmp_path):
    return SQLiteRecords(tmp_path)


def org(store, name="Org One", user="boss.one"):
    u = accounts.register(store, org_name=name, username=user, name="Boss", password=PW)
    return {**u, "roster": accounts.members(store, u["org"])}


def member(store, admin, username, role):
    temp = accounts.add_member(store, admin, username=username, name=username.title(), role=role)
    u = accounts.change_password(store, accounts.sign_in(store, username, temp), temp, PW + username[::-1])
    admin["roster"] = accounts.members(store, admin["org"])
    return {**u, "roster": admin["roster"]}


def alert(store, ws, zone="A1"):
    result = {"zone_id": zone, "category": "HIGH", "score": 80, "last_date": "2026-12-01", "reasons": []}
    return ops.sync_alerts(store, ws, SITE, [result])[0]


def form(**kw):
    return {"inspector": "typed name", "started_at": "2026-12-02T08:00", "ended_at": "2026-12-02T08:30", "condition": "good",
            "finding": "problem", "observations": "blocked drip line", "causes": [], **kw}


def test_registration_makes_an_organisation_admin_and_stores_only_a_hash(store):
    u = org(store)
    assert u["role"] == "admin" and u["ws"] == f"org-{u['org']}"
    rec = store.get(accounts.WS, "user-boss.one")
    assert PW not in str(rec) and rec["password_hash"].startswith("pbkdf2$")
    with pytest.raises(AccountError, match="taken"):
        org(store, "Other", "BOSS.ONE")
    for bad in ("short", "boss.one-secret", "aaaaaaaaaaaa"):
        with pytest.raises(AccountError, match="password"):
            accounts.register(store, org_name="X Org", username="boss.one2" if "boss" not in bad else "boss.one", name="", password=bad)


def test_repeated_wrong_passwords_lock_the_account_even_for_the_right_one(store):
    org(store)
    for _ in range(accounts.MAX_FAILS):
        assert accounts.sign_in(store, "boss.one", "wrong-password") is None
    with pytest.raises(AccountError, match="locked"):
        accounts.sign_in(store, "boss.one", PW)
    assert accounts.sign_in(store, "nobody.here", PW) is None


def test_an_administrator_cannot_touch_another_organisation(store):
    a, b = org(store), org(store, "Org Two", "boss.two")
    for act in (lambda: accounts.change_member(store, a, "boss.two", active=False), lambda: accounts.reset_password(store, a, "boss.two")):
        with pytest.raises(AccountError, match="forbidden"):
            act()
    assert [m["username"] for m in accounts.members(store, b["org"])] == ["boss.two"]
    alert(store, a["ws"])
    assert store.list(b["ws"], "alert") == []


def test_only_admins_manage_users_and_the_last_admin_stays(store):
    a = org(store)
    insp = member(store, a, "sami", "inspector")
    with pytest.raises(AccountError, match="forbidden"):
        accounts.add_member(store, insp, username="x.y.z", name="", role="admin")
    with pytest.raises(AccountError, match="role"):
        accounts.add_member(store, a, username="root", name="", role="platform")
    with pytest.raises(AccountError, match="last_admin"):
        accounts.change_member(store, a, "boss.one", active=False)


def test_disabling_resetting_or_suspending_ends_the_session(store):
    a = org(store)
    s = member(store, a, "sami", "inspector")
    assert accounts.current(store, s)
    accounts.reset_password(store, a, "sami")
    assert accounts.current(store, s) is None
    accounts.platform_set_active(store, a["org"], False)
    assert accounts.current(store, a) is None and accounts.sign_in(store, "boss.one", PW) is None
    assert accounts.organisations(store)[0]["users"] == 2


def test_permissions_are_enforced_below_the_interface(store):
    a = org(store)
    viewer, insp, other = (member(store, a, n, r) for n, r in (("vera", "evaluator"), ("sami", "inspector"), ("omar", "inspector")))
    al = alert(store, a["ws"])
    for who in (viewer, insp):
        with pytest.raises(OpsError, match="forbidden"):
            service.create_task(store, who, site=SITE, zone_id="A1", actor="x", alert=al)
    with pytest.raises(OpsError, match="assignee_unknown"):
        service.create_task(store, a, site=SITE, zone_id="A1", actor="x", alert=al, assignee="stranger")
    t = service.create_task(store, a, site=SITE, zone_id="A1", actor="x", alert=al, assignee="sami")
    assert t["assignee"] == "Sami" and t["assignee_user"] == "sami"
    with pytest.raises(OpsError, match="forbidden"):
        service.set_task_status(store, other, t, "in_progress", "omar")
    with pytest.raises(OpsError, match="not_yours"):
        service.submit_inspection(store, other, t, form(), "omar")
    ins = service.submit_inspection(store, insp, t, form(), "sami")
    assert ins["inspector"] == "Sami" and ins["submitted_user"] == "sami"  # the typed name is ignored
    with pytest.raises(OpsError, match="forbidden"):
        service.verify(store, insp, ins, outcome="confirmed")
    done = service.verify(store, a, ins, outcome="confirmed", specialist="someone else")
    assert done["verified_by"] == "Boss"
    with pytest.raises(OpsError, match="forbidden"):
        service.put(store, viewer, "site", {"name": "n"})
    with pytest.raises(OpsError, match="forbidden"):
        service.put(store, {**a, "sites": ["other-site"]}, "trial", {"site_id": "s1"})


def test_nobody_verifies_their_own_inspection(store):
    a = org(store)
    t = service.create_task(store, a, site=SITE, zone_id="A1", actor="x", assignee="boss.one")
    ins = service.submit_inspection(store, a, t, form(), "x")
    with pytest.raises(OpsError, match="own_inspection"):
        service.verify(store, a, ins, outcome="missed_issue")


def test_stale_and_repeated_actions_create_nothing(store):
    ws = "org-x"
    al = alert(store, ws)
    assert alert(store, ws)["id"] == al["id"] and len(store.list(ws, "alert")) == 1
    t = ops.create_task(store, ws, site=SITE, zone_id="A1", actor="a", alert=al, assignee="Sami")
    with pytest.raises(OpsError, match="stale"):
        ops.create_task(store, ws, site=SITE, zone_id="A1", actor="b", alert=al)  # second click on the old page
    assert len(store.list(ws, "task")) == 1
    ops.submit_inspection(store, ws, t, form(), "a")
    with pytest.raises(OpsError, match="stale"):
        ops.submit_inspection(store, ws, t, form(), "a")
    assert len(store.list(ws, "inspection")) == 1


def test_insert_never_overwrites_and_update_needs_the_current_revision(store):
    first = store.insert("w", "event", {"id": "e", "n": 1})
    with pytest.raises(Conflict):
        store.insert("w", "event", {"id": "e", "n": 2})
    second = store.update("w", "event", {**first, "n": 3})
    with pytest.raises(Conflict):
        store.update("w", "event", {**first, "n": 4})
    assert store.get("w", "e")["n"] == 3 and second["rev"] == 2


def test_supabase_writes_are_conditional(monkeypatch):
    seen = []

    class Reply:
        def __init__(self, code, body=b""):
            self.status_code, self.content = code, body

        def raise_for_status(self):
            if self.status_code >= 400:
                raise requests.HTTPError(response=self)

        def json(self):
            return []

    def fake(method, url, **kw):
        seen.append((method, kw.get("params")))
        return Reply(409) if method == "POST" else Reply(200, b"[]")

    monkeypatch.setattr(requests, "request", fake)
    db = SupabaseRecords("https://example.invalid", "key")
    with pytest.raises(Conflict):
        db.insert("w", "event", {"id": "e"})
    with pytest.raises(Conflict):
        db.update("w", "event", {"id": "e", "rev": 3})
    assert seen[0] == ("POST", None) and seen[1][1] == {"ws": "eq.w", "id": "eq.e", "payload->>rev": "eq.3"}


def test_report_period_includes_both_end_days():
    from src import reports
    rows = [{"created_at": f"2026-12-0{d}T23:00:00+00:00"} for d in (1, 2, 3)]
    assert len(reports.in_period(rows, dt.date(2026, 12, 2), dt.date(2026, 12, 3))) == 2
    assert reports.in_period(rows, None, None) == rows and reports.in_period(rows, dt.date(2026, 12, 4), None) == []


def test_one_organisation_cannot_act_on_anothers_records(store):
    """Direct calls to the service layer with another organisation's record ids."""
    a, b = org(store), org(store, "Org Two", "boss.two")
    al = alert(store, a["ws"])
    t = service.create_task(store, a, site=SITE, zone_id="A1", actor="x", alert=al, assignee="boss.one")
    ins = service.submit_inspection(store, a, t, form(), "x")
    for act in (lambda: service.acknowledge(store, b, al, "y"),
                lambda: service.set_task_status(store, b, t, "follow_up", "y"),
                lambda: service.submit_inspection(store, b, {**t, "status": "assigned"}, form(), "y"),
                lambda: service.verify(store, b, ins, outcome="confirmed")):
        with pytest.raises(OpsError, match="stale"):  # the record does not exist in the caller's workspace
            act()
    for kind in ("alert", "task", "inspection", "event", "photo", "site"):
        assert store.list(b["ws"], kind) == []
        assert all(store.get(b["ws"], r["id"]) is None for r in store.list(a["ws"], kind))


def test_organisation_data_uses_a_one_workspace_token(monkeypatch):
    seen = []

    class Reply:
        content = b""

        def raise_for_status(self):
            pass

    monkeypatch.setattr(requests, "request", lambda method, url, **kw: seen.append(kw["headers"]) or Reply())
    db = SupabaseRecords("https://example.invalid", "SERVICE", "ANON", "s" * 32)
    db.list("org-a", "site")
    db.list("_accounts", "user")
    head, claims, _ = seen[0]["Authorization"].removeprefix("Bearer ").split(".")
    claims = json.loads(base64.urlsafe_b64decode(claims + "=="))
    assert seen[0]["apikey"] == "ANON" and claims["ws"] == "org-a" and claims["role"] == "satra_app"
    assert claims["exp"] - claims["iat"] == 120 and seen[1]["Authorization"] == "Bearer SERVICE"


def test_alert_lifecycle_from_new_to_resolved_or_rejected(store):
    a = org(store)
    spec = member(store, a, "noura", "specialist")
    for zone, finding, outcome, last in (("A1", "problem", "confirmed", "verified"), ("A2", "no_problem", "false_positive", "rejected")):
        al = alert(store, a["ws"], zone)
        stages = []

        def now_stage():
            stages.append(ops.stage(store.get(a["ws"], al["id"]), store.list(a["ws"], "task")))

        now_stage()
        al = service.acknowledge(store, a, al, "Boss")
        now_stage()
        t = service.create_task(store, a, site=SITE, zone_id=zone, actor="Boss", alert=al, assignee="boss.one")
        now_stage()
        t = service.set_task_status(store, a, t, "in_progress", "Boss")
        now_stage()
        ins = service.submit_inspection(store, a, t, form(finding=finding), "Boss")
        now_stage()
        service.verify(store, spec, ins, outcome=outcome)
        now_stage()
        assert stages == ["new", "reviewed", "assigned", "in_progress", "awaiting_verification", last]
    done = next(x for x in store.list(a["ws"], "alert") if x["zone_id"] == "A1")
    with pytest.raises(OpsError, match="invalid"):
        service.resolve(store, a, done, "Boss", "  ")
    done = service.resolve(store, a, done, "Boss", "Drip line replaced")
    assert ops.stage(done, []) == "resolved"
    rejected = next(x for x in store.list(a["ws"], "alert") if x["zone_id"] == "A2")
    with pytest.raises(OpsError, match="alert_status"):
        service.resolve(store, a, rejected, "Boss", "nothing to do")


def test_recurring_zones_and_inspector_workload():
    al = [{"site_id": "s", "zone_id": z, "evidence": {"last_date": d}} for z, d in (("A1", "2026-10-01"), ("A1", "2026-11-01"), ("B1", "2026-11-01"))]
    assert ops.recurring(al) == [("s", "A1", 2, "2026-11-01")]
    tasks = [{"status": s, "assignee": "Sami", "due": d} for s, d in (("assigned", "2026-01-01"), ("in_progress", None), ("completed", "2026-01-01"))]
    assert ops.workload(tasks, "2026-12-17") == [("Sami", 2, 1)]


def test_no_role_grants_platform_administration():
    assert "platform" not in access.ROLES and "admin" in access.PERMS["admin"]
    assert not any("admin" in p for r, p in access.PERMS.items() if r != "admin")


def test_platform_reset_works_only_for_organisation_administrators(store):
    a = org(store)
    member(store, a, "sami", "inspector")
    with pytest.raises(AccountError, match="forbidden"):
        accounts.platform_reset(store, "sami")
    temp = accounts.platform_reset(store, "boss.one")
    assert accounts.sign_in(store, "boss.one", PW) is None and accounts.sign_in(store, "boss.one", temp)["must_change"]


@pytest.mark.parametrize("secrets", [{}, {"anon_key": "ANON"}, {"jwt_secret": "s" * 32}])
def test_organisation_data_is_never_fetched_with_the_key_that_bypasses_rls(monkeypatch, secrets):
    sent = []
    monkeypatch.setattr(requests, "request", lambda *a, **k: sent.append(k))
    db = SupabaseRecords("https://example.invalid", "SERVICE", **secrets)
    for act in (lambda: db.list("org-a", "site"), lambda: db.get("org-a", "x"), lambda: db.put("org-a", "site", {}),
                lambda: db.insert("org-a", "site", {}), lambda: db.update("org-a", "site", {"id": "x", "rev": 1})):
        with pytest.raises(IsolationNotConfigured):
            act()
    assert sent == []
