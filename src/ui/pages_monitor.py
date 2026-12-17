"""Monitoring pages: executive overview, sites and projects, interactive map, vegetation and environmental analysis."""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import streamlit as st

from .. import ops, priority, sites, service
from ..brand import PALETTE
from ..labels import L
from . import visuals
from .core import (Ctx, attempt, can, cat_pill, class_chip, empty, esc, field_list, go, md, note, num, pct, pick_zone, records, rich, section,
                   table, tiles, title, weather_context, zone_result)
from .i18n import is_ar, ltr, tr
from .styles import CAT


# ------------------------------------------------------------------------------------------------ shared pieces
def zone_card(c: Ctx, r: dict, reasons: bool = True) -> None:
    ar = is_ar()
    why = "<ul class='why'>" + "".join(f"<li>{rich(priority.reason_text(x, ar))}</li>" for x in r["reasons"]) + "</ul>" if reasons else ""
    score = f"<span>{tr('Score', 'الدرجة')} {ltr(str(r['score']) + '/100')}</span>" if r["score"] is not None else ""
    md(f"<div class='zone-card {r['category']}'><div class='top'><span class='z'>{tr('Zone', 'النطاق')} {r['zone_id']}</span>{cat_pill(r['category'])}{score}"
       f"<span class='muted'>{tr('Data strength', 'قوة البيانات')}: {L('conf_' + r['confidence'], ar)}</span></div>"
       f"<div class='s'>{rich(priority.headline(r, ar))}</div>{why}</div>")


def need_analysis(c: Ctx) -> bool:
    """True when results exist; otherwise explain (never shows simulated values instead)."""
    if c.a is not None:
        return True
    empty(tr("This page needs satellite results, and they are unavailable for this site and period. No substitute values are shown. Try another period.",
             "تحتاج هذه الصفحة إلى نتائج الأقمار الصناعية، وهي غير متاحة لهذا الموقع والفترة. لا تُعرض أي قيم بديلة. جرّب فترة أخرى."))
    return False


def demo_loader(c: Ctx, key: str) -> None:
    """Opt-in example records, only on the simulated site."""
    if c.site["kind"] != "demo" or c.a is None or not can(c, "tasks") or records(c, "task"):
        return
    note(tr("This demonstration site has no field records yet. You can work through the steps yourself, or load clearly labelled example records.",
            "لا توجد سجلات ميدانية في هذا الموقع التوضيحي بعد. يمكنك تنفيذ الخطوات بنفسك أو تحميل سجلات مثال موضحة بأنها تجريبية."))
    if st.button(tr("Load example field records (simulated)", "تحميل سجلات ميدانية للمثال (محاكاة)"), key=key, icon=":material/science:"):
        attempt(lambda: ops.load_demo_scenario(c.store, c.user["ws"], c.site, records(c, "alert"), c.a.results, is_ar()),
                tr("Example records loaded. All of them are marked as simulated.", "حُمّلت سجلات المثال، وكلها مصنّفة بيانات محاكاة."))


# ------------------------------------------------------------------------------------------------ 1. overview
FLOW = [  # (en, ar, en detail, ar detail, state)
    ("Acquire satellite data", "جلب البيانات الفضائية", "Sentinel-2 and Landsat 8/9 through Google Earth Engine", "Sentinel-2 وLandsat 8/9 عبر Google Earth Engine", "ok"),
    ("Check quality", "فحص الجودة", "Cloud, shadow and coverage filter per zone", "استبعاد الغيوم والظلال وفحص تغطية كل نطاق", "ok"),
    ("Measure change", "قياس التغير", "NDVI, NDRE, NDMI and LST against each zone's own history", "NDVI وNDRE وNDMI وLST مقارنةً بسجل كل نطاق", "ok"),
    ("Prioritise and explain", "ترتيب الأولويات وتفسيرها", "Severity, persistence, agreement and site importance", "الشدة والاستمرار وتوافق المؤشرات وأهمية الموقع", "ok"),
    ("Show on the map", "العرض على الخريطة", "Where to start, with the reason for each zone", "من أين نبدأ، مع سبب كل نطاق", "ok"),
    ("Assign a field task", "إسناد مهمة ميدانية", "Alert, inspector, due date and instructions", "التنبيه والمفتش وتاريخ الاستحقاق والتعليمات", "ok"),
    ("Record and verify", "تسجيل النتيجة والتحقق", "The specialist confirms or rejects the alert", "يؤكد المختص التنبيه أو ينفيه", "ok"),
    ("Measure impact", "قياس الأثر", "Accuracy and time saved in an 8-week field trial", "الدقة وتوفير الوقت في تجربة ميدانية لمدة 8 أسابيع", "wait"),
]


