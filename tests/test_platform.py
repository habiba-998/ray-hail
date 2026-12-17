"""Unit tests for the afforestation platform: priority engine, sites, records, field operations, trial metrics, roles, exports.

Run from the project root:  python -m pytest tests -q
All tables below are TEST FIXTURES; they are never shown to users as data.
"""
import base64
import datetime as dt
import io
import json
import pathlib
import re

import numpy as np
import pandas as pd
import pytest

from src import access, labels, ops, priority, reports, sites
from src.demo_data import DemoAfforestation
from src.records import SQLiteRecords, SupabaseRecords

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEMO, SCENE = sites.builtin_sites()[:2]


# ------------------------------------------------------------------ priority engine
def series(drops: dict, n=24, step=5, base=0.5, clear=1.0, tail=4, zones=("A1", "A2", "A3", "A4", "B1", "B2")):
    """Stable zones; `drops` = {zone: relative decline in the last `tail` images} (NDMI falls by a third of that value)."""
    rows = []
    for k, d in enumerate(pd.date_range("2026-08-01", periods=n, freq=f"{step}D")):
        for z in zones:
            f = drops.get(z, 0) if k >= n - tail else 0
            rows.append({"date": d, "zone_id": z, "NDVI": base * (1 - f), "NDRE": base * .6 * (1 - f), "NDMI": .1 - f / 3, "clear": clear})
    return pd.DataFrame(rows)


def by_zone(res):
    return {r["zone_id"]: r for r in res}


def test_stable_zones_are_normal_and_say_so():
    for r in priority.assess_site(series({})):
        assert r["category"] == "NORMAL" and r["score"] == 0 and r["reasons"] == [{"code": "stable"}]


def test_sustained_multi_indicator_decline_is_high_and_ranked_first():
    res = priority.assess_site(series({"B1": 0.4}))
    assert res[0]["zone_id"] == "B1" and res[0]["category"] == "HIGH" and res[0]["persistence"] == 4
    assert {r["category"] for r in res[1:]} == {"NORMAL"}


def test_single_image_decline_can_only_ask_for_a_review():
    r = by_zone(priority.assess_site(series({"B1": 0.6}, tail=1)))["B1"]
    assert r["persistence"] == 1 and r["category"] != "HIGH"


def test_score_is_the_sum_of_its_published_components_times_importance():
    s = series({"B1": 0.3})
    a = by_zone(priority.assess_site(s))["B1"]
    b = by_zone(priority.assess_site(s, importance={"B1": "high"}))["B1"]
    assert a["score"] == round(sum(a["components"].values())) and b["components"] == a["components"]
    assert b["score"] == round(min(100, 1.15 * sum(a["components"].values())))
    assert all(v <= priority.WEIGHTS[k] for k, v in a["components"].items()) and sum(priority.WEIGHTS.values()) == 100


def test_isolation_forest_alone_never_raises_an_alert():
    r = by_zone(priority.assess_site(series({}), unusual_share={"A1": 1.0}))["A1"]
    assert r["category"] == "NORMAL" and r["components"]["unusual"] == priority.WEIGHTS["unusual"]


def test_site_wide_decline_is_discounted_and_disclosed():
    every = {z: 0.2 for z in ("A1", "A2", "A3", "A4", "B1", "B2")}
    shared = by_zone(priority.assess_site(series(every)))["A1"]
    alone = by_zone(priority.assess_site(series({"A1": 0.2})))["A1"]
    assert shared["score"] < alone["score"] and any(x["code"] == "site_wide" for x in shared["reasons"])


def test_bare_soil_cloud_and_short_records_do_not_get_a_priority():
    assert {r["category"] for r in priority.assess_site(series({"A1": 0.5}, base=0.08))} == {"NO_VEG"}
    assert {r["category"] for r in priority.assess_site(series({"A1": 0.5}, clear=0.3))} == {"NO_DATA"}
    short = priority.assess_site(series({"A1": 0.5}, n=3))
    assert {r["category"] for r in short} == {"NO_DATA"} and all(r["score"] is None for r in short)
    empty = priority.assess_site(pd.DataFrame(columns=["date", "zone_id", "NDVI", "NDRE", "NDMI", "clear"]), zone_ids=["A1"])
    assert empty[0]["category"] == "NO_DATA"


