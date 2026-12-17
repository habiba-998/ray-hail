"""Shared building blocks of the interface: cached data access, the per-run context, and small HTML components."""
from __future__ import annotations

import datetime as dt
import html
import logging
import re
from types import SimpleNamespace

import numpy as np
import pandas as pd
import streamlit as st

from .. import access, data_acquisition as gee, ml, ops, priority, sites, status, weather
from ..demo_data import DemoAfforestation
from ..labels import CLASS, L
from .i18n import is_ar, ltr, tr

log = logging.getLogger("satra")
Ctx = SimpleNamespace
MAX_CLOUD = 60  # granule filter only; every zone observation is additionally tested for its own cloud-free share
ICON = {"HIGH": "‼", "REVIEW": "!", "NORMAL": "✓", "NO_VEG": "–", "NO_DATA": "?"}


# ---------------------------------------------------------------------------------------------- cached data access
_EE: dict = {}  # Earth Engine is a process-wide singleton: remember the credentials it was last initialised with


def ee_connect(project: str, sa_json: str | None) -> tuple[bool, str]:
    """Initialise Earth Engine once per (project, credentials); failures are retried on the next run."""
    key = (project or None, sa_json)
    if not (_EE.get("key") == key and _EE.get("ok")):
        ok, msg = gee.init_earth_engine(project or None, sa_json)
        _EE.update(key=key, ok=ok, msg=msg)
    return _EE["ok"], _EE["msg"]


@st.cache_resource(show_spinner=False)
def demo_site(bounds: tuple) -> DemoAfforestation:
    return DemoAfforestation(bounds)


@st.cache_data(ttl=3600, show_spinner=False, max_entries=24)
def ee_series(bounds, zones, start, end):
    return gee.zone_timeseries(bounds, zones, start, end, MAX_CLOUD)


@st.cache_data(ttl=3600, show_spinner=False, max_entries=24)
def ee_lst(bounds, zones, start, end):
    return gee.zone_lst_timeseries(bounds, zones, start, end)


@st.cache_data(ttl=3600, show_spinner=False, max_entries=24)
def ee_image(bounds, date):
    return gee.true_color_png(bounds, date)


@st.cache_data(ttl=3600, show_spinner=False, max_entries=24)
def ee_samples(bounds, date):
    return gee.pixel_samples(bounds, date)


@st.cache_data(ttl=3600, show_spinner=False, max_entries=24)
def ee_weather(lat, lon, start, end):
    return gee.weather(lat, lon, start, end)


def _unusual(samples: pd.DataFrame, zones: pd.DataFrame) -> tuple[dict, int]:
    """Isolation Forest share of unusual pixels per zone (secondary signal); {} when it cannot run."""
    try:
        pix, _ = ml.isolation_forest(samples)
        return (ml.anomaly_share_by_zone(pix, zones).dropna().to_dict(), len(pix)) if not pix.empty else ({}, 0)
    except Exception as exc:  # noqa: BLE001 -- secondary signal only
        log.warning("isolation forest skipped: %s", exc)
        return {}, 0