def overview(c: Ctx) -> None:
    ar = is_ar()
    title(tr("Where should the field team go first, and why?", "من أين يبدأ الفريق الميداني، ولماذا؟"),
          tr("Large planting sites cannot be inspected everywhere every week. SATRA compares each zone with its own satellite history, ranks the zones that "
             "changed, and follows the inspection until a specialist confirms or rejects the alert. It serves environmental authorities, municipalities, "
             "afforestation project owners, operators and field teams.",
             "لا يمكن فحص مواقع التشجير الواسعة كاملةً كل أسبوع. تقارن ساترا كل نطاق بسجله الفضائي السابق، وترتّب النطاقات التي تغيرت، ثم تتابع الفحص حتى يؤكد المختص "
             "التنبيه أو ينفيه. وهي موجّهة للجهات البيئية والأمانات والبلديات وملاك مشاريع التشجير ومشغّليها والفرق الميدانية."))
    alerts, tasks, ins = records(c, "alert"), records(c, "task"), records(c, "inspection")
    k = ops.kpis(alerts, tasks, ins)
    if c.a is None:
        need_analysis(c)
    else:
        open_z = {a["zone_id"] for a in alerts if a["status"] != "closed"}
        first = next((r for r in c.a.results if r["category"] in ("HIGH", "REVIEW") and (not alerts or r["zone_id"] in open_z)), None)
        left, right = st.columns([3, 2], gap="medium")
        with left:
            section(tr("First zone to inspect", "أول نطاق للفحص"))
            if first:
                zone_card(c, first)
                b1, b2 = st.columns(2)
                b1.button(tr("Show on the map", "عرض على الخريطة"), key="ov_map", icon=":material/map:", width="stretch", on_click=go, args=("map",), kwargs={"zone": first["zone_id"]})
                b2.button(tr("Open its alert", "فتح التنبيه"), key="ov_alert", icon=":material/notifications:", type="primary", width="stretch", on_click=go, args=("alerts",), kwargs={"zone": first["zone_id"]})
            else:
                empty(tr("No open alert: no zone needs an inspection on current evidence.", "لا يوجد تنبيه مفتوح: لا يحتاج أي نطاق إلى فحص وفق الأدلة الحالية."))
        with right:
            section(tr("Vegetation trend, site median", "اتجاه الغطاء النباتي، وسيط الموقع"))
            visuals.trend(c.a.series[c.a.series.clear >= priority.MIN_CLEAR], "NDVI", None, height=255)
    demo_loader(c, "ov_demo")

    section(tr("This site now", "الموقع الآن"))
    mins = lambda v: "—" if v is None else f"{v:.0f}" if v < 600 else f"{v / 60:.0f} h"  # noqa: E731
    real_sites = [s for s in c.sites if s["kind"] != "demo"]
    org = c.user.get("source") == "database"
    tiles([(len(real_sites), tr("Registered sites", "المواقع المسجلة") if org else tr("Sites with real satellite data", "مواقع ببيانات فضائية حقيقية")), (16 if c.a is not None else "—", tr("Monitored zones at this site", "النطاقات المتابعة في الموقع")),
           (k["active_alerts"], L("k_active_alerts", ar), "REVIEW"), (k["high_alerts"], L("k_high_alerts", ar), "HIGH"),
           (k["pending_tasks"], L("k_pending_tasks", ar)), (k["inspections"], L("k_inspections", ar)),
           (k["awaiting_verification"], L("k_awaiting_verification", ar)), (k["confirmed"], L("k_confirmed", ar)), (k["false_positive"], L("k_false_positive", ar)), (k["missed"], L("k_missed", ar)),
           (mins(k["mean_decision_min"]), L("k_mean_decision_min", ar)), (mins(k["mean_inspection_min"]), L("k_mean_inspection_min", ar))])
    if c.site["kind"] == "demo":
        md(f"<div class='muted'>{tr('Counts are computed from simulated records on the demonstration site. The demonstration site is not counted as a monitored site.', 'الأعداد محسوبة من سجلات محاكاة في الموقع التوضيحي، ولا يُحتسب هذا الموقع ضمن المواقع المتابعة.')}</div>")
    else:
        md(f"<div class='muted'>{tr('Counts are computed from the records of this workspace. A dash means nothing has been measured yet.', 'الأعداد محسوبة من سجلات مساحة العمل هذه، والشَّرطة تعني أنه لم يُقَس شيء بعد.')}</div>")

    a, b, d = st.columns(3, gap="medium")
    act = [x for x in alerts if x["status"] != "closed"]
    with a:
        visuals.bars([(L("cat_" + x, ar), sum(y["evidence"]["category"] == x for y in act), CAT[x][0]) for x in ("HIGH", "REVIEW")], tr("Open alerts by priority", "التنبيهات المفتوحة حسب الأولوية"))
    with b:
        visuals.bars([(L("ts_" + s, ar), sum(t["status"] == s for t in tasks), PALETTE["teal"]) for s in ops.TASK_STATUS if any(t["status"] == s for t in tasks)] or [("", 0, "#fff")],
                     tr("Field tasks by status", "المهام الميدانية حسب الحالة"))
    with d:
        v = [i for i in ins if i["verified"]]
        visuals.bars([(L("out_" + o, ar), sum(i["outcome"] == o for i in v), PALETTE["navy"]) for o in ops.OUTCOMES if any(i["outcome"] == o for i in v)] or [("", 0, "#fff")],
                     tr("Verified inspection results", "نتائج الفحص المتحقق منها"))

    every_alert, every_task = records(c, "alert", None), records(c, "task", None)
    named = {s["id"]: sites.site_name(s, ar) for s in c.sites}
    left, right = st.columns(2, gap="medium")
    with left:
        section(tr("Recurring anomalies", "الأنماط المتكررة"))
        again = [x for x in ops.recurring(every_alert) if x[0] in named]
        if again:
            table([L("site", ar), L("zone", ar), tr("Alerts", "التنبيهات"), L("last_obs", ar)], [[named[s], z, str(n), d] for s, z, n, d in again[:10]])
        else:
            empty(tr("No zone has been alerted more than once.", "لم يُنبَّه عن أي نطاق أكثر من مرة."))
    with right:
        section(tr("Pending assignments by inspector", "المهام المعلقة حسب المفتش"))
        load = ops.workload([t for t in every_task if t["site_id"] in named], c.today.isoformat())
        if load:
            table([L("assignee", ar), tr("Open", "مفتوحة"), tr("Overdue", "المتأخرة")], [[n or tr("Not assigned", "غير مسندة"), str(o), str(late)] for n, o, late in load])
        else:
            empty(tr("No open task.", "لا توجد مهمة مفتوحة."))

    section(tr("Site comparison", "مقارنة المواقع"))
    snaps = {e["site_id"]: e for e in records(c, "event", None) if e.get("action") == "analysis"}
    all_a, all_i = records(c, "alert", None), records(c, "inspection", None)
    rows = []
    for s in c.sites:
        n = snaps.get(s["id"])
        mine = [x for x in all_i if x["site_id"] == s["id"]]
        rows.append([esc(sites.site_name(s, ar)), class_chip(s["data_class"], True), esc(n["last_date"]) if n else tr("not analysed yet", "لم يُحلل بعد"),
                     str(n["high"]) if n else "—", str(n["review"]) if n else "—", str(sum(x["site_id"] == s["id"] and x["status"] != "closed" for x in all_a)),
                     ltr(f"{sum(x['verified'] for x in mine)} / {len(mine)}")])
    table([L("site", ar), L("data_class", ar), L("last_obs", ar), L("cat_HIGH", ar), L("cat_REVIEW", ar), L("k_active_alerts", ar), tr("Verified / inspected", "متحقق / مفحوص")], rows, raw=(0, 1, 6))

    if org or not any(s["kind"] == "demo" for s in c.sites):  # presentation material belongs to the demonstration only
        return
    section(tr("How it works", "كيف تعمل المنصة"))
    st_txt = {"ok": ("ok", tr("Implemented", "منفّذ")), "wait": ("wait", tr("Tool ready, results need a field trial", "الأداة جاهزة والنتائج تنتظر التجربة"))}
    md("<ol class='flow'>" + "".join(f"<li><b>{esc(x[1] if ar else x[0])}</b><small>{esc(x[3] if ar else x[2])}</small><span class='chip {st_txt[x[4]][0]}'>{st_txt[x[4]][1]}</span></li>" for x in FLOW) + "</ol>")
    done = [("Real Sentinel-2 and Landsat analysis on test scenes in the Hail region", "تحليل حقيقي لبيانات Sentinel-2 وLandsat على مشاهد اختبار في منطقة حائل"),
            ("Explained inspection priorities for 16 zones per site", "أولويات فحص مفسَّرة لـ 16 نطاقًا في كل موقع"),
            ("Alerts, tasks, inspections, verification and reports", "التنبيهات والمهام والفحوص والتحقق والتقارير")]
    todo = [("The method on an actual afforestation site, with its owner's approval", "تجربة المنهجية على موقع تشجير فعلي بموافقة مالكه"),
            ("Agreement with specialists: target of at least 80%, not yet measured", "التوافق مع المختصين: المستهدف 80% على الأقل، ولم يُقَس بعد"),
            ("Time saved: targets of 30% and 25%, not yet measured", "الوقت الموفَّر: المستهدف 30% و25%، ولم يُقَس بعد")]
    li = lambda xs: "".join(f"<li>{esc(x[1] if ar else x[0])}</li>" for x in xs)  # noqa: E731
    md(f"<div class='two' style='margin-top:12px'><div><b>{tr('Working in this prototype', 'يعمل في هذا النموذج')}</b><ul>{li(done)}</ul></div>"
       f"<div><b>{tr('Still needs field validation', 'ما زال يحتاج إلى تحقق ميداني')}</b><ul>{li(todo)}</ul></div></div>")