def test_reasons_use_only_the_zones_own_numbers():
    r = by_zone(priority.assess_site(series({"B1": 0.4})))["B1"]
    text = " ".join(priority.reason_text(q, False) for q in r["reasons"])
    assert "40%" in text and "from 0.50 to 0.30" in text and "since" in text
    assert priority.headline(r, False).startswith("High inspection priority") and "last 4 images" in priority.headline(r, False)
    assert "أولوية فحص عالية" in priority.headline(r, True)


def test_haze_filter_drops_a_site_wide_dip_but_never_the_latest_date_or_a_single_zone():
    s = series({})
    dates = sorted(s.date.unique())
    s.loc[s.date == dates[10], "NDVI"] *= 0.5                           # whole site, recovers: haze
    s.loc[(s.date == dates[15]) & (s.zone_id == "A1"), "NDVI"] *= 0.5  # one zone: real or not, keep it
    s.loc[s.date == dates[-1], "NDVI"] *= 0.5                           # latest: cannot be judged yet, keep it
    out, bad = priority.drop_hazy_dates(s)
    assert bad == [pd.Timestamp(dates[10]).strftime("%Y-%m-%d")] and len(out) == len(s) - 6


def test_lst_is_a_supporting_signal_only():
    dates = pd.date_range("2026-10-01", periods=6, freq="10D")
    lst = pd.DataFrame([{"date": d, "zone_id": z, "LST": 30 + (6 if z == "A1" and i == 5 else 0)} for i, d in enumerate(dates) for z in ("A1", "A2", "A3", "A4")])
    r = by_zone(priority.assess_site(series({}), lst))["A1"]
    assert r["lst"]["offset_change"] == pytest.approx(6) and r["category"] == "NORMAL"


def test_demo_site_shows_every_category_it_is_meant_to_show():
    cats = [r["category"] for r in demo_results()]
    assert cats.count("HIGH") == 2 and cats.count("REVIEW") == 2 and cats.count("NO_VEG") == 1


def demo_results():
    return priority.assess_site(*DemoAfforestation(sites.bounds(DEMO)).zone_series(sites.grid(DEMO)))


# ------------------------------------------------------------------ sites
def test_builtin_sites_are_honest_about_what_they_are():
    for s in sites.builtin_sites():
        assert s["boundary"] is None and s["data_class"] == ("SIMULATED" if s["kind"] == "demo" else "REAL")
        if s["kind"] == "scene":
            assert s["veg_type"] == "farmland" and "farmland" in s["name_en"]
    assert "simulated" in DEMO["name_en"] and "محاكاة" in DEMO["name_ar"]


def test_site_validation():
    ok = {"name": "X", "lat": 24.7, "lon": 46.7, "half_km": 1, "veg_type": "dense_trees"}
    assert sites.validate_site(ok) == []
    assert sites.validate_site({**ok, "name": " "}) == ["name"] and sites.validate_site({**ok, "lat": 46.7, "lon": 24.7}) == ["coordinates"]
    assert sites.validate_site({**ok, "half_km": 50}) == ["half_km"] and sites.validate_site({**ok, "lat": None}) == ["coordinates"]


def test_boundary_geojson_defines_the_analysed_cells():
    ring = [[46.0, 24.0], [46.02, 24.0], [46.0, 24.02], [46.0, 24.0]]
    got, centre = sites.parse_boundary(json.dumps({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]}}))
    g = sites.grid({**centre, "boundary": got})
    assert got == ring and 0 < g.in_boundary.sum() < 16
    with pytest.raises(ValueError):
        sites.parse_boundary('{"type": "Point", "coordinates": [1, 2]}')


# ------------------------------------------------------------------ records
@pytest.fixture
def store(tmp_path):
    return SQLiteRecords(tmp_path)