@st.cache_data(ttl=1800, show_spinner=False, max_entries=32)
def analyse(site: dict, start: dt.date, end: dt.date, baseline_days: int) -> Ctx:
    """Satellite series -> priority results for one site. Raises when real data cannot be retrieved."""
    zones, b = sites.grid(site), sites.bounds(site)
    if site["kind"] == "demo":
        d = demo_site(b)
        series, lst = d.zone_series(zones)
        series, lst = (x[(x.date >= pd.Timestamp(start)) & (x.date <= pd.Timestamp(end))] for x in (series, lst))
    else:
        z = zones.drop(columns="in_boundary").to_dict("records")
        stop = str(end + dt.timedelta(days=1))
        series, lst = ee_series(b, z, str(start), stop), ee_lst(b, z, str(start), stop)
    series, hazy = priority.drop_hazy_dates(series)
    ok = series[series.clear >= priority.MIN_CLEAR] if not series.empty else series
    counts = ok.groupby("date").zone_id.nunique() if not ok.empty else pd.Series(dtype=int)
    dates = [x.strftime("%Y-%m-%d") for x in counts[counts >= len(zones) / 2].index]
    if not dates:
        raise LookupError("no clear Sentinel-2 acquisition in the period")
    last = dates[-1]
    try:
        samples = demo_site(b).pixel_samples(last) if site["kind"] == "demo" else ee_samples(b, last)
    except Exception as exc:  # noqa: BLE001
        log.warning("pixel samples unavailable: %s", exc)
        samples = pd.DataFrame()
    share, n_pix = _unusual(samples, zones)
    inside = dict(zip(zones.zone_id, zones.in_boundary))
    results = priority.assess_site(series, lst, baseline_days=baseline_days, unusual_share=share, contamination=ml.IF_CONTAMINATION,
                                   importance={z: "high" if z in (site.get("zones_high") or []) else site.get("importance", "normal") for z in zones.zone_id},
                                   zone_ids=list(zones.zone_id))
    # provenance stored with every alert: where the numbers came from and when they were computed
    source = "Simulated series" if site["kind"] == "demo" else "Sentinel-2 L2A (Google Earth Engine)"
    stamp = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    for r in results:
        r.update(source=source, resolution_m=None if site["kind"] == "demo" else 20, processed_at=stamp)
    cloud = series.groupby("date").cloud.first().reindex(pd.to_datetime([last])).iloc[0] if "cloud" in series else np.nan
    return Ctx(zones=zones, bounds=b, series=series, lst=lst, dates=dates, last_date=last, results=results, inside=inside, n_pix=n_pix, hazy=hazy,
               n_raw=int(series.date.nunique()), cloud=None if cloud != cloud else float(cloud),
               clear=float(series[series.date == pd.Timestamp(last)].clear.mean()),
               lst_dates=sorted({x.strftime("%Y-%m-%d") for x in lst.date}) if not lst.empty else [])


def weather_context(c: Ctx) -> dict | None:
    if c.site["kind"] == "demo" or c.a is None:
        return None
    d = pd.Timestamp(c.a.last_date)
    try:
        return weather.summarize(ee_weather(c.site["lat"], c.site["lon"], str((d - pd.Timedelta(days=45)).date()), str((d + pd.Timedelta(days=1)).date())), c.a.last_date)
    except Exception as exc:  # noqa: BLE001 -- context only
        log.warning("weather unavailable: %s", exc)
        return None


# ---------------------------------------------------------------------------------------------- context helpers
def can(c: Ctx, action: str) -> bool:
    return access.can(c.user["role"], action)


def actor(c: Ctx) -> str:
    return c.user["name"] or (access.ROLES[c.user["role"]][1 if is_ar() else 0])


def records(c: Ctx, kind: str, site_id: str | None = "current") -> list[dict]:
    if kind not in c.memo:  # one read per kind and run; every successful write triggers a new run
        c.memo[kind] = c.store.list(c.user["ws"], kind)
    rows = c.memo[kind]
    sid = c.site["id"] if site_id == "current" else site_id
    return rows if sid is None else [r for r in rows if r.get("site_id") == sid]


def go(page: str, **state) -> None:
    """Button callback: open a page (and preselect a zone / record)."""
    st.session_state.page = page
    for k, v in state.items():
        st.session_state[k] = v


def flash(msg: str, icon: str = "✅") -> None:
    """Message that survives the rerun after an action."""
    st.session_state["_flash"] = (msg, icon)