# ------------------------------------------------------------------------------------------------ 2. sites
def sites_page(c: Ctx) -> None:
    ar = is_ar()
    title(tr("Sites and projects", "المواقع والمشاريع"), tr("Each site states what its data and its boundary really are.", "يوضح كل موقع حقيقة بياناته وحدوده."))
    proj = {"demo": tr("Demonstration", "عرض توضيحي"), "test": tr("Method testing", "اختبار المنهجية")}
    rows = []
    for s in c.sites:
        loc = "—" if s["kind"] == "demo" else ltr(f"{s['lat']:.3f}°N, {s['lon']:.3f}°E")
        bnd = tr("Supplied by the user", "أدخلها المستخدم") if s.get("boundary") else tr("None: analysis square only", "لا توجد: مربع تحليل فقط")
        rows.append([esc(sites.site_name(s, ar)), class_chip(s["data_class"], True), esc(proj.get(s["project"], s["project"])), esc(sites.VEG_TYPES[s["veg_type"]][1 if ar else 0]),
                     loc, f"{sites.area_km2(s):.1f} km²", bnd])
    table([L("site", ar), L("data_class", ar), tr("Project", "المشروع"), tr("Vegetation type", "نوع الغطاء"), tr("Centre", "المركز"), tr("Area", "المساحة"), tr("Boundary", "الحدود")], rows, raw=(0, 1, 4))
    if any(x["kind"] == "scene" for x in c.sites):
        note(tr("The Hail scenes are real imagery of irrigated farmland used to test the method. They are not afforestation projects, customers or partners of SATRA.",
                "مشاهد حائل صور حقيقية لأراضٍ زراعية مروية لاختبار المنهجية، وليست مشاريع تشجير ولا عملاء أو شركاء لساترا."))
    if not can(c, "sites"):
        st.caption(tr("Your role can view sites but not change them.", "يتيح دورك عرض المواقع دون تعديلها."))
        return
    section(tr("Importance of the selected site", "أهمية الموقع المحدد"))
    st.caption(tr("Importance is one of the official priority factors. It multiplies the score (low 0.9, normal 1.0, high 1.15) and never hides the evidence.",
                  "الأهمية أحد عوامل الأولوية الرسمية، وتُضرب في الدرجة (منخفضة 0.9، عادية 1.0، عالية 1.15) ولا تخفي الأدلة."))
    with st.form("f_importance", border=True):
        x, y = st.columns(2)
        opts = ["low", "normal", "high"]
        lab = {"low": tr("Low", "منخفضة"), "normal": tr("Normal", "عادية"), "high": tr("High", "عالية")}
        imp = x.selectbox(tr("Site importance", "أهمية الموقع"), opts, index=opts.index(c.site.get("importance", "normal")), format_func=lab.get)
        zh = y.multiselect(tr("Zones of high importance", "نطاقات عالية الأهمية"), list(sites.grid(c.site).zone_id), default=c.site.get("zones_high") or [], placeholder=tr("None", "لا يوجد"))
        if st.form_submit_button(tr("Save importance", "حفظ الأهمية")):
            attempt(lambda: service.put(c.store, c.user, "site", {"id": "cfg-" + c.site["id"], "override_for": c.site["id"], "importance": imp, "zones_high": zh}),
                    tr("Importance saved. Priorities were recalculated.", "حُفظت الأهمية وأُعيد حساب الأولويات."))

    add_site_form(c)