def test_records_are_isolated_per_workspace_and_survive_a_restart(store, tmp_path):
    a = store.put("org-a", "site", {"name": "A"})
    store.put("org-b", "site", {"name": "B"})
    again = SQLiteRecords(tmp_path)
    assert [s["name"] for s in again.list("org-a", "site")] == ["A"] and again.get("org-b", a["id"]) is None
    b = again.put("org-a", "site", {**a, "name": "A2"})
    assert b["created_at"] == a["created_at"] and len(again.list("org-a", "site")) == 1
    with pytest.raises(ValueError):
        store.put("org-a", "passwords", {})


def test_new_table_leaves_the_earlier_inspection_log_untouched(tmp_path):
    from src.storage import SQLiteStore
    old = SQLiteStore(tmp_path)
    old.save_observation({"zone_id": "A1", "condition": "needs_attention", "irrigation_issue": "yes", "inspection_date": "2026-10-01", "session_id": "s"})
    SQLiteRecords(tmp_path).put("w", "task", {"x": 1})
    assert old.counts()["observations"] == 1 and len(old.list_observations("s")) == 1


def test_supabase_listing_reads_every_page_and_filters_by_workspace(monkeypatch):
    calls = []

    class Resp:
        content = b"x"

        def __init__(self, rows):
            self.rows = rows

        def raise_for_status(self):
            pass

        def json(self):
            return self.rows

    def fake(method, url, params=None, **kw):
        calls.append(params)
        left = 2300 - params["offset"]
        return Resp([{"payload": {"id": i}} for i in range(min(left, params["limit"]))])

    monkeypatch.setattr("src.records.requests.request", fake)
    assert len(SupabaseRecords("https://x.invalid", "k", "anon", "s" * 32).list("org-a", "task")) == 2300
    assert len(calls) == 3 and all(c["ws"] == "eq.org-a" and c["kind"] == "eq.task" for c in calls)


# ------------------------------------------------------------------ operations
WS = "w"
FORM = {"inspector": "I", "started_at": "2026-12-10T08:00:00", "ended_at": "2026-12-10T08:45:00", "condition": "partly_affected",
        "finding": "problem", "observations": "dry lines", "causes": ["irrigation"], "action": "", "follow_up": False, "gps_lat": None, "gps_lon": None}


def flagged(store, site=SCENE):
    return ops.sync_alerts(store, WS, site, priority.assess_site(series({"B1": 0.4})))


def run_task(store, *, form=None, zone="B1", alert=None, site=SCENE):
    t = ops.create_task(store, WS, site=site, zone_id=zone, actor="m", alert=alert, assignee="I", origin="control")
    t = ops.set_task_status(store, WS, t, "in_progress", "I")
    return ops.submit_inspection(store, WS, t, {**FORM, **(form or {})}, "I")


def test_alert_sync_is_idempotent_and_keeps_history(store):
    a = flagged(store)
    assert len(a) == 1 and a[0]["zone_id"] == "B1" and a[0]["status"] == "new"
    assert len(flagged(store)) == 1 and len(flagged(store)[0]["history"]) == 1
    newer = series({"B1": 0.4}, n=25, tail=5)
    b = ops.sync_alerts(store, WS, SCENE, priority.assess_site(newer))
    assert len(b) == 1 and len(b[0]["history"]) == 2
    back = ops.sync_alerts(store, WS, SCENE, priority.assess_site(series({}, n=30)))
    assert back[0]["cleared"] is True and back[0]["status"] == "new"  # a person closes alerts, not the satellite


def test_zones_outside_a_supplied_boundary_do_not_raise_alerts(store):
    assert ops.sync_alerts(store, WS, SCENE, priority.assess_site(series({"B1": 0.4})), {"B1": False}) == []


