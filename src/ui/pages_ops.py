"""Operations pages: alerts and priorities, field inspection tasks, inspection records and verification."""
from __future__ import annotations

import base64
import datetime as dt
import io

import streamlit as st
from PIL import Image, ImageOps

from .. import ops, priority, service, sites
from ..labels import L
from . import visuals
from .core import Ctx, actor, attempt, can, cat_pill, class_chip, empty, esc, go, md, note, num, records, rich, section, title
from .i18n import is_ar, ltr, tr
from .pages_monitor import demo_loader

MAX_PHOTOS, PHOTO_PX, MAX_LIST = 3, 1280, 30


def _opt(prefix: str, all_label: bool = True):
    """format_func for coded options; 'all' gets a translated label."""
    return lambda k: tr("All", "الكل") if all_label and k == "all" else L(prefix + k, is_ar())


STAGE_TEXT = {
    "new": ("New", "جديد"), "reviewed": ("Reviewed", "تمت مراجعته"), "assigned": ("Assigned", "مُسند"),
    "in_progress": ("Inspection in progress", "الفحص جارٍ"), "awaiting_verification": ("Awaiting verification", "بانتظار التحقق"),
    "verified": ("Verified", "متحقق منه"), "resolved": ("Resolved", "عولج"), "rejected": ("Rejected", "مرفوض"),
}


def _site_label(c: Ctx, sid: str) -> str:
    s = next((s for s in c.sites if s["id"] == sid), None)
    return sites.site_name(s, is_ar()) if s else sid


def _facts(items: list[tuple]) -> None:
    md("<div class='facts'>" + "".join(f"<div><span>{esc(a)}</span><b>{b}</b></div>" for a, b in items) + "</div>")


def _site_filter(c: Ctx, col, key: str) -> str | None:
    pick = col.selectbox(L("site", is_ar()), ["current", "all"], format_func={"current": _site_label(c, c.site["id"]), "all": tr("All sites", "كل المواقع")}.get, key=f"{key}_{is_ar()}")
    return "current" if pick == "current" else None


def _assignee_input(c: Ctx, col, label: str, current: str = "", **kw) -> str:
    """A member picker once accounts exist; a typed name in the demonstration."""
    if c.user["demo"]:
        return col.text_input(label, value=current, max_chars=60, **kw)
    people = service.inspectors(c.user)
    opts = ["", *people]
    return col.selectbox(label, opts, index=opts.index(current) if current in opts else 0,
                         format_func=lambda u: people.get(u, tr("Not assigned", "غير مسندة")), **kw)


def _task_form(c: Ctx, key: str, *, zone: str, alert: dict | None, origin: str = "manual") -> None:
    with st.form(f"f_task_{key}", border=False):
        x, y, z = st.columns(3)
        who = _assignee_input(c, x, tr("Assign to (inspector)", "إسناد إلى (المفتش)"), help=tr("Leave empty to keep the task pending.", "اتركه فارغًا لتبقى المهمة بانتظار الإسناد."))
        pr = y.selectbox(L("priority", is_ar()), list(ops.PRIORITIES), index=0 if alert and alert["evidence"]["category"] == "HIGH" else 1, format_func=_opt("pr_", False))
        due = z.date_input(L("due", is_ar()), value=c.today + dt.timedelta(days=3), min_value=c.today, format="YYYY-MM-DD")
        txt = st.text_area(L("instructions", is_ar()), value=tr("Check planting condition, irrigation delivery, soil, pests and recent maintenance. Record what you see; the satellite alert does not tell the cause.",
                                                                             "افحص حالة الأشجار ووصول الري والتربة والآفات وأعمال الصيانة الأخيرة. سجّل ما تراه؛ فالتنبيه الفضائي لا يحدد السبب."), max_chars=600, height=90)
        if st.form_submit_button(tr("Create inspection task", "إنشاء مهمة الفحص"), type="primary"):
            attempt(lambda: st.session_state.update(task_id=service.create_task(
                c.store, c.user, site=c.site, zone_id=zone, actor=actor(c), alert=alert, assignee=who, priority=pr, due=due.isoformat(), instructions=txt, origin=origin)["id"]),
                tr(f"Task created for zone {zone}. It is now in Field tasks.", f"أُنشئت مهمة للنطاق {zone}، وتظهر الآن في المهام الميدانية."))