def add_site_form(c: Ctx) -> None:
    ar = is_ar()
    section(tr("Add a site", "إضافة موقع"))
    st.caption(tr("Enter only sites you are allowed to monitor. Coordinates and boundaries are stored in this workspace and shown as user-supplied.",
                  "أدخل فقط المواقع المصرّح لك بمتابعتها. تُحفظ الإحداثيات والحدود في مساحة العمل هذه وتظهر على أنها مدخلة من المستخدم."))
    with st.form("f_site", border=True):
        x, y = st.columns(2)
        name = x.text_input(tr("Site name", "اسم الموقع"), max_chars=80)
        project = y.text_input(tr("Project or owner (optional)", "المشروع أو المالك (اختياري)"), max_chars=80)
        lat = x.number_input(tr("Latitude", "خط العرض"), value=None, format="%.5f", placeholder="27.50000")
        lon = y.number_input(tr("Longitude", "خط الطول"), value=None, format="%.5f", placeholder="41.70000")
        half = x.number_input(tr("Half side of the analysis square (km)", "نصف ضلع مربع التحليل (كم)"), 0.2, 5.0, 1.0, 0.1, format="%.1f")
        veg = y.selectbox(tr("Vegetation type", "نوع الغطاء النباتي"), [v for v in sites.VEG_TYPES], format_func=lambda v: sites.VEG_TYPES[v][1 if ar else 0])
        up = st.file_uploader(tr("Actual boundary as GeoJSON polygon (optional; replaces coordinates and size)", "الحدود الفعلية بصيغة GeoJSON (اختياري؛ تحل محل الإحداثيات والمساحة)"), type=["geojson", "json"])
        if st.form_submit_button(tr("Add site", "إضافة الموقع"), type="primary"):
            rec = {"name": name.strip(), "project": project.strip() or "—", "lat": lat, "lon": lon, "half_km": half, "veg_type": veg, "importance": "normal", "boundary": None}
            try:
                if up is not None:
                    ring, centre = sites.parse_boundary(up.getvalue().decode("utf-8"))
                    rec.update(centre, boundary=ring)
                errs = sites.validate_site(rec)
            except Exception:  # noqa: BLE001 -- any malformed file
                st.error(tr("The boundary file is not a valid GeoJSON polygon.", "ملف الحدود ليس مضلع GeoJSON صالحًا."))
                return
            if errs:
                st.error(tr("Not saved. Please check: ", "لم يُحفظ. يُرجى مراجعة: ") + field_list(errs))
            else:
                attempt(lambda: st.session_state.update(_open_site=service.put(c.store, c.user, "site", rec)["id"]), tr("Site added.", "أُضيف الموقع."))


