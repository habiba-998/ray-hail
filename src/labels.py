"""Shared bilingual vocabulary (English, Arabic) for the interface and the exported reports - one term per concept."""
from __future__ import annotations

# data classification shown on every screen and file
CLASS = {
    "REAL": ("REAL DATA – satellite observations", "بيانات حقيقية – رصد فضائي"),
    "SIMULATED": ("DEMONSTRATION – simulated data", "توضيحي – بيانات محاكاة"),
    "PENDING": ("PENDING VALIDATION – field record awaiting a specialist", "بانتظار التحقق – سجل ميداني ينتظر المختص"),
    "FIELD_VERIFIED": ("FIELD-VERIFIED – confirmed by a specialist", "متحقق منه ميدانيًا – أكده مختص"),
    "UNAVAILABLE": ("DATA UNAVAILABLE", "البيانات غير متاحة"),
}

_T: dict[str, tuple[str, str]] = {
    # categories, confidence
    "cat_HIGH": ("High inspection priority", "أولوية فحص عالية"), "cat_REVIEW": ("Unusual – review", "غير معتاد – يحتاج إلى مراجعة"),
    "cat_NORMAL": ("No unusual change", "لا تغير غير معتاد"), "cat_NO_VEG": ("No measurable vegetation", "لا غطاء نباتي قابل للقياس"),
    "cat_NO_DATA": ("Insufficient data", "بيانات غير كافية"),
    "conf_high": ("High", "مرتفعة"), "conf_medium": ("Medium", "متوسطة"), "conf_low": ("Low", "منخفضة"),
    # statuses
    "al_new": ("New", "جديد"), "al_acknowledged": ("Acknowledged", "تم الاطلاع"), "al_tasked": ("Inspection task created", "حُوّل إلى مهمة"),
    "al_closed": ("Closed after verification", "مغلق بعد التحقق"),
    "ts_pending": ("Pending", "بانتظار الإسناد"), "ts_assigned": ("Assigned", "مُسندة"), "ts_in_progress": ("In progress", "قيد التنفيذ"),
    "ts_completed": ("Completed", "مكتملة"), "ts_follow_up": ("Requires follow-up", "تتطلب متابعة"), "ts_not_verified": ("Not verified", "لم يتم التحقق"),
    "pr_urgent": ("Urgent", "عاجلة"), "pr_normal": ("Normal", "عادية"), "pr_low": ("Low", "منخفضة"),
    "or_alert": ("Satellite alert", "تنبيه فضائي"), "or_control": ("Control sample", "عينة ضبط"), "or_manual": ("Manual", "يدوية"),
    # inspection vocabulary
    "cond_good": ("Good condition", "حالة جيدة"), "cond_partly_affected": ("Partly affected", "متأثر جزئيًا"),
    "cond_strongly_affected": ("Strongly affected", "متأثر بشدة"), "cond_dead_or_missing": ("Dead or missing plants", "نباتات ميتة أو مفقودة"),
    "cond_no_planting": ("No planting here", "لا توجد زراعة هنا"),
    "find_problem": ("A problem was found", "وُجدت مشكلة"), "find_no_problem": ("No problem was found", "لم توجد مشكلة"),
    "find_unclear": ("Unclear", "غير واضح"),
    "cause_irrigation": ("Irrigation delivery", "وصول الري"), "cause_soil_salinity": ("Soil or salinity", "التربة أو الملوحة"),
    "cause_pest_disease": ("Pests or disease", "آفات أو أمراض"), "cause_heat_drought": ("Heat or drought", "حرارة أو جفاف"),
    "cause_mechanical": ("Mechanical damage", "ضرر ميكانيكي"), "cause_maintenance": ("Maintenance or pruning", "صيانة أو تقليم"),
    "cause_season_harvest": ("Season, mowing or harvest", "الموسم أو القص أو الحصاد"), "cause_planting_failure": ("Planting failure", "فشل في الزراعة"),
    "cause_other": ("Other", "أخرى"),
    "out_confirmed": ("Alert confirmed", "تنبيه مؤكد"), "out_false_positive": ("False positive", "إنذار خاطئ"),
    "out_missed_issue": ("Missed issue", "حالة فائتة"), "out_no_issue": ("Correctly not flagged", "غير مُنبَّه عنه بشكل صحيح"),
    "out_inconclusive": ("Inconclusive", "غير حاسم"),
    # columns
    "zone": ("Zone", "النطاق"), "category": ("Priority", "الأولوية"), "score": ("Score", "الدرجة"), "latest": ("Latest", "الأحدث"),
    "baseline": ("Baseline", "خط الأساس"), "persistence": ("Persistence (images)", "الاستمرار (صور)"), "confidence": ("Data strength", "قوة البيانات"),
    "last_obs": ("Last observation", "آخر ملاحظة"), "explanation": ("Why", "السبب"), "status": ("Status", "الحالة"), "result": ("Result", "النتيجة"),
    "created": ("Created (UTC)", "الإنشاء (UTC)"), "data_class": ("Data class", "تصنيف البيانات"), "assignee": ("Assigned to", "المكلَّف"),
    "priority": ("Urgency", "الاستعجال"), "due": ("Due date", "تاريخ الاستحقاق"), "origin": ("Origin", "المصدر"), "instructions": ("Instructions", "التعليمات"),
    "inspector": ("Inspector", "المفتش"), "inspection_time": ("Inspection start", "بداية الفحص"), "minutes": ("Minutes", "الدقائق"),
    "condition": ("Vegetation condition", "حالة الغطاء النباتي"), "finding": ("Finding", "النتيجة الميدانية"), "verified_by": ("Verified by", "تحقق منه"),
    "awaiting": ("awaiting verification", "بانتظار التحقق"), "observations": ("Field observations", "الملاحظات الميدانية"),
    "causes": ("Possible causes (observed)", "أسباب محتملة (ملاحظة)"), "item": ("Item", "البند"), "value": ("Value", "القيمة"), "month": ("Month", "الشهر"),
    # KPIs
    "k_active_alerts": ("Active alerts", "التنبيهات النشطة"), "k_high_alerts": ("High-priority zones", "نطاقات عالية الأولوية"),
    "k_pending_tasks": ("Open inspections", "فحوص مفتوحة"), "k_inspections": ("Completed inspections", "فحوص منجزة"),
    "k_awaiting_verification": ("Awaiting verification", "بانتظار التحقق"), "k_confirmed": ("Confirmed findings", "نتائج مؤكدة"),
    "k_false_positive": ("False positives", "إنذارات خاطئة"), "k_missed": ("Missed issues found", "حالات فائتة مكتشفة"),
    "k_mean_decision_min": ("Avg. alert-to-decision time (min)", "متوسط زمن القرار بعد التنبيه (د)"),
    "k_mean_inspection_min": ("Avg. inspection time (min)", "متوسط وقت الفحص (د)"),
    # report
    "site": ("Site", "الموقع"), "coverage": ("Coverage", "التغطية"), "grid_cells": ("analysis grid cells", "خلية تحليل"), "sources": ("Sources", "المصادر"),
    "sources_real": ("Sentinel-2 L2A (10–20 m) and Landsat 8/9 surface temperature (100 m) via Google Earth Engine",
                     "Sentinel-2 L2A (10–20 م) وحرارة السطح من Landsat 8/9 (100 م) عبر Google Earth Engine"),
    "sources_demo": ("Simulated reflectance and temperature (no satellite data)", "انعكاس وحرارة محاكاة (لا توجد بيانات فضائية)"),
    "period": ("Analysis period", "فترة التحليل"), "n_images": ("Clear observation dates", "تواريخ الملاحظات الصافية"), "generated": ("Generated", "تاريخ الإنشاء"),
    "summary": ("Summary", "الملخص"), "zones": ("Zones", "النطاقات"), "alerts": ("Alerts", "التنبيهات"), "tasks": ("Tasks", "المهام"),
    "inspections": ("Inspections", "الفحوص"), "time_series": ("Time series", "السلسلة الزمنية"), "limits": ("Data-quality limitations", "حدود البيانات والمنهجية"),
    "report_title": ("Vegetation monitoring and field inspection report", "تقرير متابعة الغطاء النباتي والفحص الميداني"),
    "report_demo": ("DEMONSTRATION REPORT – simulated data, not a real site", "تقرير توضيحي – بيانات محاكاة وليست موقعًا حقيقيًا"),
    "exec_summary": ("1. Executive summary", "1. الملخص التنفيذي"),
    "exec_text": ("As of {date}, {high} of {total} zones have high inspection priority and {rev} need review. {insp} field inspections were recorded: "
                  "{conf} alerts confirmed, {fp} false positives, {wait} awaiting specialist verification. Alerts are satellite-based signals that ask for "
                  "an inspection; only field-verified results describe the actual condition.",
                  "حتى تاريخ {date}: {high} من أصل {total} نطاقًا بأولوية فحص عالية، و{rev} تحتاج إلى مراجعة. سُجّل {insp} فحصًا ميدانيًا: {conf} تنبيهًا مؤكدًا، "
                  "و{fp} إنذارًا خاطئًا، و{wait} بانتظار تحقق المختص. التنبيهات إشارات فضائية تستدعي الفحص، ولا تصف الحالة الفعلية إلا النتائج المتحقق منها ميدانيًا."),
    "sec_data": ("2. Site and satellite data", "2. الموقع والبيانات الفضائية"),
    "sec_priority": ("3. Priority zones and reasons (model output)", "3. النطاقات ذات الأولوية وأسبابها (مخرجات التحليل)"),
    "no_flagged": ("No zone shows an unusual change in this period.", "لا يظهر في أي نطاق تغير غير معتاد خلال هذه الفترة."),
    "sec_trend": ("4. Indicator trend, site average by month (satellite observation)", "4. اتجاه المؤشرات، متوسط الموقع شهريًا (رصد فضائي)"),
    "sec_field": ("5. Field tasks and findings (field records)", "5. المهام والنتائج الميدانية (سجلات ميدانية)"),
    "no_field": ("No field tasks or inspections have been recorded.", "لم تُسجَّل مهام أو فحوص ميدانية."),
    "sec_kpi": ("6. Operational indicators and verification", "6. مؤشرات التشغيل والتحقق"),
    "verif_text": ("Specialist-verified results: {n} (confirmed {tp}, false positives {fp}, missed {fn}, correctly not flagged {tn}).",
                   "نتائج تحقق منها مختص: {n} (مؤكدة {tp}، إنذارات خاطئة {fp}، حالات فائتة {fn}، غير مُنبَّه عنها بشكل صحيح {tn})."),
    "sec_targets": ("7. Trial targets – to be validated", "7. مستهدفات التجربة – بانتظار التحقق"),
    "targets_text": ("At least 80% classification accuracy, 30% less prioritisation time and 25% less inspection time are TARGETS of the proposed "
                     "eight-week field trial. They are not achieved results.",
                     "دقة تصنيف لا تقل عن 80%، وخفض زمن تحديد الأولويات 30%، وخفض وقت الفحص 25% هي مستهدفات للتجربة الميدانية المقترحة لمدة ثمانية أسابيع، "
                     "وليست نتائج محققة."),
    "sec_next": ("Recommendations for further investigation", "توصيات للمتابعة والتحقق"),
    # limitations (also shown in the app)
    "lim_1": ("The priority score is a heuristic ordering of zones. It is not a probability and has not been calibrated in the field.",
              "درجة الأولوية ترتيب تقريبي للنطاقات، وليست احتمالًا، ولم تُعايَر ميدانيًا."),
    "lim_2": ("A satellite change does not identify its cause and does not prove deterioration or tree mortality: season, pruning, mowing, harvest, irrigation, "
              "pests and dust can look alike.",
              "لا يحدد التغير الفضائي سببه ولا يثبت تدهورًا أو موت أشجار؛ فالموسم والتقليم والقص والحصاد والري والآفات والغبار قد تبدو متشابهة."),
    "lim_3": ("NDMI relates to water in the canopy; it does not measure soil water. Surface temperature alone does not prove stress.",
              "يرتبط NDMI بالماء في الغطاء النباتي ولا يقيس ماء التربة، ولا تثبت حرارة السطح وحدها وجود إجهاد."),
    "lim_4": ("At 10–20 m, young or widely spaced trees cover little of each pixel, so early changes in sparse planting may not be detectable.",
              "بدقة 10–20 م تشغل الأشجار الحديثة أو المتباعدة جزءًا صغيرًا من كل بكسل، وقد لا تُكتشف التغيرات المبكرة في التشجير المتفرق."),
    "lim_5": ("Zones are a regular analysis grid, not planting blocks or project boundaries, unless a boundary was supplied by the user.",
              "النطاقات شبكة تحليل منتظمة وليست قطع زراعة أو حدود مشروع، إلا إذا أدخل المستخدم حدودًا."),
    "lim_6": ("Clouds and dust reduce usable images; Landsat temperature is coarser (100 m) and from other dates than Sentinel-2.",
              "تقلل الغيوم والغبار الصور الصالحة، وحرارة Landsat أخشن دقةً (100 م) ومن تواريخ تختلف عن Sentinel-2."),
    "lim_7": ("The method has so far been exercised on farmland test scenes and a simulated site. It has not been validated on an afforestation site.",
              "جُرّبت المنهجية حتى الآن على مشاهد أراضٍ زراعية وموقع محاكاة، ولم يُتحقق منها على موقع تشجير فعلي."),
}


def L(key: str, ar: bool) -> str:  # noqa: N802 - short on purpose, used everywhere
    return _T[key][1 if ar else 0]