# ------------------------------------------------------------------------------------------------ 5. alerts
def alerts_page(c: Ctx) -> None:
    ar = is_ar()
    title(tr("Alerts and priorities", "التنبيهات والأولويات"),
          tr("An alert says that a zone changed and deserves an inspection. It does not say why, and it does not confirm damage.", "يعني التنبيه أن النطاق تغيّر ويستحق الفحص. لا يحدد السبب ولا يؤكد وجود ضرر."))
    a, b, d, e = st.columns(4)
    scope = _site_filter(c, a, "al_site")
    cat = b.selectbox(L("category", ar), ["all", "HIGH", "REVIEW"], format_func=_opt("cat_"), key=f"al_cat_{ar}")
    stat = d.selectbox(L("status", ar), ["open", "all", *ops.ALERT_STATUS], format_func=lambda k: tr("All open", "كل المفتوحة") if k == "open" else _opt("al_")(k), key=f"al_stat_{ar}")
    since = e.date_input(tr("Evidence since", "الأدلة منذ"), value=None, max_value=c.today, format="YYYY-MM-DD", key="al_since")
    rows = [x for x in records(c, "alert", scope) if any(s["id"] == x["site_id"] for s in c.sites)]
    rows = [x for x in rows if (cat == "all" or x["evidence"]["category"] == cat) and (stat == "all" or x["status"] == stat or (stat == "open" and x["status"] != "closed"))
            and (since is None or (x["evidence"]["last_date"] or "") >= since.isoformat())]
    rows.sort(key=lambda x: (x["status"] == "closed", -(x["evidence"]["score"] or 0)))
    md(f"<div class='muted'>{tr('Alerts shown', 'التنبيهات المعروضة')}: {len(rows)}</div>")
    if not rows:
        empty(tr("No alert matches these filters.", "لا يوجد تنبيه يطابق عوامل التصفية."))
    all_tasks = records(c, "task", None)
    for x in rows[:MAX_LIST]:
        ev, here = x["evidence"], x["site_id"] == c.site["id"]
        with st.container(border=True, key=f"card_al_{x['id']}"):
            md(f"<div class='zone-card {ev['category']}' style='border-top:0;border-bottom:0;border-inline-end:0;border-radius:0;padding-block:2px'><div class='top'><span class='z'>{tr('Zone', 'النطاق')} {x['zone_id']}</span>{cat_pill(ev['category'])}"
               f"<span>{L('score', ar)} {ltr(str(ev['score']) + '/100')}</span><span class='chip wait'>{esc(tr(*STAGE_TEXT[ops.stage(x, all_tasks)]))}</span>{class_chip(x['data_class'])}</div>"
               f"<div class='s'>{rich(priority.headline({**ev, 'zone_id': x['zone_id']}, ar))}</div></div>")
            if x["cleared"] and x["status"] != "closed":
                note(tr("The latest clear image no longer shows this change. A person decides whether to inspect anyway.", "لم تعد أحدث صورة صافية تُظهر هذا التغير. يبقى قرار الفحص لشخص مختص."))
            with st.expander(tr("Why this alert? Evidence and history", "لماذا هذا التنبيه؟ الأدلة والسجل"), expanded=here and x["zone_id"] == st.session_state.get("zone") and x is rows[0]):
                md("<ul class='why'>" + "".join(f"<li>{rich(priority.reason_text(q, ar))}</li>" for q in ev["reasons"]) + "</ul>" + visuals.score_bars(ev))
                _facts([(L("site", ar), esc(_site_label(c, x["site_id"]))), (L("last_obs", ar), ltr(ev["last_date"])),
                        (tr("Baseline period", "فترة خط الأساس"), f"{ltr(ev['baseline_from'])} – {ltr(ev['baseline_to'])}"), (L("persistence", ar), ltr(f"{ev['persistence']} / {ev['n_recent']}")),
                        (L("confidence", ar), L("conf_" + ev["confidence"], ar)), (L("created", ar), ltr(x["created_at"][:16].replace("T", " "))),
                        (tr("Source", "المصدر"), ltr(esc(ev.get("source") or "—"))),
                        (tr("Analysis resolution", "دقة التحليل"), ltr(f"{ev['resolution_m']} m") if ev.get("resolution_m") else "—"),
                        (tr("Clear pixels in the recent images", "البكسلات الصافية في الصور الأخيرة"), ltr(f"{ev['clear']:.0%}") if ev.get("clear") is not None and ev["clear"] == ev["clear"] else "—"),
                        (tr("Processed (UTC)", "وقت المعالجة (UTC)"), ltr((ev.get("processed_at") or "—")[:16].replace("T", " ")))])
                md(f"<div class='muted'><b>{tr('Recommended action', 'الإجراء الموصى به')}:</b> {rich(priority.action_text(ev['category'], ar))}</div>")
                if len(x["history"]) > 1:
                    md(f"<div class='muted'><b>{tr('Score by image', 'الدرجة حسب الصورة')}:</b> " + "، ".join(f"{ltr(h['date'])}: {h['score']}" for h in x["history"][-6:]) + "</div>")
            if x.get("resolved_at"):
                md(f"<div class='muted'><b>{tr('Action taken', 'الإجراء المتخذ')}:</b> {rich(x['resolution'])} · {esc(x['resolved_by'])}, {ltr(x['resolved_at'][:10])}</div>")
            elif ops.stage(x, all_tasks) == "verified" and x.get("outcome") == "confirmed" and can(c, "tasks"):
                with st.form(f"f_res_{x['id']}", border=False):
                    what = st.text_input(tr("Action taken on the confirmed problem", "الإجراء المتخذ حيال المشكلة المؤكدة"), max_chars=300)
                    if st.form_submit_button(tr("Mark resolved", "تسجيل المعالجة")):
                        attempt(lambda x=x, what=what: service.resolve(c.store, c.user, x, actor(c), what), tr("Alert resolved.", "سُجّلت معالجة التنبيه."))
            if not here:
                st.caption(tr("Select this site in the header to act on the alert.", "اختر هذا الموقع من أعلى الصفحة لاتخاذ إجراء على التنبيه."))
            elif x["status"] in ("new", "acknowledged"):
                if x["status"] == "new" and can(c, "alerts"):
                    if st.button(tr("Acknowledge", "تأكيد الاطلاع"), key=f"ack_{x['id']}", icon=":material/done:"):
                        attempt(lambda x=x: service.acknowledge(c.store, c.user, x, actor(c)), tr("Alert acknowledged.", "سُجّل الاطلاع على التنبيه."))
                if can(c, "tasks"):
                    with st.expander(tr("Create an inspection task", "إنشاء مهمة فحص"), icon=":material/assignment_add:"):
                        _task_form(c, x["id"], zone=x["zone_id"], alert=x)
            elif x.get("task_id"):
                st.button(tr("Open the task", "فتح المهمة") if x["status"] == "tasked" else tr("Open the inspection record", "فتح سجل الفحص"), key=f"gt_{x['id']}", icon=":material/assignment:",
                          on_click=go, args=("tasks" if x["status"] == "tasked" else "records",), kwargs={"task_id": x["task_id"]})
    if len(rows) > MAX_LIST:
        st.caption(tr(f"Showing the first {MAX_LIST}. Narrow the filters to see others.", f"يُعرض أول {MAX_LIST}. ضيّق عوامل التصفية لعرض البقية."))
    if not (can(c, "alerts") or can(c, "tasks")):
        st.caption(tr("Your role can read alerts but not act on them.", "يتيح دورك قراءة التنبيهات دون اتخاذ إجراء عليها."))