# ------------------------------------------------------------------------------------------------ 3. map
def map_page(c: Ctx) -> None:
    ar = is_ar()
    title(tr("Monitoring map", "خريطة المتابعة"), tr("Select a cell to see why it has its priority and what happens next.", "اختر خلية لمعرفة سبب أولويتها والخطوة التالية."))
    if not need_analysis(c):
        return
    layers = {"priority": tr("Inspection priority", "أولوية الفحص"), "NDVI": tr("NDVI – greenness", "NDVI – الخضرة"), "NDRE": tr("NDRE – red edge", "NDRE – الحافة الحمراء"),
              "NDMI": tr("NDMI – canopy moisture", "NDMI – رطوبة الغطاء"), "LST": tr("LST – surface temperature", "LST – حرارة السطح")}
    x, y, z = st.columns([2, 2, 3])
    layer = x.selectbox(tr("Layer", "الطبقة"), list(layers), format_func=layers.get, key=f"m_layer_{ar}")
    dates = list(reversed(c.a.lst_dates if layer == "LST" else c.a.dates))
    if not dates:
        note(tr("No Landsat temperature observation in this period.", "لا توجد ملاحظة حرارة من Landsat في هذه الفترة."))
        return
    date = y.selectbox(tr("Image date", "تاريخ الصورة"), dates if layer != "priority" else dates[:1], key=f"m_date_{layer}_{ar}",
                       help=tr("Priorities always describe the latest clear image; indicators can be browsed by date.", "تصف الأولويات دائمًا أحدث صورة صافية، ويمكن تصفح المؤشرات حسب التاريخ."))
    show = z.multiselect(tr("Show categories", "عرض الفئات"), list(CAT), default=list(CAT), format_func=lambda k: L("cat_" + k, ar), key=f"m_cat_{ar}", placeholder=tr("None", "لا يوجد"))
    img = st.toggle(tr("Satellite image of this date", "الصورة الفضائية لهذا التاريخ") if c.site["kind"] != "demo" else tr("Simulated image of this date", "صورة محاكاة لهذا التاريخ"), key="m_img",
                    value=False, disabled=layer == "LST")
    tasks = records(c, "task")
    left, right = st.columns([3, 2], gap="medium")
    with left:
        visuals.site_map(c, layer, date, img and layer != "LST", set(show), {t["zone_id"] for t in tasks if t["status"] in ops.OPEN_TASK})
        visuals.legend(c, layer)
        if c.site["kind"] == "demo":
            st.caption(tr("Simulated site: it has no real location, so no background map or coordinates are shown.", "موقع محاكاة: ليس له مكان حقيقي، لذلك لا تظهر خلفية خريطة أو إحداثيات."))
    with right:
        zid = pick_zone(c, "map")
        r = zone_result(c, zid)
        zone_card(c, r)
        zr = c.a.zones.set_index("zone_id").loc[zid]
        ins = [i for i in records(c, "inspection") if i["zone_id"] == zid]
        t = next((t for t in tasks if t["zone_id"] == zid), None)
        last = (L("out_" + ins[0]["outcome"], ar) + (" ✓" if ins[0]["verified"] else f" ({L('awaiting', ar)})")) if ins else tr("Not inspected", "لم يُفحص")
        centre = "—" if c.site["kind"] == "demo" else ltr(f"{(zr.min_lat + zr.max_lat) / 2:.4f}, {(zr.min_lon + zr.max_lon) / 2:.4f}")
        f = [(tr("Cell centre", "مركز الخلية"), centre), (L("last_obs", ar), ltr(r["last_date"] or "—")), (tr("Latest inspection", "آخر فحص"), esc(last)),
             (tr("Task", "المهمة"), esc(L("ts_" + t["status"], ar)) if t else tr("No task yet", "لا توجد بعد")), (L("assignee", ar), esc(t["assignee"] or "—") if t else "—")]
        f += [(i, ltr(num(r['indicators'].get(i, {}).get('now', np.nan)))) for i in priority.INDICATORS] + [("LST", ltr(num(r["lst"]["now"], 1, suffix=" °C")))]
        md("<div class='facts'>" + "".join(f"<div><span>{a}</span><b>{b}</b></div>" for a, b in f) + "</div>")
        note(tr("Next action: ", "الإجراء التالي: ") + priority.action_text(r["category"], ar))
        b1, b2 = st.columns(2)
        b1.button(tr("Indicator history", "سجل المؤشرات"), key="mp_an", icon=":material/show_chart:", width="stretch", on_click=go, args=("analysis",))
        if t and t["status"] in ops.OPEN_TASK:
            b2.button(tr("Open its task", "فتح المهمة"), key="mp_tk", icon=":material/assignment:", type="primary", width="stretch", on_click=go, args=("tasks",), kwargs={"task_id": t["id"]})
        elif ins:
            b2.button(tr("Open its inspection", "فتح سجل الفحص"), key="mp_rc", icon=":material/fact_check:", type="primary", width="stretch", on_click=go, args=("records",), kwargs={"task_id": ins[0]["task_id"]})
        elif r["category"] in ("HIGH", "REVIEW"):
            b2.button(tr("Open its alert", "فتح التنبيه"), key="mp_al", icon=":material/notifications:", type="primary", width="stretch", on_click=go, args=("alerts",))


