"""Trial evaluation, reports and exports, data sources and technical information, administration."""
from __future__ import annotations

import datetime as dt

import streamlit as st

from .. import access, ops, priority, reports, service, sites
from ..labels import L
from .core import MAX_CLOUD, Ctx, actor, attempt, can, class_chip, empty, esc, field_list, log, md, note, num, pct, records, rich, section, table, tiles, title
from .i18n import is_ar, ltr, tr
from .pages_monitor import demo_loader, need_analysis

TARGET_NOTE = ("Target — to be validated through the proposed field trial.", "مستهدف — يُتحقق منه من خلال التجربة الميدانية المقترحة.")


# ------------------------------------------------------------------------------------------------ 8. trial
def trial_page(c: Ctx) -> None:
    ar = is_ar()
    title(tr("Field trial and impact", "التجربة الميدانية والأثر"), tr("An eight-week trial at one afforestation site, approved by its owner, will test whether SATRA's priorities are right and whether they save time.",
                                                                       "تجربة لمدة ثمانية أسابيع في موقع تشجير واحد بموافقة مالكه، لاختبار صحة أولويات ساترا وقدرتها على توفير الوقت."))
    trial = next(iter(records(c, "trial")), None)
    ins = records(c, "inspection")
    if trial:
        ins = [i for i in ins if trial["start"] <= i["started_at"][:10] <= trial["end"]]
    ms = [m for m in records(c, "measure", None) if trial and m["trial_id"] == trial["id"]]
    cl, pr, it = ops.classification(ins), ops.reduction(ms, "prioritisation"), ops.reduction(ms, "inspection")
    dc = c.site["data_class"]
    txt = {"not_measured": ("wait", tr("Not measured yet", "لم يُقَس بعد")), "demo": ("wait", tr("Simulated example, not a result", "مثال محاكاة وليس نتيجة")),
           "insufficient": ("wait", tr("Too few records to conclude", "السجلات غير كافية للاستنتاج")), "met": ("ok", tr("Target met in recorded data", "تحقق المستهدف في البيانات المسجلة")),
           "scene": ("wait", tr("Test scene, not counted", "مشهد اختبار، لا يُحتسب")),
           "not_met": ("wait", tr("Target not met in recorded data", "لم يتحقق المستهدف في البيانات المسجلة"))}
    if c.site["kind"] == "scene":
        note(tr("This is a farmland test scene. The official trial needs an afforestation site, so figures entered here do not count towards the targets.", "هذا مشهد اختبار لأراضٍ زراعية. تتطلب التجربة الرسمية موقع تشجير، لذلك لا تُحتسب الأرقام المدخلة هنا ضمن المستهدفات."), "warn")
    if not trial:
        demo_loader(c, "tr_demo")
    section(tr("Targets and measurements", "المستهدفات والقياسات"))
    rows = []
    for name, val, tgt, n, need, how, src in (
        (tr("Agreement of alerts with specialist classification", "توافق التنبيهات مع تصنيف المختص"), cl["accuracy"], ops.TARGETS["accuracy"], cl["n"], ops.MIN_VERIFIED,
         tr("(confirmed + correctly not flagged) ÷ all conclusive verified zones", "(المؤكدة + غير المُنبَّه عنها بشكل صحيح) ÷ كل النطاقات المتحقق منها بنتيجة حاسمة"), tr("Verified inspections", "الفحوص المتحقق منها")),
        (tr("Less time to set priorities", "خفض زمن تحديد الأولويات"), pr["reduction"], ops.TARGETS["prioritisation"], min(pr["n_baseline"], pr["n_trial"]), 3, tr("1 − trial mean ÷ baseline mean", "1 − متوسط التجربة ÷ متوسط خط الأساس"), tr("Timed sessions entered below", "جلسات موقوتة تُدخل أدناه")),
        (tr("Less field inspection time", "خفض وقت الفحص الميداني"), it["reduction"], ops.TARGETS["inspection"], min(it["n_baseline"], it["n_trial"]), 3, tr("1 − trial mean ÷ baseline mean", "1 − متوسط التجربة ÷ متوسط خط الأساس"), tr("Timed inspections entered below", "فحوص موقوتة تُدخل أدناه"))):
        s = txt["scene"] if c.site["kind"] == "scene" and val is not None else txt[ops.target_status(val, tgt, data_class="SIMULATED" if dc == "SIMULATED" else "REAL", n=n, need=need)]
        rows.append([esc(name), ("≥ " if tgt == .8 else "") + pct(tgt), pct(val), str(n), f"<span class='chip {s[0]}'>{esc(s[1])}</span>", esc(how), esc(src)])
    table([tr("Metric", "المؤشر"), tr("Target", "المستهدف"), tr("Measured", "المقاس"), "n", L("status", ar), tr("How it is calculated", "طريقة الحساب"), tr("Source of the measurement", "مصدر القياس")], rows, raw=(0, 4, 5, 6))
    note(tr(*TARGET_NOTE))

    section(tr("Alerts compared with field results", "مقارنة التنبيهات بالنتائج الميدانية"))
    if not cl["n"]:
        empty(tr("No verified inspection yet. Accuracy, false alarms and missed cases stay empty until specialists verify field results.", "لا يوجد فحص متحقق منه بعد. تبقى الدقة والإنذارات الخاطئة والحالات الفائتة فارغة حتى يتحقق المختصون من النتائج الميدانية."))
    else:
        tiles([(cl["tp"], L("out_confirmed", ar)), (cl["fp"], L("out_false_positive", ar)), (cl["fn"], L("out_missed_issue", ar)), (cl["tn"], L("out_no_issue", ar)), (cl["inconclusive"], L("out_inconclusive", ar)),
               (pct(cl["agreement"]), tr(f"Agreement with specialist rating (n={cl['n_rated']})", f"التوافق مع تقدير المختص (n={cl['n_rated']})"))])
        lo, hi = cl["accuracy_ci"]
        md(f"<div class='muted'>{class_chip(dc)} {tr('95% range of the measured share', 'مدى الثقة 95% للنسبة المقاسة')}: {ltr(f'{lo:.0%} – {hi:.0%}')}. "
           + (tr("At least 30 conclusive zones are needed before it is compared with the target.", "يلزم 30 نطاقًا حاسمًا على الأقل قبل مقارنتها بالمستهدف.") if cl["n"] < ops.MIN_VERIFIED else "") + "</div>")
        if not cl["has_controls"]:
            note(tr("No zone without an alert has been inspected, so missed cases cannot be estimated. Add a control sample in Field tasks.", "لم يُفحص أي نطاق بلا تنبيه، لذلك لا يمكن تقدير الحالات الفائتة. أضف عينة ضبط من المهام الميدانية."), "warn")

    section(tr("Trial plan", "خطة التجربة"))
    if trial:
        s0, e0 = dt.date.fromisoformat(trial["start"]), dt.date.fromisoformat(trial["end"])
        wk = min(max((c.today - s0).days // 7 + 1, 0), ops.TRIAL_WEEKS)
        md("<div class='facts'>" + "".join(f"<div><span>{esc(a)}</span><b>{b}</b></div>" for a, b in [
            (L("site", ar), esc(sites.site_name(c.site, ar))), (tr("Dates", "التواريخ"), f"{ltr(s0)} – {ltr(e0)}"), (tr("Week", "الأسبوع"), ltr(f"{wk} / {ops.TRIAL_WEEKS}")),
            (tr("Participants", "المشاركون"), esc(trial["participants"])), (tr("Owner's approval", "موافقة المالك"), esc({"yes": tr("Recorded", "مسجلة"), "demo": tr("Not applicable (simulated)", "لا ينطبق (محاكاة)")}.get(trial["approval"], tr("Not yet", "ليس بعد"))))]) + "</div>")
        if trial.get("limitations") or trial.get("evaluation"):
            md(f"<div class='muted'><b>{tr('Limitations', 'القيود')}:</b> {rich(trial.get('limitations') or '—')}<br><b>{tr('Final evaluation', 'التقييم النهائي')}:</b> {rich(trial.get('evaluation') or tr('Not written yet', 'لم يُكتب بعد'))}</div>")
    else:
        empty(tr("No trial has been set up for this site.", "لم تُجهَّز تجربة لهذا الموقع."))
    if can(c, "trial"):
        with st.expander(tr("Set up or edit the trial", "إعداد التجربة أو تعديلها"), icon=":material/edit_calendar:"):
            with st.form("f_trial", border=False):
                x, y = st.columns(2)
                s1 = x.date_input(tr("Start", "البداية"), value=dt.date.fromisoformat(trial["start"]) if trial else c.today, format="YYYY-MM-DD")
                e1 = y.date_input(tr("End", "النهاية"), value=dt.date.fromisoformat(trial["end"]) if trial else c.today + dt.timedelta(weeks=ops.TRIAL_WEEKS), format="YYYY-MM-DD")
                part = st.text_input(tr("Participants (roles or names)", "المشاركون (الأدوار أو الأسماء)"), value=trial["participants"] if trial else "", max_chars=200)
                ok = st.checkbox(tr("The site owner has approved the trial in writing", "وافق مالك الموقع على التجربة كتابيًا"), value=bool(trial and trial["approval"] == "yes"))
                lim = st.text_area(tr("Limitations", "القيود"), value=(trial or {}).get("limitations", ""), max_chars=1000, height=80)
                fin = st.text_area(tr("Final evaluation", "التقييم النهائي"), value=(trial or {}).get("evaluation", ""), max_chars=2000, height=80)
                if st.form_submit_button(tr("Save trial", "حفظ التجربة"), type="primary"):
                    rec = {**(trial or {}), "site_id": c.site["id"], "start": s1.isoformat(), "end": e1.isoformat(), "participants": part.strip(), "limitations": lim.strip(), "evaluation": fin.strip(),
                           "approval": "demo" if dc == "SIMULATED" else "yes" if ok else "no", "data_class": "SIMULATED" if dc == "SIMULATED" else "PENDING"}
                    errs = ops.validate_trial(rec)
                    if errs:
                        st.error(tr("Not saved. Please check: ", "لم يُحفظ. يُرجى مراجعة: ") + field_list(errs))
                    else:
                        attempt(lambda: service.put(c.store, c.user, "trial", rec), tr("Trial saved.", "حُفظت التجربة."))
    if trial:
        met = {"prioritisation": tr("Time to set priorities", "زمن تحديد الأولويات"), "inspection": tr("Time for one field inspection", "وقت فحص ميداني واحد")}
        ph = {"baseline": tr("Before SATRA (baseline)", "قبل ساترا (خط الأساس)"), "trial": tr("With SATRA (trial)", "مع ساترا (التجربة)")}
        if can(c, "trial"):
            with st.expander(tr("Add a time measurement", "إضافة قياس زمني"), icon=":material/timer:"):
                with st.form("f_measure", border=False, clear_on_submit=True):
                    x, y, z = st.columns(3)
                    m1 = x.selectbox(tr("Metric", "المؤشر"), list(met), format_func=met.get)
                    p1 = y.selectbox(tr("Phase", "المرحلة"), list(ph), format_func=ph.get)
                    v1 = z.number_input(tr("Minutes", "الدقائق"), min_value=1.0, max_value=10000.0, value=None, step=1.0)
                    src = st.text_input(tr("How was it measured, and by whom?", "كيف قيس، ومن قاسه؟"), max_chars=200)
                    if st.form_submit_button(tr("Add measurement", "إضافة القياس"), type="primary"):
                        if v1 is None or len(src.strip()) < 3:
                            st.error(tr("Enter the minutes and the source of the measurement.", "أدخل الدقائق ومصدر القياس."))
                        else:
                            attempt(lambda: service.put(c.store, c.user, "measure", {"trial_id": trial["id"], "metric": m1, "phase": p1, "value": v1, "source": src.strip(), "by": actor(c), "date": c.today.isoformat(), "data_class": "SIMULATED" if dc == "SIMULATED" else "PENDING"}),
                                    tr("Measurement added.", "أُضيف القياس."))
        if ms:
            table([tr("Metric", "المؤشر"), tr("Phase", "المرحلة"), tr("Minutes", "الدقائق"), tr("Source", "المصدر"), tr("Date", "التاريخ"), L("data_class", ar)],
                  [[esc(met[m["metric"]]), esc(ph[m["phase"]]), num(m["value"], 0), rich(m["source"]), ltr(m["date"]), class_chip(m["data_class"], True)] for m in ms], raw=(0, 1, 3, 4, 5))
    section(tr("Method", "المنهجية"))
    steps = [("Agree on the site, its boundary and the owner's approval.", "الاتفاق على الموقع وحدوده وموافقة المالك."), ("Time the current procedure before using SATRA (baseline).", "قياس زمن الإجراء الحالي قبل استخدام ساترا (خط الأساس)."),
             ("Inspect every flagged zone and a random sample of zones that were not flagged.", "فحص كل النطاقات المُنبَّه عنها وعينة عشوائية من النطاقات غير المُنبَّه عنها."),
             ("A specialist rates each zone and confirms or rejects the alert. Ideally the specialist rates the zone before seeing SATRA's score.", "يقيّم المختص كل نطاق ويؤكد التنبيه أو ينفيه، ويفضَّل أن يقيّمه قبل الاطلاع على درجة ساترا."),
             ("Compare accuracy, false alarms, missed cases and time with the targets, and report the limitations.", "مقارنة الدقة والإنذارات الخاطئة والحالات الفائتة والوقت بالمستهدفات، مع ذكر القيود.")]
    md("<ol class='why'>" + "".join(f"<li>{esc(x[1] if ar else x[0])}</li>" for x in steps) + "</ol>")


# ------------------------------------------------------------------------------------------------ 9. reports
def reports_page(c: Ctx) -> None:
    ar = is_ar()
    title(tr("Reports and exports", "التقارير والتصدير"), tr("Files follow the interface language and the selected site, and state whether the data are real or simulated.", "تتبع الملفات لغة الواجهة والموقع المحدد، وتوضح هل البيانات حقيقية أم محاكاة."))
    if not need_analysis(c):
        return
    x, y = st.columns(2)
    since = x.date_input(tr("Field records from (optional)", "السجلات الميدانية من (اختياري)"), value=None, max_value=c.today, format="YYYY-MM-DD", key="rp_from")
    until = y.date_input(tr("Field records to (optional)", "السجلات الميدانية إلى (اختياري)"), value=None, max_value=c.today, format="YYYY-MM-DD", key="rp_to")
    if since and until and since > until:
        st.error(tr("The start date is after the end date.", "تاريخ البداية بعد تاريخ النهاية."))
        return
    al, tk, ins = (reports.in_period(records(c, k), since, until) for k in ("alert", "task", "inspection"))
    ctx = {"records_from": since, "records_to": until, "site": c.site, "results": c.a.results, "series": c.a.series, "alerts": al, "tasks": tk, "inspections": ins, "kpis": ops.kpis(al, tk, ins), "start": c.start.isoformat(), "end": c.end.isoformat(),
           "last_date": c.a.last_date, "n_dates": len(c.a.dates)}
    section(tr("Contents of the report", "محتوى التقرير"))
    high, rev = (sum(r["category"] == x for r in c.a.results) for x in ("HIGH", "REVIEW"))
    k = ctx["kpis"]
    md(f"<div class='note-card'>{rich(L('exec_text', ar).format(high=high, rev=rev, total=len(c.a.results), date=c.a.last_date, insp=k['inspections'], conf=k['confirmed'], fp=k['false_positive'], wait=k['awaiting_verification']))}</div>")
    table([L("item", ar), L("value", ar)], [[esc(a), rich(b)] for a, b in reports.info_rows(ctx, ar)], raw=(0, 1))
    if not can(c, "export"):
        st.caption(tr("Your role cannot export files.", "لا يتيح دورك تصدير الملفات."))
        return
    section(tr("Download", "التنزيل"))
    stem = f"satra_{c.site['id']}_{c.a.last_date}_{'ar' if ar else 'en'}" + ("_SIMULATED" if c.site["data_class"] == "SIMULATED" else "")
    x, y = st.columns(2)
    try:
        x.download_button(tr("Full report (PDF)", "التقرير الكامل (PDF)"), reports.to_pdf(ctx, ar), f"{stem}.pdf", "application/pdf", type="primary", width="stretch", icon=":material/picture_as_pdf:")
        y.download_button(tr("All data (Excel)", "كل البيانات (Excel)"), reports.to_excel(ctx, ar), f"{stem}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch", icon=":material/table_view:")
    except Exception as exc:  # noqa: BLE001
        log.exception("report failed: %s", exc)
        st.error(tr("The report could not be generated. The CSV files below are still available.", "تعذّر إنشاء التقرير. ما زالت ملفات CSV أدناه متاحة."))
    cols = st.columns(4)
    for col, name, df in zip(cols, ("zones", "alerts", "tasks", "inspections"), (reports.zones_table(c.a.results, ar), reports.alerts_table(al, ar), reports.tasks_table(tk, ar), reports.inspections_table(ins, ar))):
        col.download_button(f"{L(name, ar)} (CSV)", reports.to_csv(df), f"{stem}_{name}.csv", "text/csv", width="stretch", disabled=df.empty, key=f"dl_{name}")
    st.caption(tr("The report separates satellite observations, model output, field records and recommendations.", "يفصل التقرير بين الرصد الفضائي ومخرجات التحليل والسجلات الميدانية والتوصيات."))


# ------------------------------------------------------------------------------------------------ 10. data
def _stored(c: Ctx) -> None:
    """What has actually been saved for this site."""
    section(tr("Stored observations and processing runs", "الملاحظات المحفوظة وعمليات المعالجة"))
    obs = sorted(records(c, "observation"), key=lambda o: o["acquired"], reverse=True)[:12]
    jobs = sorted(records(c, "job"), key=lambda j: j["ran_at"], reverse=True)[:8]
    if obs:
        table([tr("Acquired", "تاريخ الالتقاط"), tr("Source", "المصدر"), tr("Processed (UTC)", "وقت المعالجة (UTC)"), tr("Zones", "النطاقات")],
              [[o["acquired"], o["source"], o["processed_at"][:16].replace("T", " "), str(len(o["zones"]))] for o in obs])
    else:
        empty(tr("No observation has been stored for this site yet.", "لم تُحفظ أي ملاحظة لهذا الموقع بعد."))
    if jobs:
        why = {"auth": tr("Credentials or project", "الاعتماد أو المشروع"), "network": tr("Connection", "الاتصال"), "no_images": tr("No clear image", "لا توجد صورة صافية"),
               "other": tr("Data could not be loaded", "تعذّر تحميل البيانات"), "not configured": tr("Satellite service not configured", "خدمة الأقمار الصناعية غير مهيأة")}
        table([tr("Run (UTC)", "وقت التشغيل (UTC)"), tr("Result", "النتيجة"), tr("Latest image (clear dates), or reason", "أحدث صورة (عدد التواريخ الصافية) أو السبب")],
              [[j["ran_at"][:16].replace("T", " "), tr("Succeeded", "نجحت") if j["status"] == "succeeded" else tr("Failed", "فشلت"),
                why.get(j["detail"], j["detail"])] for j in jobs])


def data_page(c: Ctx) -> None:
    ar, demo = is_ar(), c.site["kind"] == "demo"
    title(tr("Data sources and technical information", "مصادر البيانات والمعلومات التقنية"), tr("What was retrieved, how it was processed, and what it cannot tell you.", "ما الذي جُلب، وكيف عولج، وما الذي لا يمكن أن يخبرك به."))
    _stored(c)
    section(tr("Datasets used for the selected site", "البيانات المستخدمة للموقع المحدد"))
    if c.a is None:
        table([tr("Dataset", "البيانات"), L("status", ar)], [["Sentinel-2, Landsat 8/9", class_chip("UNAVAILABLE")]], raw=(1,))
        need_analysis(c)
    else:
        per, cov = f"{ltr(c.start)} – {ltr(c.end)}", f"{sites.area_km2(c.site):.1f} km²"
        chip = class_chip(c.site["data_class"], True)
        done = tr("Processed", "مُعالجة")
        cl = f"{tr('clear pixels', 'بكسلات صافية')} {pct(c.a.clear)}" + (f", {tr('scene cloud', 'غيوم المشهد')} {c.a.cloud:.0f}%" if c.a.cloud is not None else "")
        rows = [[f"Sentinel-2 L2A<br><small>{tr('NDVI, NDRE, NDMI, image', 'NDVI وNDRE وNDMI والصورة')}</small>", chip, ltr(c.a.last_date), per, f"{cov}<br>" + tr("10–20 m", "10–20 م"), f"{cl}<br>{done}: {len(c.a.dates)} / {c.a.n_raw + len(c.a.hazy)} {tr('dates', 'تواريخ')}",
                 tr("Pixels under cloud, shadow or cirrus are removed", "تُستبعد البكسلات تحت الغيوم أو ظلالها أو السحب الرقيقة")],
                [f"Landsat 8/9 C2 L2<br><small>{tr('Surface temperature (LST)', 'حرارة السطح (LST)')}</small>", chip, ltr(c.a.lst_dates[-1]) if c.a.lst_dates else "—", per, f"{cov}<br>" + tr("100 m (resampled to 30 m)", "100 م (معاد إلى 30 م)"),
                 f"{tr('QA cloud mask', 'قناع غيوم QA')}<br>{done}: {len(c.a.lst_dates)} {tr('dates', 'تواريخ')}" if c.a.lst_dates else tr("No clear scene", "لا يوجد مشهد صافٍ"), tr("Other dates than Sentinel-2; supporting signal only", "تواريخ تختلف عن Sentinel-2؛ إشارة مساندة فقط")]]
        table([tr("Dataset", "البيانات"), L("data_class", ar), tr("Latest acquisition", "آخر التقاط"), L("period", ar), tr("Coverage and resolution", "التغطية والدقة"), tr("Quality and processing", "الجودة والمعالجة"), tr("Caution", "تنبيه")],
              rows, raw=tuple(range(7)))
        if demo:
            note(tr("These rows describe simulated observations that imitate the structure of the two satellite products. No satellite measured this site.", "تصف هذه الصفوف ملاحظات محاكاة تشبه بنية منتجي القمرين. لم يرصد أي قمر صناعي هذا الموقع."), "warn")
    conn = (tr("Connected to Google Earth Engine", "متصل بخدمة Google Earth Engine"), "ok") if c.ee_ok else (tr("Google Earth Engine is not configured or not reachable", "خدمة Google Earth Engine غير مهيأة أو غير متاحة"), "wait")
    md(f"<div style='margin-top:8px'><span class='chip {conn[1]}'>{esc(conn[0])}</span></div>")

    section(tr("Processing steps", "خطوات المعالجة"))
    steps = [(f"Select Sentinel-2 surface-reflectance scenes with less than {MAX_CLOUD}% cloud, then mask cloud, shadow, cirrus and snow pixels.", f"اختيار مشاهد Sentinel-2 بغيوم أقل من {MAX_CLOUD}%، ثم استبعاد بكسلات الغيوم والظلال والسحب الرقيقة والثلوج."),
             ("Average NDVI, NDRE and NDMI in each of 16 cells; discard a cell's date if under 60% of its pixels are clear.", "حساب متوسط NDVI وNDRE وNDMI في كل خلية من 16 خلية، واستبعاد تاريخ الخلية إذا قلت البكسلات الصافية عن 60%."),
             ("Remove single dates on which the whole site drops by more than 25% and recovers in the next image (residual haze or dust).", "استبعاد التواريخ المفردة التي ينخفض فيها الموقع كله أكثر من 25% ثم يعود في الصورة التالية (بقايا ضباب أو غبار)."),
             ("Compare the latest images with the cell's own baseline, which ends 15 days before the latest image.", "مقارنة أحدث الصور بخط الأساس للخلية نفسها، المنتهي قبل أحدث صورة بـ 15 يومًا."),
             ("Remove half of any decline shared by the whole site, because season and weather affect every zone.", "استبعاد نصف أي انخفاض يشمل الموقع كله، لأن الموسم والطقس يؤثران في جميع النطاقات."),
             ("Score severity (40), persistence (30), agreement of indicators (20) and unusual patterns (10), then apply importance.", "حساب الشدة (40) والاستمرار (30) وتوافق المؤشرات (20) والأنماط غير المعتادة (10)، ثم تطبيق الأهمية."),
             (f"High priority requires a score of {priority.HIGH}, at least two consecutive images and at least two indicators. A single image can only ask for a review.", f"تتطلب الأولوية العالية درجة {priority.HIGH} وصورتين متتاليتين ومؤشرين على الأقل. ولا تؤدي الصورة الواحدة إلا إلى طلب مراجعة.")]
    md("<ol class='why'>" + "".join(f"<li>{esc(x[1] if ar else x[0])}</li>" for x in steps) + "</ol>")
    table([tr("Indicator", "المؤشر"), tr("Formula", "الصيغة"), tr("What it responds to", "ما يستجيب له")], [
        ["NDVI", ltr("(B8 − B4) / (B8 + B4)"), tr("Amount and greenness of vegetation", "كمية الغطاء النباتي وخضرته")], ["NDRE", ltr("(B8 − B5) / (B8 + B5)"), tr("Chlorophyll and canopy vigour", "الكلوروفيل وحيوية الغطاء")],
        ["NDMI", ltr("(B8 − B11) / (B8 + B11)"), tr("Water in the canopy, not in the soil", "الماء في الغطاء النباتي لا في التربة")], ["LST", ltr("ST_B10 × 0.00341802 + 149 − 273.15"), tr("Land surface temperature", "حرارة سطح الأرض")]], raw=(1,))

    section(tr("Models: what is in use and what is not", "النماذج: المستخدم منها وغير المستخدم"))
    table([tr("Method", "الأسلوب"), L("status", ar), tr("Role", "الدور")], [
        [tr("Explainable priority rules", "قواعد أولوية مفسَّرة"), f"<span class='chip ok'>{tr('In use', 'مستخدمة')}</span>", tr("Main method; provisional constants, not field-calibrated", "الأسلوب الرئيسي؛ ثوابته أولية ولم تُعايَر ميدانيًا")],
        ["Isolation Forest", f"<span class='chip ok'>{tr('In use', 'مستخدم')}</span>", tr("Secondary hint, at most 10 of 100 points. Unusual does not mean damaged", "تلميح ثانوي لا يتجاوز 10 نقاط من 100. غير المعتاد لا يعني متضررًا")],
        ["Random Forest", f"<span class='chip wait'>{tr('Not trained', 'غير مدرّب')}</span>", tr("Planned; needs labelled field results", "مخطط له؛ يحتاج إلى نتائج ميدانية مصنفة")],
        ["LSTM, CNN", f"<span class='chip wait'>{tr('Not implemented', 'غير منفّذ')}</span>", tr("Future work, only if enough verified data exist", "عمل مستقبلي مشروط بتوفر بيانات متحقق منها كافية")]], raw=(1,))
    section(L("limits", ar))
    md("<ul class='why'>" + "".join(f"<li>{rich(L(f'lim_{i}', ar))}</li>" for i in range(1, 8)) + "</ul>")
    section(tr("What the labels mean", "معاني التصنيفات"))
    demo_on = any(x["kind"] == "demo" for x in c.sites)
    md("<div class='legend'>" + "".join(class_chip(k) for k in ("REAL", "SIMULATED", "PENDING", "FIELD_VERIFIED", "UNAVAILABLE") if demo_on or k != "SIMULATED") + "</div>")
    st.caption(tr("Contains modified Copernicus Sentinel data. Landsat data courtesy of the U.S. Geological Survey. Weather: ERA5-Land, ECMWF / Copernicus.", "يتضمن بيانات معدلة من Copernicus Sentinel. بيانات Landsat من هيئة المساحة الجيولوجية الأمريكية. الطقس: ERA5-Land من ECMWF / Copernicus."))


# ------------------------------------------------------------------------------------------------ 11. admin
def admin_page(c: Ctx) -> None:
    ar = is_ar()
    title(tr("Administration and settings", "الإدارة والإعدادات"))
    section(tr("Access", "الوصول"))
    if c.user["demo"]:
        note(tr("Open demonstration mode. No accounts are configured, so the role selector simulates roles and is not a security control. Your records are kept in a private workspace identified by the link in your browser: anyone with that full link can open it. "
                "Do not enter sensitive site data here.",
                "وضع العرض المفتوح: لم تُهيّأ حسابات، لذلك يحاكي محدد الدور الصلاحيات ولا يُعد ضابط حماية. تُحفظ سجلاتك في مساحة عمل خاصة يحددها رابط متصفحك، ويمكن لمن يملك الرابط الكامل فتحها. لا تُدخل هنا بيانات مواقع حساسة."), "warn")
    else:
        note(tr(f"Signed in as {c.user['name']}, organization {c.user['org']}. Records of other organizations are not accessible.", f"تسجيل الدخول باسم {c.user['name']}، المنظمة {c.user['org']}. لا يمكن الوصول إلى سجلات المنظمات الأخرى."))
    names = {"sites": tr("Edit sites", "تعديل المواقع"), "alerts": tr("Acknowledge alerts", "تأكيد التنبيهات"), "tasks": tr("Assign tasks", "إسناد المهام"), "inspect": tr("Record inspections", "تسجيل الفحوص"), "verify": tr("Verify results", "التحقق من النتائج"),
             "trial": tr("Edit the trial", "تعديل التجربة"), "export": tr("Export", "التصدير"), "admin": tr("Manage users, view activity", "إدارة المستخدمين وسجل النشاط")}
    table([tr("Role", "الدور"), *names.values()], [[r[1 if ar else 0], *("✓" if access.can(k, p) else "–" for p in names)] for k, r in access.ROLES.items()])
    section(tr("Storage", "التخزين"))
    if c.store.permanent:
        note(tr("Records are stored in the configured database.", "تُحفظ السجلات في قاعدة البيانات المهيأة."))
    else:
        note(tr("Records are stored in a local file. On Streamlit Community Cloud this file is erased when the app restarts, so export what you need. Permanent storage requires the Supabase setup described in DEPLOYMENT.md.",
                "تُحفظ السجلات في ملف محلي، ويُمسح هذا الملف عند إعادة تشغيل التطبيق على Streamlit Community Cloud، فصدّر ما تحتاج إليه. يتطلب التخزين الدائم إعداد Supabase الموضح في DEPLOYMENT.md."), "warn")
    if not can(c, "admin"):
        st.caption(tr("The activity log is visible to organization administrators only.", "يظهر سجل النشاط لمدير المنظمة فقط."))
        return
    section(tr("Activity log", "سجل النشاط"))
    ev = [e for e in records(c, "event", None) if e["action"] != "analysis"][:20]
    acts = {"acknowledge": tr("acknowledged an alert", "أكّد الاطلاع على تنبيه"), "create_task": tr("created a task", "أنشأ مهمة"), "inspection": tr("submitted an inspection", "أرسل فحصًا"), "verify": tr("verified a result", "تحقق من نتيجة"), "resolve": tr("resolved an alert", "عالج تنبيهًا")}
    if ev:
        table([tr("Time (UTC)", "الوقت (UTC)"), tr("User", "المستخدم"), tr("Action", "الإجراء"), L("zone", ar)],
              [[ltr(e["created_at"][:16].replace("T", " ")), esc(e["actor"]), esc(acts.get(e["action"]) or tr("changed task status: ", "غيّر حالة المهمة: ") + L("ts_" + e["action"].removeprefix("task_"), ar)), e.get("zone", "—")] for e in ev], raw=(0, 1, 2))
    else:
        empty(tr("No activity yet.", "لا يوجد نشاط بعد."))