# ------------------------------------------------------------------------------------------------ 6. tasks
def _photos(files) -> list[str]:
    """Re-encode to small JPEGs: this drops EXIF (device, location) and anything that is not a real image."""
    out = []
    for f in files[:MAX_PHOTOS]:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(f.getvalue()))).convert("RGB")
        im.thumbnail((PHOTO_PX, PHOTO_PX))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80)
        out.append(base64.b64encode(buf.getvalue()).decode())
    return out


def _inspection_form(c: Ctx, t: dict) -> None:
    ar, now = is_ar(), dt.datetime.now(dt.timezone(dt.timedelta(hours=3)))  # Saudi time
    with st.form(f"f_ins_{t['id']}", border=True):
        md(f"<div class='section-title' style='margin-top:0'>{tr('Inspection form', 'نموذج الفحص')} · {tr('zone', 'النطاق')} {t['zone_id']} · {esc(_site_label(c, t['site_id']))}</div>")
        x, y = st.columns(2)
        who = x.text_input(L("inspector", ar), value=t["assignee"] if c.user["demo"] else c.user["name"], max_chars=60, disabled=not c.user["demo"])
        day = y.date_input(tr("Inspection date", "تاريخ الفحص"), value=now.date(), max_value=now.date(), format="YYYY-MM-DD")
        t0 = x.time_input(tr("Start time", "وقت البداية"), value=(now - dt.timedelta(minutes=30)).time().replace(second=0, microsecond=0) if now.hour else dt.time(0, 0), step=300)
        t1 = y.time_input(tr("End time", "وقت النهاية"), value=now.time().replace(second=0, microsecond=0), step=300)
        cond = x.selectbox(L("condition", ar), list(ops.CONDITIONS), index=None, format_func=_opt("cond_", False), placeholder=tr("Choose", "اختر"))
        find = y.selectbox(L("finding", ar), list(ops.FINDINGS), index=None, format_func=_opt("find_", False), placeholder=tr("Choose", "اختر"))
        obs = st.text_area(L("observations", ar), max_chars=1500, height=100, placeholder=tr("What did you see? Trees, irrigation lines, soil, pests, recent works.", "ماذا لاحظت؟ الأشجار، خطوط الري، التربة، الآفات، الأعمال الأخيرة."))
        causes = st.multiselect(tr("Possible causes observed (not a confirmed diagnosis)", "أسباب محتملة لوحظت (ليست تشخيصًا مؤكدًا)"), list(ops.CAUSES), format_func=_opt("cause_", False), placeholder=tr("None", "لا يوجد"))
        act = st.text_input(tr("Recommended action", "الإجراء الموصى به"), max_chars=300)
        g1, g2 = st.columns(2)
        lat = g1.number_input(tr("GPS latitude (optional)", "خط العرض من الجهاز (اختياري)"), value=None, format="%.6f")
        lon = g2.number_input(tr("GPS longitude (optional)", "خط الطول من الجهاز (اختياري)"), value=None, format="%.6f")
        pics = st.file_uploader(tr(f"Photos (optional, up to {MAX_PHOTOS}). Evidence only: they are not analysed, and location data inside them is removed.",
                                   f"صور (اختيارية، حتى {MAX_PHOTOS}). للتوثيق فقط: لا تُحلَّل، وتُحذف بيانات الموقع المضمنة فيها."), type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True)
        fu = st.checkbox(tr("A follow-up visit is required", "يلزم إجراء زيارة متابعة"))
        if st.form_submit_button(tr("Submit inspection", "إرسال الفحص"), type="primary"):
            try:
                photos = _photos(pics or [])
            except Exception:  # noqa: BLE001 -- unreadable image
                st.error(tr("One of the photos could not be read. Remove it and submit again.", "تعذّرت قراءة إحدى الصور. احذفها وأرسل مرة أخرى."))
                return
            form = {"inspector": who.strip(), "started_at": dt.datetime.combine(day, t0).isoformat(), "ended_at": dt.datetime.combine(day, t1).isoformat(), "condition": cond, "finding": find,
                    "observations": obs.strip(), "causes": causes, "action": act.strip(), "follow_up": fu, "gps_lat": lat, "gps_lon": lon, "n_photos": len(photos)}

            def save():
                ins = service.submit_inspection(c.store, c.user, t, form, actor(c))
                for p in photos:
                    c.store.put(c.user["ws"], "photo", {"inspection_id": ins["id"], "site_id": t["site_id"], "jpeg": p})
                st.session_state.update(page="records", task_id=t["id"])

            attempt(save, tr("Inspection saved. It now waits for a specialist to verify it.", "حُفظ الفحص، وهو الآن بانتظار تحقق المختص."))