# ------------------------------------------------------------------------------------------------ 4. analysis
def interpretation(ind: str, drop: float, ar: bool) -> str:
    """Hedged reading of one indicator's change against its own baseline."""
    if not np.isfinite(drop):
        return "بيانات غير كافية للمقارنة" if ar else "Not enough data to compare"
    n = priority.NOTABLE[ind]
    what = {"NDVI": ("green cover", "الغطاء الأخضر"), "NDRE": ("red-edge response", "استجابة الحافة الحمراء"), "NDMI": ("canopy moisture signal", "إشارة رطوبة الغطاء النباتي")}[ind][1 if ar else 0]
    if drop >= n:
        return f"تراجع في {what} يستحق التحقق؛ السبب غير معروف" if ar else f"Decline in {what}, worth checking; cause unknown"
    if drop <= -n:
        return f"ارتفاع في {what} عن المعتاد" if ar else f"Increase in {what} above its usual level"
    return "ضمن التباين المعتاد لهذا النطاق" if ar else "Within this zone's ordinary variation"


def settings(c: Ctx) -> None:
    """Analysis period controls (shared by all monitoring pages)."""
    s = st.session_state
    with st.container(border=True, key="card_settings"):
        x, y, z, w = st.columns([3, 3, 3, 2], vertical_alignment="bottom")
        limit = c.today
        end = x.date_input(tr("End of period", "نهاية الفترة"), value=min(c.end, limit), min_value=limit - dt.timedelta(days=1095), max_value=limit, format="YYYY-MM-DD", key=f"s_end_{c.site['id']}_{c.end}")
        days = [90, 150, 240, 365]
        n = y.selectbox(tr("Length of period", "طول الفترة"), days, index=days.index(s.days), key=f"s_days_{is_ar()}", format_func=lambda d: tr(f"{d} days", f"{d} يومًا"))
        bl = [30, 60, 90]
        b = z.selectbox(tr("Comparison (baseline) period", "فترة المقارنة (خط الأساس)"), bl, index=bl.index(s.base), key=f"s_base_{is_ar()}", format_func=lambda d: tr(f"{d} days", f"{d} يومًا"),
                        help=tr("Recent images are compared with this many days, ending 15 days before the latest image.", "تُقارن الصور الحديثة بهذا العدد من الأيام المنتهية قبل أحدث صورة بـ 15 يومًا."))
        if w.button(tr("Apply", "تطبيق"), key="s_apply", type="primary", width="stretch"):
            s.update(days=n, base=b, end_sel=None if end >= limit else end.isoformat())
            st.rerun()