def test_full_chain_alert_task_inspection_verification(store):
    al = flagged(store)[0]
    al = ops.acknowledge(store, WS, al, "m")
    ins = run_task(store, alert=al)
    assert ins["outcome"] == "confirmed" and ins["verified"] is False and ins["data_class"] == "PENDING" and ins["minutes"] == 45
    assert store.get(WS, al["id"])["status"] == "tasked"
    out = ops.verify(store, WS, ins, outcome="confirmed", specialist="S", specialist_priority="HIGH")
    assert out["data_class"] == "FIELD_VERIFIED" and store.get(WS, al["id"])["status"] == "closed"
    assert flagged(store)[0]["status"] == "closed" and len(flagged(store)) == 1  # same evidence does not reopen it
    k = ops.kpis(store.list(WS, "alert"), store.list(WS, "task"), store.list(WS, "inspection"))
    assert (k["active_alerts"], k["inspections"], k["confirmed"], k["awaiting_verification"], k["mean_inspection_min"]) == (0, 1, 1, 0, 45)
    assert [e["action"] for e in reversed(store.list(WS, "event"))] == ["acknowledge", "create_task", "task_in_progress", "inspection", "verify"]


def test_inconclusive_result_keeps_the_alert_open(store):
    ins = run_task(store, alert=flagged(store)[0], form={"finding": "unclear"})
    ops.verify(store, WS, ins, outcome="inconclusive", specialist="S")
    assert store.list(WS, "alert")[0]["status"] != "closed"


def test_control_zone_with_a_problem_is_a_missed_issue(store):
    ins = run_task(store, zone="A1")
    assert ins["outcome"] == "missed_issue"
    with pytest.raises(ops.OpsError):
        ops.verify(store, WS, ins, outcome="confirmed", specialist="S")  # nothing was alerted, so nothing can be confirmed


def test_task_rules(store):
    t = ops.create_task(store, WS, site=SCENE, zone_id="A1", actor="m")
    assert t["status"] == "pending"
    with pytest.raises(ops.OpsError):
        ops.set_task_status(store, WS, t, "assigned", "m")  # nobody to assign
    with pytest.raises(ops.OpsError):
        ops.set_task_status(store, WS, t, "completed", "m")  # only an inspection completes a task
    with pytest.raises(ops.OpsError):
        ops.submit_inspection(store, WS, t, FORM, "I")
    with pytest.raises(ops.OpsError):
        ops.create_task(store, WS, site=SCENE, zone_id="A1", actor="m", due="2020-01-01")
    t = ops.set_task_status(store, WS, t, "assigned", "m", assignee="I")
    assert [x["status"] for x in t["log"]] == ["pending", "assigned"]


@pytest.mark.parametrize("bad,field", [
    ({"inspector": " "}, "inspector"), ({"condition": None}, "condition"), ({"finding": None}, "finding"), ({"observations": "ok"}, "observations"),
    ({"ended_at": "2026-12-10T07:00:00"}, "time"), ({"gps_lat": 24.0}, "gps"), ({"gps_lat": 99.0, "gps_lon": 1.0}, "gps"), ({"causes": ["aliens"]}, "causes")])
def test_inspection_validation(bad, field):
    assert ops.validate_inspection(FORM) == [] and field in ops.validate_inspection({**FORM, **bad})


def test_control_sample_only_draws_unflagged_free_zones(store):
    res = priority.assess_site(series({"B1": 0.4}))
    busy = [{"zone_id": "A1", "status": "assigned"}]
    got = ops.control_sample(res, busy, 10, 1)
    assert "B1" not in got and "A1" not in got and len(got) == 4 and got == ops.control_sample(res, busy, 10, 1)


def test_demo_records_are_labelled_and_refuse_real_sites(store):
    with pytest.raises(ops.OpsError):
        ops.load_demo_scenario(store, WS, SCENE, [], [])
    res = demo_results()
    assert ops.load_demo_scenario(store, WS, DEMO, ops.sync_alerts(store, WS, DEMO, res), res, ar=True) == 5
    every = [r for k in ("alert", "task", "inspection", "trial", "measure") for r in store.list(WS, k)]
    assert every and {r["data_class"] for r in every} == {"SIMULATED"}
    assert all("مثال" in i["observations"] for i in store.list(WS, "inspection"))
    with pytest.raises(ops.OpsError):
        ops.load_demo_scenario(store, WS, DEMO, [], res)