def tasks_page(c: Ctx) -> None:
    ar = is_ar()
    title(tr("Field inspection tasks", "مهام الفحص الميداني"), tr("From assignment to the inspector's report.", "من الإسناد إلى تقرير المفتش."))
    a, b, d = st.columns(3)
    scope = _site_filter(c, a, "tk_site")
    stat = b.selectbox(L("status", ar), ["open", "overdue", "all", *ops.TASK_STATUS], format_func=lambda k: tr("All open", "كل المفتوحة") if k == "open" else tr("Overdue", "المتأخرة") if k == "overdue" else _opt("ts_")(k), key=f"tk_stat_{ar}")
    tasks = [t for t in records(c, "task", scope) if any(s["id"] == t["site_id"] for s in c.sites)]
    people = sorted({t["assignee"] for t in tasks if t["assignee"]})
    mine = c.user["name"] if c.user["role"] == "inspector" and c.user["name"] in people else "all"
    who = d.selectbox(L("assignee", ar), ["all", *people], index=(["all", *people]).index(mine), format_func=lambda p: tr("Everyone", "الجميع") if p == "all" else p, key=f"tk_who_{ar}")
    rows = [t for t in tasks if (stat == "all" or t["status"] == stat or (stat == "open" and t["status"] in ops.OPEN_TASK) or (stat == "overdue" and ops.overdue(t, c.today.isoformat()))) and (who == "all" or t["assignee"] == who)]
    focus = st.session_state.get("task_id")
    rows.sort(key=lambda t: (t["id"] != focus, t["status"] not in ops.OPEN_TASK, ops.PRIORITIES.index(t["priority"]), t["due"] or "9999"))
    if not rows:
        empty(tr("No task matches. Create one from an alert, or plan a control sample below.", "لا توجد مهمة مطابقة. أنشئ مهمة من تنبيه، أو خطّط عينة ضبط أدناه."))
        demo_loader(c, "tk_demo")
    for t in rows[:MAX_LIST]:
        late = ops.overdue(t, c.today.isoformat())
        with st.container(border=True, key=f"card_tk_{t['id']}"):
            md(f"<div class='zone-card' style='border:0;padding:0'><div class='top'><span class='z'>{tr('Zone', 'النطاق')} {t['zone_id']}</span><span class='chip wait'>{esc(L('ts_' + t['status'], ar))}</span>"
               f"<span class='pill {'HIGH' if t['priority'] == 'urgent' else 'NORMAL' if t['priority'] == 'normal' else 'NO_DATA'}'>{esc(L('pr_' + t['priority'], ar))}</span>"
               + (f"<span class='pill REVIEW'>! {tr('Overdue', 'متأخرة')}</span>" if late else "") + f"{class_chip(t['data_class'])}</div></div>")
            _facts([(L("site", ar), esc(_site_label(c, t["site_id"]))), (L("assignee", ar), esc(t["assignee"] or tr("Nobody yet", "لم تُسند بعد"))), (L("due", ar), ltr(t["due"] or "—")), (L("origin", ar), esc(L("or_" + t["origin"], ar)))])
            if t["instructions"]:
                md(f"<div class='muted'><b>{L('instructions', ar)}:</b> {rich(t['instructions'])}</div>")
            alert = next((x for x in records(c, "alert", None) if x["id"] == t["alert_id"]), None)
            if alert:
                with st.expander(tr("Why was this zone selected?", "لماذا اختير هذا النطاق؟")):
                    md("<ul class='why'>" + "".join(f"<li>{rich(priority.reason_text(q, ar))}</li>" for q in alert["evidence"]["reasons"]) + "</ul>")
            if can(c, "tasks") and t["status"] in ("pending", "assigned", "in_progress", "follow_up", "not_verified"):
                with st.expander(tr("Assign or change status", "الإسناد أو تغيير الحالة"), expanded=t["status"] == "pending"):
                    with st.form(f"f_st_{t['id']}", border=False):
                        x, y, z = st.columns([3, 3, 2], vertical_alignment="bottom")
                        name = _assignee_input(c, x, L("assignee", ar), t["assignee"] if c.user["demo"] else t.get("assignee_user", ""))
                        new = y.selectbox(tr("New status", "الحالة الجديدة"), list(ops.TRANSITIONS[t["status"]]), format_func=_opt("ts_", False))
                        if z.form_submit_button(tr("Save", "حفظ"), width="stretch"):
                            attempt(lambda t=t, new=new, name=name: service.set_task_status(c.store, c.user, t, new, actor(c), assignee=name), tr("Task updated.", "حُدّثت المهمة."))
            if can(c, "inspect") and t["status"] in ("assigned", "in_progress", "follow_up"):
                if t["status"] != "in_progress":
                    if st.button(tr("Start inspection", "بدء الفحص"), key=f"go_{t['id']}", type="primary", icon=":material/play_arrow:"):
                        attempt(lambda t=t: service.set_task_status(c.store, c.user, t, "in_progress", actor(c)), tr("Inspection started. Fill in the form when you finish.", "بدأ الفحص. عبّئ النموذج عند الانتهاء."))
                else:
                    _inspection_form(c, t)
            if t["status"] == "completed":
                st.button(tr("Open the inspection record", "فتح سجل الفحص"), key=f"rec_{t['id']}", icon=":material/fact_check:", on_click=go, args=("records",), kwargs={"task_id": t["id"]})
            with st.expander(tr("Status history", "سجل الحالة")):
                md("<ul class='why'>" + "".join(f"<li>{ltr(e['at'][:16].replace('T', ' '))} UTC · {esc(L('ts_' + e['status'], ar))} · {esc(e['by'])}</li>" for e in t["log"]) + "</ul>")
    if can(c, "tasks") and c.a is not None:
        section(tr("Plan other inspections", "تخطيط فحوص أخرى"))
        with st.expander(tr("Control sample: zones without an alert", "عينة ضبط: نطاقات بلا تنبيه"), icon=":material/shuffle:"):
            md(f"<div class='muted'>{tr('Missed issues can only be found by also visiting zones SATRA did not flag. The zones are drawn at random.', 'لا يمكن اكتشاف الحالات الفائتة إلا بزيارة نطاقات لم تنبّه عنها ساترا أيضًا. تُختار النطاقات عشوائيًا.')}</div>")
            with st.form("f_control", border=False):
                x, y = st.columns(2)
                k = x.number_input(tr("Number of zones", "عدد النطاقات"), 1, 8, 3)
                name = _assignee_input(c, y, tr("Assign to (inspector)", "إسناد إلى (المفتش)"))
                if st.form_submit_button(tr("Create control tasks", "إنشاء مهام الضبط")):
                    here = records(c, "task")
                    picked = ops.control_sample(c.a.results, here, int(k), seed=len(here) + 1)
                    if not picked:
                        st.warning(tr("No zone without an alert is available.", "لا يوجد نطاق متاح بلا تنبيه."))
                    else:
                        attempt(lambda: [service.create_task(c.store, c.user, site=c.site, zone_id=z, actor=actor(c), assignee=name, due=(c.today + dt.timedelta(days=7)).isoformat(), origin="control") for z in picked],
                                tr("Control tasks created: ", "أُنشئت مهام الضبط: ") + "، ".join(picked))
        with st.expander(tr("Inspect a specific zone", "فحص نطاق محدد"), icon=":material/add_task:"):
            z = st.selectbox(L("zone", ar), [r["zone_id"] for r in c.a.results], key="tk_zone")
            al = next((x for x in records(c, "alert") if x["zone_id"] == z and x["status"] in ("new", "acknowledged")), None)
            if any(x["zone_id"] == z and x["status"] in ops.OPEN_TASK for x in records(c, "task")):
                note(tr("This zone already has an open task.", "لهذا النطاق مهمة مفتوحة."))
            else:
                _task_form(c, "manual", zone=z, alert=al)


