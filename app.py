"""SATRA | ساترا - vegetation monitoring and field-inspection prioritisation for afforestation projects.

Run with:  streamlit run app.py

app.py only wires things together: configuration -> user -> site -> analysis -> alerts -> selected page.
  src/data_acquisition, priority, ml   satellite data and the explainable priority engine
  src/ops, records, access, reports    alerts, tasks, inspections, verification, trial metrics, storage, roles, exports
  src/ui/                              pages (Arabic / English)
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
from pathlib import Path

import streamlit as st


def _refresh_stale_project_modules() -> None:
    """Re-import src.* when the project files changed since they were loaded.

    After a git update, Streamlit Community Cloud can run the new app.py while still holding the previously imported
    src.* modules in memory. Hashing the sources and dropping src.* when they change keeps app.py and its modules on the
    same version. Cheap: only file hashing on each run.
    """
    import hashlib
    import sys

    root = Path(__file__).parent
    h = hashlib.sha1()
    for f in sorted([root / "app.py", *(root / "src").rglob("*.py")]):
        h.update(f.read_bytes())
    digest = h.hexdigest()
    if getattr(sys, "_satra_source_digest", None) != digest:
        for name in [m for m in sys.modules if m == "src" or m.startswith("src.")]:
            del sys.modules[name]
        sys._satra_source_digest = digest


_refresh_stale_project_modules()

from src import access, accounts, brand, ops, sites, status  # noqa: E402  (imported after the stale-module refresh above)
from src.demo_data import DemoAfforestation  # noqa: E402
from src.labels import L  # noqa: E402
from src.records import SQLiteRecords, make_records, table_missing  # noqa: E402
from src.ui import core, pages_account, pages_eval, pages_monitor, pages_ops, styles  # noqa: E402
from src.ui.core import Ctx, class_chip, esc, md  # noqa: E402
from src.ui.i18n import days_ago, is_ar, ltr, tr  # noqa: E402

log = logging.getLogger("satra")
st.set_page_config(page_title=f"{brand.NAME_AR} | {brand.NAME_EN}", page_icon=brand.page_icon(), layout="wide",
                   initial_sidebar_state="collapsed")

DEFAULTS = {"days": 150, "base": 60, "end_sel": None}
PAGES = {  # id: (english, arabic, icon, render, group)
    "overview": ("Executive overview", "النظرة التنفيذية", "dashboard", pages_monitor.overview, "monitor"),
    "sites": ("Sites and projects", "المواقع والمشاريع", "location_on", pages_monitor.sites_page, "monitor"),
    "map": ("Monitoring map", "خريطة المتابعة", "map", pages_monitor.map_page, "monitor"),
    "analysis": ("Vegetation analysis", "تحليل الغطاء النباتي", "show_chart", pages_monitor.analysis_page, "monitor"),
    "alerts": ("Alerts and priorities", "التنبيهات والأولويات", "notifications", pages_ops.alerts_page, "field"),
    "tasks": ("Field tasks", "المهام الميدانية", "assignment", pages_ops.tasks_page, "field"),
    "records": ("Inspection records", "سجلات الفحص", "fact_check", pages_ops.records_page, "field"),
    "trial": ("Trial and impact", "التجربة والأثر", "science", pages_eval.trial_page, "results"),
    "reports": ("Reports and exports", "التقارير والتصدير", "summarize", pages_eval.reports_page, "results"),
    "org": ("Organization and users", "المنظمة والمستخدمون", "group", pages_account.organisation_page, "system"),
    "data": ("Data and methods", "البيانات والمنهجية", "database", pages_eval.data_page, "system"),
    "admin": ("Administration", "الإدارة والإعدادات", "settings", pages_eval.admin_page, "system"),
}
GROUPS = {"monitor": ("Monitoring", "المتابعة"), "field": ("Field work", "العمل الميداني"),
          "results": ("Results", "النتائج"), "system": ("System", "النظام")}


# ---------------------------------------------------------------------------------------------- configuration
def _secret(name: str):
    try:
        return st.secrets.get(name)
    except Exception:  # noqa: BLE001 -- no secrets file is fine
        return None


def _earth_engine_config() -> tuple[str, str | None]:
    """(project, service-account JSON), read ONLY from the environment or Streamlit Secrets."""
    sa = os.environ.get("EE_SERVICE_ACCOUNT_JSON") or _secret("EE_SERVICE_ACCOUNT_JSON")
    if not sa and _secret("ee_service_account"):
        sa = json.dumps(dict(_secret("ee_service_account")))
    project = os.environ.get("EE_PROJECT") or _secret("EE_PROJECT") or ""
    if sa and not project:
        try:
            project = json.loads(sa).get("project_id", "")
        except ValueError:
            pass
    return st.session_state.get("_ee_project_override", project), sa  # override: test hook only


@st.cache_resource(show_spinner=False)
def _stores(version: str):
    return make_records(dict(_secret("supabase") or {}))


# ---------------------------------------------------------------------------------------------- session state
ss, qp = st.session_state, st.query_params
ss.setdefault("lang", "en" if qp.get("lang") == "en" else "ar")
ss.setdefault("page", qp.get("page") if qp.get("page") in PAGES else "overview")
for key, val in DEFAULTS.items():
    ss.setdefault(key, val)
styles.inject(rtl=is_ar())


def _set_lang() -> None:
    ss.lang = ss["_lang"]


def brand_block() -> None:
    latin = f"<span class='brand-latin'>{brand.NAME_EN}</span>" if is_ar() else ""
    md(f"<div class='brand'><img src='{brand.data_uri(brand.SYMBOL_SVG)}' alt='' width='60' height='60'><div>"
       f"<div class='brand-name' role='heading' aria-level='1'>{brand.NAME_AR if is_ar() else brand.NAME_EN}{latin}</div>"
       f"<div class='brand-sub'>{brand.DESCRIPTION_AR if is_ar() else brand.DESCRIPTION_EN}</div></div></div>")


def language_switch() -> None:
    ss["_lang"] = ss.lang
    st.segmented_control("اللغة / Language", ["ar", "en"], format_func={"ar": "العربية", "en": "English"}.get, key="_lang",
                         on_change=_set_lang, required=True)


# ---------------------------------------------------------------------------------------------- user
IDLE_MINUTES = 30


def header_only() -> None:
    with st.container(key="header"):
        a, b = st.columns([5, 2], vertical_alignment="center")
        with a:
            brand_block()
        with b:
            language_switch()


def sign_out() -> None:
    for key in ("user", "site_id", "zone", "task_id", "page", "_demo", "_seen"):
        ss.pop(key, None)
    st.rerun()


def storage_stop(exc: Exception) -> None:
    log.exception("record store unavailable: %s", exc)
    md("<div class='databadge unavailable'>" + tr(
        "The records database cannot be reached, so operational data cannot be shown or saved. An administrator should check the storage configuration.",
        "تعذّر الوصول إلى قاعدة بيانات السجلات، لذلك لا يمكن عرض البيانات التشغيلية أو حفظها. على مسؤول النظام مراجعة إعداد التخزين.") + "</div>")
    st.stop()


store = _stores("v3")
settings = dict(_secret("satra") or {})
database = str(os.environ.get("SATRA_ACCOUNTS") or settings.get("accounts") or "") == "database"
platform = dict(_secret("satra_platform") or {})
users = {str(k).lower(): dict(v) for k, v in dict(_secret("satra_users") or {}).items()}

if (users or database or platform) and not (database and ss.get("_demo")):
    now = dt.datetime.now(dt.timezone.utc)
    if "user" in ss and now - ss.get("_seen", now) > dt.timedelta(minutes=IDLE_MINUTES):
        for key in ("user", "site_id", "zone", "task_id", "page"):
            ss.pop(key, None)
    ss["_seen"] = now
    if "user" in ss and ss.user.get("source") == "database":
        try:
            refreshed = accounts.current(store, ss.user)  # disabled, reset or suspended: the session ends now
        except Exception as exc:  # noqa: BLE001
            storage_stop(exc)
        if refreshed is None:
            ss.pop("user")
        else:
            ss.user = refreshed
    if "user" not in ss:
        header_only()
        pages_account.sign_in_forms(store, users, platform, database=database,
                                    registration=str(settings.get("self_registration", True)).lower() != "false")
        st.stop()
    user = ss.user
    if user.get("platform") or user.get("must_change"):
        header_only()
        if st.button(tr("Sign out", "تسجيل الخروج"), key="b_out"):
            sign_out()
        if user.get("platform"):
            pages_account.platform_page(store)
        else:
            core.title(tr("Choose your own password", "اختر كلمة مرورك"),
                       tr("The temporary password must be replaced before you continue.", "يجب استبدال كلمة المرور المؤقتة قبل المتابعة."))
            pages_account.password_form(store, user)
        st.stop()
    user["roster"] = (accounts.members(store, user["org"]) if user.get("source") == "database" else
                      [{"username": k, "name": v.get("name") or k, "role": v.get("role"), "active": True}
                       for k, v in users.items() if str(v.get("org")) == user["org"]])
    user["roster"] = [m for m in user["roster"] if m.get("active", True) or user["role"] == "admin"]
else:
    code = ss.get("ws") or qp.get("ws") or ""
    ss.ws = code if re.fullmatch(r"[A-Za-z0-9_-]{12,40}", code) else access.new_workspace_code()
    ss.setdefault("role", "manager")
    user = access.demo_user(ss.ws, ss.role)
    qp["ws"] = ss.ws
organisation = user.get("source") == "database"  # a registered customer workspace: never mixed with demonstration data
if not organisation:
    PAGES = {k: v for k, v in PAGES.items() if k != "org"}
if ss.page not in PAGES:
    ss.page = "overview"

project, sa_json = _earth_engine_config()
use_ee = status.choose_source(project, sa_json) == "earth_engine"
today = dt.date.today()
c = Ctx(store=store, user=user, memo={}, a=None, today=today, ee_ok=False, site=None)

# ---------------------------------------------------------------------------------------------- sites
temporary = False
try:
    try:
        saved = core.records(c, "site", None)
    except Exception as exc:  # noqa: BLE001
        if organisation or not table_missing(exc):
            raise
        # database configured, but the additive migration has not been approved and run yet: keep working, and say so
        log.warning("table satra_records is missing: using temporary local storage")
        temporary, store = True, SQLiteRecords()
        c.store = store
        saved = core.records(c, "site", None)
except Exception as exc:  # noqa: BLE001 -- e.g. database configured but its table is missing
    storage_stop(exc)
over = {r["override_for"]: r for r in reversed(saved) if r.get("override_for")}
# simulated content exists only where someone switches it on (rehearsals and tests); the public site shows real data only
demo_on = str(os.environ.get("SATRA_DEMO") or settings.get("demo") or "").lower() in ("1", "true")
builtin = [s for s in sites.builtin_sites() if demo_on or s["kind"] != "demo"]
if not user["demo"]:
    builtin = [s for s in builtin if s["id"] in user["sites"] and s["kind"] == "scene"]
every = builtin + [sites.user_site(r) for r in reversed(saved) if not r.get("override_for")]
c.sites = [{**s, **{k: over[s["id"]][k] for k in ("importance", "zones_high")}} if s["id"] in over else s
           for s in access.visible_sites(user, every)]
if not c.sites:  # a new organisation or account: the first thing to do is to add a site
    header_only()
    if st.button(tr("Sign out", "تسجيل الخروج"), key="b_out"):
        sign_out()
    if "_flash" in ss:
        msg, icon = ss.pop("_flash")
        st.success(msg, icon=icon)
    core.title(tr("Welcome", "مرحبًا بك") + f" · {user.get('org_name') or user['name']}",
               tr("Add your first monitoring site. Satellite analysis, alerts and field tasks start from it.",
                  "أضف أول موقع للمتابعة، فمنه يبدأ التحليل الفضائي والتنبيهات ومهام الفحص."))
    if core.can(c, "sites"):
        pages_monitor.add_site_form(c)
    else:
        core.note(tr("Ask your organization administrator to add the first site.", "اطلب من مدير المنظمة إضافة أول موقع."))
    if organisation:
        with st.expander(tr("Organization and users", "المنظمة والمستخدمون"), icon=":material/group:"):
            pages_account.organisation_page(c)
    st.stop()
ids = [s["id"] for s in c.sites]
wanted = ss.pop("_open_site", None) or ss.get("site_id") or qp.get("site")
first_real = next((i for i in ids if i != sites.DEMO_ID), ids[0])
ss.site_id = wanted if wanted in ids else first_real if use_ee or sites.DEMO_ID not in ids else sites.DEMO_ID
c.site = next(s for s in c.sites if s["id"] == ss.site_id)


# ---------------------------------------------------------------------------------------------- header
def _picker(col, label, options, state, fmt, reset=()):
    """Select box whose value lives in st.session_state[state], so it survives a language change."""
    k = f"_p_{state}_{ss.lang}"
    ss[k] = ss[state]

    def sync():
        ss[state] = ss[k]
        for r in reset:
            ss.pop(r, None)

    col.selectbox(label, options, key=k, format_func=fmt, on_change=sync)


ar = is_ar()
with st.container(key="header"):
    h_brand, h_page, h_site, h_role, h_lang = st.columns([4.2, 2, 3, 2.1, 1.9], vertical_alignment="center", gap="medium")
    with h_brand:
        brand_block()
    with h_page, st.container(key="page_col"):  # shown on tablets and phones only, instead of the navigation column
        _picker(st, tr("Page", "الصفحة"), list(PAGES), "page", lambda p: PAGES[p][1 if ar else 0])
    _picker(h_site, L("site", ar), ids, "site_id", lambda i: sites.site_name(next(s for s in c.sites if s["id"] == i), ar),
            reset=("zone", "task_id"))
    if user["demo"]:
        _picker(h_role, tr("View as (demo role)", "العرض بدور (تجريبي)"), list(access.ROLES), "role", lambda r: access.ROLES[r][1 if ar else 0])
    else:
        h_role.caption(f"{user['name']} · {access.ROLES[user['role']][1 if ar else 0]}")
        if h_role.button(tr("Sign out", "تسجيل الخروج"), key="b_out"):
            sign_out()
    with h_lang:
        language_switch()
    status_slot = st.empty()
qp["page"], qp["site"], qp["lang"] = ss.page, ss.site_id, ss.lang

# ---------------------------------------------------------------------------------------------- analysis
demo = c.site["kind"] == "demo"
latest = min(today, dt.date.fromisoformat(DemoAfforestation.END)) if demo else today
c.end = min(dt.date.fromisoformat(ss.end_sel), latest) if ss.end_sel else latest
c.start = c.end - dt.timedelta(days=ss.days)
error: object = None
with st.spinner(tr("Preparing the satellite analysis…", "جارٍ تجهيز التحليل الفضائي…")):
    if use_ee:
        c.ee_ok, ee_msg = core.ee_connect(project, sa_json)
    if not demo and not c.ee_ok:
        error = ee_msg if use_ee else "credentials are not configured"
    else:
        try:
            c.a = core.analyse(c.site, c.start, c.end, ss.base)
        except Exception as exc:  # noqa: BLE001 -- shown as UNAVAILABLE, never replaced by simulated data
            log.warning("analysis failed: %s", exc)
            error = exc

facts, stale = [], False
if c.a is not None:
    age = status.freshness(c.a.last_date, today)
    stale = age.stale and not ss.end_sel
    facts = [(tr("Latest clear image", "آخر صورة صافية"), ltr(c.a.last_date) + ("" if demo else " · " + days_ago(age.age_days)), ""),
             (L("period", ar), f"{ltr(c.start)} – {ltr(c.end)}", "opt"), (tr("Clear dates", "تواريخ صافية"), f"{len(c.a.dates)}", "opt")]
chip = class_chip(c.site["data_class"] if c.a is not None else "UNAVAILABLE")
status_slot.markdown(f"<div class='statusbar'>{chip}" + "".join(
    f"<div class='fact {x}'><span class='lbl'>{a}:</span><span class='val'>{b}</span></div>" for a, b, x in facts) + "</div>", unsafe_allow_html=True)

if error is not None:
    try:  # keep the failure in the processing log; the page already says the data are unavailable
        ops.record_job(store, user["ws"], c.site["id"], "failed",
                       status.classify_failure(error) if isinstance(error, Exception) else "not configured")
    except Exception as exc:  # noqa: BLE001
        log.warning("processing log not written: %s", exc)
    md(f"<div class='databadge unavailable'>{esc(core.failure_message(error))} "
       f"{tr('No simulated values are shown in their place.', 'لا تُعرض قيم محاكاة بدلًا منها.')}</div>")
    if st.button(tr("Try again", "إعادة المحاولة"), key="b_retry", icon=":material/refresh:"):
        st.cache_data.clear()
        st.rerun()
elif demo:
    md("<div class='databadge demo'>" + tr("Demonstration site: every value here is simulated. It is not a real place and not a result.",
                                           "موقع توضيحي: كل القيم هنا محاكاة، وليس مكانًا حقيقيًا ولا نتيجة فعلية.") + "</div>")
elif stale:
    md("<div class='databadge demo'>" + tr("The latest clear image is old. Conditions may have changed since.",
                                           "أحدث صورة صافية قديمة، وربما تغيرت الأوضاع بعدها.") + "</div>")

if c.a is not None:
    if all(ss[k] == v for k, v in DEFAULTS.items()):
        # alerts come only from the standard analysis of the latest data, never from exploring other periods
        try:
            res = c.a.results
            ops.sync_alerts(store, user["ws"], c.site, res, c.a.inside)
            ops.record_observation(store, user["ws"], c.site, res, c.a.last_date)
            ops.record_job(store, user["ws"], c.site["id"], "succeeded", f"{c.a.last_date} ({len(c.a.dates)})")
            snap = next((e for e in core.records(c, "event") if e.get("action") == "analysis"), None)
            cur = {"last_date": c.a.last_date, "high": sum(r["category"] == "HIGH" for r in res), "review": sum(r["category"] == "REVIEW" for r in res)}
            if not snap or any(snap.get(k) != v for k, v in cur.items()):
                store.put(user["ws"], "event", {"id": f"snap-{c.site['id']}", "action": "analysis", "actor": "system", "site_id": c.site["id"], **cur})
            c.memo.clear()
        except Exception as exc:  # noqa: BLE001
            log.exception("alert sync failed: %s", exc)
            st.warning(tr("Alerts could not be updated. The analysis below is still valid.", "تعذّر تحديث التنبيهات، وما زال التحليل أدناه صالحًا."))
    else:
        x, y = st.columns([5, 1], vertical_alignment="center")
        with x:
            md("<div class='databadge info'>" + tr("You are exploring a custom period or baseline. Alerts are not created or changed from this view.",
                                                   "أنت تستعرض فترة أو خط أساس مخصصًا. لا تُنشأ التنبيهات ولا تتغير من هذا العرض.") + "</div>")
        if y.button(tr("Back to latest", "العودة إلى الأحدث"), key="b_reset", width="stretch"):
            ss.update(DEFAULTS)
            st.rerun()

if temporary:
    md("<div class='databadge demo'>" + tr("Permanent storage is not set up yet: records entered now are temporary and are lost when the app restarts.",
                                           "لم يُهيّأ التخزين الدائم بعد: السجلات المدخلة الآن مؤقتة وتُفقد عند إعادة تشغيل التطبيق.") + "</div>")

if "_flash" in ss:
    msg, icon = ss.pop("_flash")
    st.success(msg, icon=icon)

# ---------------------------------------------------------------------------------------------- navigation + page
with st.container(key="shell"):
    nav, body = st.columns([1, 4], gap="medium")
    with nav, st.container(key="nav"):
        for g, names in GROUPS.items():
            md(f"<div class='nav-group'>{names[1 if ar else 0]}</div>")
            for pid, (en, arabic, icon, _, grp) in PAGES.items():
                if grp == g:
                    st.button(arabic if ar else en, key=f"nav_{pid}", icon=f":material/{icon}:", type="primary" if pid == ss.page else "tertiary",
                              width="stretch", on_click=core.go, args=(pid,))
    with body, st.container(key="page_body"):
        PAGES[ss.page][3](c)
        credit = "" if demo else tr("<br>Contains modified Copernicus Sentinel data and USGS Landsat data.",
                                    "<br>يتضمن بيانات معدلة من Copernicus Sentinel وبيانات Landsat من USGS.")
        md(f"<div class='footer'><b>{brand.NAME_AR} · {brand.NAME_EN}</b> · {brand.TAGLINE_AR if ar else brand.TAGLINE_EN}<br>"
           + tr("Satellite alerts are preliminary signals for inspection, not a diagnosis. The field specialist decides.",
                "التنبيهات الفضائية إشارات أولية للفحص وليست تشخيصًا، والقرار للمختص الميداني.") + f"{credit}</div>")