def analysis_page(c: Ctx) -> None:
    ar = is_ar()
    title(tr("Vegetation and environmental analysis", "تحليل الغطاء النباتي والمؤشرات البيئية"), tr("Every value is compared with the same zone's own history.", "تُقارن كل قيمة بسجل النطاق نفسه."))
    settings(c)
    if not need_analysis(c):
        return
    x, y, z = st.columns([3, 3, 3])
    with x:
        zid = pick_zone(c, "an")
    sat = y.selectbox(tr("Satellite source", "المصدر الفضائي"), ["S2", "L89"], format_func={"S2": "Sentinel-2 L2A", "L89": "Landsat 8/9"}.get, key="an_sat")
    ind = z.selectbox(tr("Indicator", "المؤشر"), list(priority.INDICATORS) if sat == "S2" else ["LST"], key=f"an_ind_{sat}")
    r = zone_result(c, zid)
    zone_card(c, r)
    b = r["indicators"].get(ind, {}).get("baseline", np.nan) if ind != "LST" else np.nan
    if ind == "LST" and c.a.lst.empty:
        empty(tr("No cloud-free Landsat temperature observation in this period.", "لا توجد ملاحظة حرارة صافية من Landsat في هذه الفترة."))
    else:
        ser = c.a.lst if ind == "LST" else c.a.series[c.a.series.clear >= priority.MIN_CLEAR]
        section(f"{ind} · {tr('zone', 'النطاق')} {zid}")
        visuals.trend(ser, ind, zid, (b, r["baseline_from"], r["baseline_to"]) if r["baseline_from"] else None, height=300)
        if np.isfinite(b):
            st.caption(tr("Dashed line: the zone's baseline median. Shaded: the baseline period.", "الخط المتقطع: وسيط خط الأساس للنطاق. المنطقة المظللة: فترة خط الأساس."))

    section(tr("Current values", "القيم الحالية"))
    zs = c.a.series[(c.a.series.zone_id == zid) & (c.a.series.clear >= priority.MIN_CLEAR)]
    q = pct(float(zs.clear.iloc[-1])) if not zs.empty else "—"
    demo = c.site["kind"] == "demo"
    rows = []
    for i in priority.INDICATORS:
        v = r["indicators"].get(i)
        if not v:
            rows.append([i, *["—"] * 8])
            continue
        tail = zs[i].dropna().tail(priority.RECENT_N)
        d = tail.iloc[-1] - tail.iloc[0] if len(tail) > 1 else np.nan
        arrow = "—" if not np.isfinite(d) else tr("↓ falling", "↓ هابط") if d < -0.015 else tr("↑ rising", "↑ صاعد") if d > 0.015 else tr("→ steady", "← مستقر")
        rows.append([i, num(v["now"]), num(v["prev"]), num(v["now"] - v["prev"], sign=True), num(v["baseline"]), arrow, interpretation(i, v["drop"], ar),
                     (tr("Simulated", "محاكاة") if demo else "Sentinel-2") + " " + (r["last_date"] or ""), q])
    t = r["lst"]
    rows.append(["LST (°C)", num(t["now"], 1), num(t["prev"], 1), num(t["now"] - t["prev"], 1, sign=True), tr("offset ", "الفرق ") + num(t["offset_change"], 1, sign=True), "—",
                 tr("Supporting signal only; weather drives most of the change", "إشارة مساندة فقط؛ ومعظم التغير سببه الطقس"),
                 (tr("Simulated", "محاكاة") if demo else "Landsat 8/9") + " " + (t["date"] or "—"), tr("100 m", "100 م")])
    table([tr("Indicator", "المؤشر"), tr("Current", "الحالي"), tr("Previous", "السابق"), tr("Change", "التغير"), L("baseline", ar), tr("Last images", "آخر الصور"), tr("Interpretation", "التفسير"),
           tr("Source and date", "المصدر والتاريخ"), tr("Clear pixels", "بكسلات صافية")], rows)

    if r["score"] is not None:
        section(tr("How the priority score is built", "كيف تُحسب درجة الأولوية"))
        md(visuals.score_bars(r) + f"<div class='muted'>{tr('Importance factor', 'معامل الأهمية')}: {ltr(priority.IMPORTANCE[r['importance']])}. "
           + tr("The score orders zones for inspection. It is not a probability or an accuracy figure.", "الدرجة لترتيب النطاقات للفحص، وليست احتمالًا ولا رقم دقة.") + "</div>")
    w = weather_context(c)
    if w:
        section(tr("Weather context", "سياق الطقس"))
        md(f"<div class='muted'>{tr('ERA5-Land reanalysis, about 11 km grid', 'إعادة تحليل ERA5-Land، شبكة نحو 11 كم')} ({ltr(w['first_date'])} – {ltr(w['last_date'])}): "
           f"{tr('mean daily maximum', 'متوسط العظمى اليومية')} {ltr(num(w['tmax_mean'], 1) + ' °C')}, {tr('rain', 'الأمطار')} {ltr(num(w['precip_sum'], 1) + ' mm')}. "
           f"{tr('Context only; not used in the score.', 'للسياق فقط ولا يدخل في الدرجة.')}</div>")
    section(tr("Read these values carefully", "اقرأ هذه القيم بحذر"))
    md("<ul class='why'>" + "".join(f"<li>{rich(L(f'lim_{i}', ar))}</li>" for i in (2, 3, 4, 6)) + "</ul>")
    md(f"<div class='muted'>{tr('Number of clear dates in this period', 'عدد التواريخ الصافية في هذه الفترة')}: {len(c.a.dates)} / {c.a.n_raw + len(c.a.hazy)}. "
       + (f"{tr('Excluded as residual haze', 'مستبعدة لبقايا غبار أو ضباب')}: {', '.join(ltr(x) for x in c.a.hazy)}. " if c.a.hazy else "") +
       f"{tr('Latest observation', 'آخر ملاحظة')}: {ltr(pd.Timestamp(c.a.last_date).date())}.</div>")