# ------------------------------------------------------------------------------------------------ 7. records
def records_page(c: Ctx) -> None:
    ar = is_ar()
    title(tr("Inspection records", "سجلات الفحص"), tr("What the satellite signalled, what the inspector found, and what the specialist decided.", "ما أشارت إليه الأقمار الصناعية، وما وجده المفتش، وما قرره المختص."))
    a, b, d = st.columns(3)
    scope = _site_filter(c, a, "rc_site")
    ver = b.selectbox(tr("Verification", "التحقق"), ["all", "waiting", "done"], format_func={"all": tr("All", "الكل"), "waiting": L("k_awaiting_verification", ar), "done": tr("Verified", "متحقق منها")}.get, key=f"rc_ver_{ar}")
    out = d.selectbox(L("result", ar), ["all", *ops.OUTCOMES], format_func=_opt("out_"), key=f"rc_out_{ar}")
    rows = [i for i in records(c, "inspection", scope) if any(s["id"] == i["site_id"] for s in c.sites)]
    rows = [i for i in rows if (ver == "all" or i["verified"] == (ver == "done")) and (out == "all" or i["outcome"] == out)]
    rows.sort(key=lambda i: i["task_id"] != st.session_state.get("task_id"))
    if not rows:
        empty(tr("No inspection record matches. Records appear here after an inspector submits the form.", "لا يوجد سجل مطابق. تظهر السجلات هنا بعد أن يرسل المفتش النموذج."))
        demo_loader(c, "rc_demo")
    photos = records(c, "photo", None) if any(i.get("n_photos") for i in rows) else []
    for i in rows[:MAX_LIST]:
        with st.container(border=True, key=f"card_in_{i['id']}"):
            md(f"<div class='zone-card' style='border:0;padding:0'><div class='top'><span class='z'>{tr('Zone', 'النطاق')} {i['zone_id']}</span>{class_chip(i['data_class'])}"
               f"<span class='chip {'ok' if i['verified'] else 'wait'}'>{esc(L('out_' + i['outcome'], ar))}{'' if i['verified'] else ' · ' + esc(tr('provisional', 'مبدئي'))}</span></div></div>")
            ev = i.get("satellite_evidence")
            md(f"<div class='two'><div><b>{tr('Satellite signal', 'الإشارة الفضائية')}</b><div class='s'>{cat_pill(i['satellite_category'])} {ltr(str(ev['score']) + '/100') if ev else ''}</div>"
               f"<div class='muted'>{rich(priority.headline(ev, ar)) if ev else tr('Not flagged: inspected as a control or manual task.', 'لم يُنبَّه عنه: فُحص ضمن عينة ضبط أو مهمة يدوية.')}</div></div>"
               f"<div><b>{tr('Field finding', 'النتيجة الميدانية')}</b><div class='s'>{esc(L('find_' + i['finding'], ar))} · {esc(L('cond_' + i['condition'], ar))}</div>"
               f"<div class='muted'>{rich(i['observations'])}</div></div></div>")
            gps = ltr(f"{i['gps_lat']:.5f}, {i['gps_lon']:.5f}") if i.get("gps_lat") is not None else "—"
            _facts([(L("site", ar), esc(_site_label(c, i["site_id"]))), (L("inspector", ar), esc(i["inspector"])), (L("inspection_time", ar), ltr(i["started_at"][:16].replace("T", " "))), (L("minutes", ar), num(i["minutes"], 0)),
                    (L("causes", ar), esc("، ".join(L("cause_" + x, ar) for x in i["causes"]) or "—")), (tr("Recommended action", "الإجراء الموصى به"), esc(i.get("action") or "—")), ("GPS", gps)])
            pics = [p for p in photos if p["inspection_id"] == i["id"]]
            if pics:
                for col, p in zip(st.columns(MAX_PHOTOS), pics):
                    col.image(base64.b64decode(p["jpeg"]), width="stretch")
            if i["verified"]:
                rated = f" · {tr('specialist rating', 'تقدير المختص')}: {esc(L('cat_' + i['specialist_priority'], ar))}" if i.get("specialist_priority") else ""
                md(f"<div class='muted'><b>{L('verified_by', ar)}:</b> {esc(i['verified_by'])}, {ltr(i['verified_at'][:10])}{rated}. {rich(i.get('verification_note') or '')}</div>")
            elif can(c, "verify"):
                opts = ["confirmed", "false_positive", "inconclusive"] if i["alert_id"] else ["missed_issue", "no_issue", "inconclusive"]
                with st.expander(tr("Verify this result (specialist)", "التحقق من هذه النتيجة (المختص)"), icon=":material/verified:", expanded=i["task_id"] == st.session_state.get("task_id")):
                    with st.form(f"f_ver_{i['id']}", border=False):
                        x, y, z = st.columns(3)
                        res = x.selectbox(tr("Decision", "القرار"), opts, index=opts.index(i["outcome"]), format_func=_opt("out_", False))
                        rate = y.selectbox(tr("Your own priority rating", "تقديرك للأولوية"), ["none", "HIGH", "REVIEW", "NORMAL"], format_func=lambda k: tr("Not rated", "بلا تقدير") if k == "none" else L("cat_" + k, ar),
                                           help=tr("Used to measure agreement between SATRA and specialists.", "يُستخدم لقياس التوافق بين ساترا والمختصين."))
                        name = z.text_input(tr("Specialist name", "اسم المختص"), value=c.user["name"], max_chars=60, disabled=not c.user["demo"])
                        txt = st.text_input(tr("Reason (optional)", "السبب (اختياري)"), max_chars=300)
                        if st.form_submit_button(tr("Save decision", "حفظ القرار"), type="primary"):
                            attempt(lambda i=i, res=res, rate=rate, name=name, txt=txt: service.verify(c.store, c.user, i, outcome=res, specialist=name, specialist_priority=None if rate == "none" else rate, note=txt),
                                    tr("Decision saved. KPIs were updated.", "حُفظ القرار وحُدّثت المؤشرات."))
            else:
                st.caption(tr("Waiting for an environmental specialist to verify.", "بانتظار تحقق مختص بيئي."))