# ------------------------------------------------------------------ trial metrics
def _ins(outcome, alert="HIGH", rating=None, verified=True):
    return {"outcome": outcome, "verified": verified, "satellite_category": alert, "specialist_priority": rating}


def test_classification_counts_only_verified_conclusive_results():
    c = ops.classification([_ins("confirmed", rating="HIGH"), _ins("false_positive", rating="NORMAL"), _ins("no_issue", "NORMAL", "NORMAL"),
                            _ins("missed_issue", "NORMAL"), _ins("inconclusive"), _ins("confirmed", verified=False)])
    assert (c["tp"], c["fp"], c["fn"], c["tn"], c["n"]) == (1, 1, 1, 1, 4) and c["accuracy"] == 0.5
    assert c["precision"] == 0.5 and c["recall"] == 0.5 and c["agreement"] == pytest.approx(2 / 3)
    lo, hi = c["accuracy_ci"]
    assert lo < 0.5 < hi
    assert ops.classification([])["accuracy"] is None


def test_time_reduction():
    ms = [{"metric": "inspection", "phase": p, "value": v} for p, v in (("baseline", 60), ("baseline", 80), ("trial", 49))]
    assert ops.reduction(ms, "inspection")["reduction"] == pytest.approx(0.3)
    assert ops.reduction(ms[:2], "inspection")["reduction"] is None


def test_targets_are_never_reported_as_met_without_enough_real_data():
    f = ops.target_status
    assert f(None, .8, data_class="REAL", n=0, need=30) == "not_measured"
    assert f(.95, .8, data_class="SIMULATED", n=99, need=30) == "demo"
    assert f(.95, .8, data_class="REAL", n=5, need=30) == "insufficient"
    assert f(.85, .8, data_class="REAL", n=30, need=30) == "met" and f(.5, .8, data_class="REAL", n=30, need=30) == "not_met"


# ------------------------------------------------------------------ roles and sign-in
def test_roles_separate_duties():
    can = access.can
    assert can("specialist", "verify") and not can("manager", "verify") and not can("inspector", "verify")
    assert can("inspector", "inspect") and not can("inspector", "tasks") and access.PERMS["evaluator"] == {"export"}
    assert not can("unknown", "export") and [r for r in access.ROLES if can(r, "admin")] == ["admin"]


def test_sign_in_and_site_level_access():
    users = {"u": {"name": "U", "role": "manager", "org": "o1", "password_hash": access.hash_password("correct horse"), "sites": ["hail-scene-2"]}}
    assert access.sign_in(users, "u", "wrong") is None and access.sign_in(users, "x", "correct horse") is None
    u = access.sign_in(users, " U ", "correct horse")
    assert u["ws"] == "org-o1" and u["demo"] is False
    assert [s["id"] for s in access.visible_sites(u, sites.builtin_sites())] == [sites.DEMO_ID, "hail-scene-2"]
    assert access.sign_in({"u": {**users["u"], "role": "root"}}, "u", "correct horse") is None
    assert "correct" not in users["u"]["password_hash"] and not access.check_password("x", "garbage")


# ------------------------------------------------------------------ reports
@pytest.fixture
def report_ctx(store):
    res = demo_results()
    ops.load_demo_scenario(store, WS, DEMO, ops.sync_alerts(store, WS, DEMO, res), res)
    al, tk, ins = (store.list(WS, k) for k in ("alert", "task", "inspection"))
    s = DemoAfforestation(sites.bounds(DEMO)).zone_series(sites.grid(DEMO))[0]
    return {"site": DEMO, "results": res, "series": s, "alerts": al, "tasks": tk, "inspections": ins, "kpis": ops.kpis(al, tk, ins),
            "start": "2026-07-15", "end": "2026-12-12", "last_date": "2026-12-12", "n_dates": 29}