ERRORS = {
    "alert_status": ("This alert has already been handled.", "سبق التعامل مع هذا التنبيه."),
    "alert_zone": ("The alert belongs to another zone.", "التنبيه يخص نطاقًا آخر."),
    "due_past": ("The due date is in the past.", "تاريخ الاستحقاق في الماضي."),
    "transition": ("This status change is not allowed.", "تغيير الحالة هذا غير مسموح."),
    "assignee": ("Enter the assigned inspector first.", "أدخل اسم المفتش المكلَّف أولًا."),
    "task_status": ("Assign the task before recording an inspection.", "أسند المهمة قبل تسجيل الفحص."),
    "outcome": ("This result does not fit the task type.", "هذه النتيجة لا تناسب نوع المهمة."),
    "specialist": ("Enter the specialist's name.", "أدخل اسم المختص."),
    "priority": ("Choose the urgency.", "اختر درجة الاستعجال."),
    "demo_only": ("Demonstration records can only be loaded on the demonstration site.", "لا تُحمَّل السجلات التوضيحية إلا على الموقع التوضيحي."),
    "forbidden": ("Your role does not allow this.", "لا يسمح دورك بهذا الإجراء."),
    "stale": ("Somebody changed this record in the meantime. The page now shows the latest version; check it and try again.", "عدّل شخص آخر هذا السجل للتو. تعرض الصفحة الآن أحدث نسخة؛ راجعها ثم أعد المحاولة."),
    "assignee_unknown": ("Choose a member of your organization.", "اختر أحد أعضاء منظمتك."),
    "not_yours": ("This task is assigned to someone else.", "هذه المهمة مسندة إلى شخص آخر."),
    "own_inspection": ("Another specialist must verify an inspection you submitted.", "يجب أن يتحقق مختص آخر من فحص أرسلته بنفسك."),
    "demo_loaded": ("This workspace already contains demonstration tasks.", "تحتوي مساحة العمل هذه على مهام توضيحية مسبقًا."),
}
FIELDS = {
    "inspector": ("inspector name", "اسم المفتش"), "condition": ("vegetation condition", "حالة الغطاء النباتي"), "finding": ("finding", "النتيجة الميدانية"),
    "observations": ("field observations (at least a short sentence)", "الملاحظات الميدانية (جملة قصيرة على الأقل)"),
    "causes": ("possible causes", "الأسباب المحتملة"), "time": ("start and end time (the end must be after the start)", "وقت البداية والنهاية (النهاية بعد البداية)"),
    "gps": ("GPS coordinates (both or none)", "إحداثيات الموقع (الاثنتان معًا أو تركهما)"), "name": ("name", "الاسم"),
    "coordinates": ("coordinates (decimal degrees, within Saudi Arabia)", "الإحداثيات (درجات عشرية داخل المملكة)"), "half_km": ("size", "المساحة"),
    "veg_type": ("vegetation type", "نوع الغطاء النباتي"), "action_taken": ("the action taken", "الإجراء المتخذ"), "dates": ("start and end dates", "تاريخا البداية والنهاية"), "participants": ("participants", "المشاركون"),
}


def field_list(codes: list[str]) -> str:
    return ("، " if is_ar() else ", ").join(FIELDS[x][1 if is_ar() else 0] for x in codes)


def attempt(fn, ok_msg: str) -> bool:
    """Run an operation; show a readable message on failure, rerun with a confirmation on success."""
    try:
        fn()
    except ops.OpsError as e:
        if e.args[0] == "invalid":
            st.error(tr("Not saved. Please check: ", "لم يُحفظ. يُرجى مراجعة: ") + field_list(e.args[1]))
        else:
            st.error(tr(*ERRORS[e.args[0]]))
        return False
    except Exception as exc:  # noqa: BLE001
        log.exception("operation failed: %s", exc)
        st.error(tr("Saving failed. Nothing was changed; please try again.", "تعذّر الحفظ ولم يتغير شيء. يُرجى المحاولة مرة أخرى."))
        return False
    flash(ok_msg)
    st.rerun()
    return True


# ---------------------------------------------------------------------------------------------- HTML components
def esc(s) -> str:
    return html.escape(str(s if s is not None else "—"))


def rich(s: str) -> str:
    """Escape text and keep dates / signed numbers left-to-right inside Arabic sentences."""
    return re.sub(r"\d{4}-\d\d-\d\d|(?<![\w.])-\d+(?:\.\d+)?", lambda m: ltr(m.group(0)), esc(s))