@pytest.mark.parametrize("ar", [False, True])
def test_pdf_and_excel_are_readable_and_marked_as_simulated(report_ctx, ar):
    from openpyxl import load_workbook
    pdf, xls = reports.to_pdf(report_ctx, ar), reports.to_excel(report_ctx, ar)
    assert pdf[:5] == b"%PDF-" and len(pdf) > 20_000
    wb = load_workbook(io.BytesIO(xls))
    assert len(wb.sheetnames) >= 5
    cells = " ".join(str(v) for row in wb.worksheets[0].iter_rows(values_only=True) for v in row if v)
    assert ("محاكاة" if ar else "simulated") in cells


def test_csv_neutralises_spreadsheet_formulas():
    out = reports.to_csv(pd.DataFrame({"a": ["=HYPERLINK(1)", "ok", -0.5]})).decode("utf-8-sig")
    assert "\n=HYPER" not in out and "ok" in out and "-0.5" in out


# ------------------------------------------------------------------ photos, wording, data honesty
def test_photos_lose_their_metadata():
    from types import SimpleNamespace

    from PIL import Image

    from src.ui.pages_ops import PHOTO_PX, _photos
    im, ex = Image.new("RGB", (3000, 2000), "green"), Image.Exif()
    ex[0x010F] = "SecretPhone"
    buf = io.BytesIO()
    im.save(buf, "JPEG", exif=ex)
    out = Image.open(io.BytesIO(base64.b64decode(_photos([SimpleNamespace(getvalue=buf.getvalue)])[0])))
    assert max(out.size) == PHOTO_PX and not dict(out.getexif())
    with pytest.raises(OSError):  # PIL.UnidentifiedImageError
        _photos([SimpleNamespace(getvalue=lambda: b"not an image")])


def test_every_shared_label_exists_in_both_languages_with_western_digits():
    for key, (en, ar) in {**labels._T, **labels.CLASS}.items():
        assert en.strip() and ar.strip() and not re.search("[٠-٩]", en + ar), key
        assert not re.search("[\u0600-\u06ff]", en), key


def test_no_unsupported_claims_or_old_brand_in_the_sources():
    text = "\n".join(p.read_text(encoding="utf-8") for p in [ROOT / "app.py", *(ROOT / "src").rglob("*.py")])
    assert not re.search(r"RAYY|رَيّ|clinically|guaranteed|مضمون", text)
    from src.ui.pages_eval import TARGET_NOTE
    assert TARGET_NOTE[0] == "Target — to be validated through the proposed field trial."


def test_no_secret_values_in_tracked_text_files():
    pat = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----|eyJ[A-Za-z0-9_-]{30,}|AIza[0-9A-Za-z_-]{30,}|gh[pousr]_[A-Za-z0-9]{30,}")
    for p in ROOT.rglob("*"):
        if p.is_file() and p.suffix in {".py", ".md", ".toml", ".txt", ".sql", ".example", ".json", ".yml"} and ".git" not in p.parts:
            assert not pat.search(p.read_text(encoding="utf-8", errors="ignore")), p.name


def test_tile_edge_keeps_the_granule_that_covers_the_zone():
    """Regression: at a Sentinel-2 tile edge the neighbouring granule returns no value and must not replace the valid one."""
    from src.data_acquisition import best_granule
    d = pd.Timestamp("2026-11-16")
    df = pd.DataFrame([{"date": d, "zone_id": "A1", "NDVI": 0.4, "clear": 0.97}, {"date": d, "zone_id": "A1", "NDVI": np.nan, "clear": np.nan},
                       {"date": d, "zone_id": "B1", "NDVI": 0.2, "clear": 0.1}, {"date": d, "zone_id": "B1", "NDVI": 0.5, "clear": 1.0},
                       {"date": d, "zone_id": "B1", "NDVI": 0.6, "clear": 1.0}])
    out = best_granule(df).set_index("zone_id")
    assert out.equals(best_granule(df.iloc[::-1]).set_index("zone_id"))
    assert out.loc["A1", "NDVI"] == 0.4 and out.loc["B1", "NDVI"] == pytest.approx(0.55) and len(out) == 2


def test_demo_dates_are_not_in_the_future():
    assert DemoAfforestation.END <= dt.date.today().isoformat() and np.isfinite(demo_results()[0]["score"])