def md(s: str) -> None:
    st.markdown(s, unsafe_allow_html=True)


def title(text: str, sub: str = "") -> None:
    md(f"<div class='q' role='heading' aria-level='2'>{esc(text)}</div>" + (f"<div class='muted lead'>{esc(sub)}</div>" if sub else ""))


def section(text: str) -> None:
    md(f"<div class='section-title' role='heading' aria-level='3'>{esc(text)}</div>")


def note(text: str, kind: str = "") -> None:
    md(f"<div class='note-card {kind}'>{rich(text)}</div>")


def empty(text: str) -> None:
    md(f"<div class='empty'>{rich(text)}</div>")


def class_chip(data_class: str, short: bool = False) -> str:
    text = tr(*CLASS[data_class])
    return f"<span class='chip dc {data_class}'>{esc(text.split(' – ')[0] if short else text)}</span>"


def cat_pill(cat: str) -> str:
    return f"<span class='pill {cat}'>{ICON[cat]} {esc(L('cat_' + cat, is_ar()))}</span>"


def tiles(items: list[tuple]) -> None:
    """KPI tiles: (value, label[, accent class])."""
    md("<div class='kpis'>" + "".join(f"<div class='kpi {it[2] if len(it) > 2 else ''}'><div class='n'>{esc(it[0])}</div><div class='l'>{esc(it[1])}</div></div>"
                                      for it in items) + "</div>")


def table(head: list[str], rows: list[list], raw: tuple = ()) -> None:
    """Accessible HTML table that follows the interface direction. `raw`: column indexes that already contain HTML."""
    h = "".join(f"<th scope='col'>{esc(x)}</th>" for x in head)
    b = "".join("<tr>" + "".join(f"<td>{c if i in raw else rich(c)}</td>" for i, c in enumerate(r)) + "</tr>" for r in rows)
    md(f"<div class='tbl'><table class='ind-table'><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>")


def num(v, nd=2, sign=False, suffix="") -> str:
    return "—" if v is None or not np.isfinite(v) else f"{v:{'+' if sign else ''}.{nd}f}{suffix}"


def pct(v) -> str:
    return "—" if v is None or not np.isfinite(v) else f"{v:.0%}"


def zone_result(c: Ctx, zid: str) -> dict:
    return next(r for r in c.a.results if r["zone_id"] == zid)


def pick_zone(c: Ctx, key: str) -> str:
    ids = [r["zone_id"] for r in c.a.results]
    cur = st.session_state.get("zone")
    if cur not in ids:
        cur = st.session_state.zone = ids[0]
    cats = {r["zone_id"]: r["category"] for r in c.a.results}
    k = f"_z_{key}_{is_ar()}"
    st.session_state[k] = cur
    st.selectbox(L("zone", is_ar()), ids, key=k, format_func=lambda z: f"{z} – {L('cat_' + cats[z], is_ar())}",
                 on_change=lambda: st.session_state.update(zone=st.session_state[k]))
    return st.session_state.zone


def failure_message(exc: object) -> str:
    kind = status.classify_failure(exc)
    return tr({"auth": "The satellite service could not be reached (credentials or project settings are not valid).",
               "network": "The satellite service could not be reached because of a connection problem. Try again shortly.",
               "no_images": "There is no sufficiently clear satellite image of this site in the selected period (clouds or dust).",
               "other": "The satellite data for this site could not be loaded at the moment."}[kind],
              {"auth": "تعذّر الاتصال بخدمة الصور الفضائية (إعدادات الاعتماد أو المشروع غير صالحة).",
               "network": "تعذّر الوصول إلى خدمة الصور الفضائية بسبب مشكلة في الاتصال. حاول مرة أخرى بعد قليل.",
               "no_images": "لا توجد صورة فضائية صافية كافية لهذا الموقع في الفترة المحددة (غيوم أو غبار).",
               "other": "تعذّر تحميل البيانات الفضائية لهذا الموقع حاليًا."}[kind])
