"""Explainable inspection-priority engine (change over time, per analysis zone).

Follows the priority definition in the official deliverables: *severity of change, persistence and site importance*,
with a stated reason for every alert. Works on each zone's OWN history, so the same method applies to dense irrigated
vegetation and to sparse young planting, where absolute index thresholds are meaningless.

    score (0-100) = importance x (40 magnitude + 30 persistence + 20 agreement + 10 unusual pattern)

The score is a HEURISTIC ORDERING, not a probability, and is not field-calibrated. All constants below are provisional
and are to be calibrated in the proposed field trial. An alert means "unusual change - inspect", never a diagnosis.
Pure pandas/numpy: no Streamlit, no Earth Engine.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

INDICATORS = ("NDVI", "NDRE", "NDMI")
WEIGHTS = {"magnitude": 40, "persistence": 30, "agreement": 20, "unusual": 10}
FULL_SCALE = {"NDVI": 0.40, "NDRE": 0.40, "NDMI": 0.12}  # drop that scores 100 % (relative, relative, absolute)
NOTABLE = {"NDVI": 0.10, "NDRE": 0.10, "NDMI": 0.03}     # smaller drops are treated as ordinary variation
MIN_ABS = {"NDVI": 0.02, "NDRE": 0.015, "NDMI": 0.0}     # ... and so are tiny absolute changes (sensor noise)
LST_NOTABLE_C = 1.5       # zone became this much warmer relative to the site than it used to be
GAP_DAYS = 15             # the baseline window ends this many days before the latest observation
RECENT_N = 4              # persistence is judged on this many latest clear observations
MIN_RECENT, MIN_BASELINE = 2, 3
MIN_CLEAR = 0.60          # a zone observation needs this share of cloud-free pixels
MIN_BASE_NDVI = 0.15      # about bare arid soil: below this there is no vegetation signal whose decline could be assessed
SUDDEN = 2.0              # a latest-image drop of >= 2 x NOTABLE is worth a review even before persistence is confirmed
HIGH, REVIEW = 60, 35     # category limits on the 0-100 score
SEASON_SHARE = 0.5        # half of a site-wide decline is attributed to season / site-wide conditions
IMPORTANCE = {"low": 0.9, "normal": 1.0, "high": 1.15}

CATEGORIES = ("HIGH", "REVIEW", "NORMAL", "NO_VEG", "NO_DATA")


def _drop(ind: str, base: float, now: float) -> float:
    """Decline as the unit used by FULL_SCALE / NOTABLE (relative for NDVI, NDRE; absolute for NDMI). + = decline."""
    if not (np.isfinite(base) and np.isfinite(now)):
        return np.nan
    d = base - now
    if ind == "NDMI":
        return d
    return d / max(abs(base), 0.05) if abs(d) >= MIN_ABS[ind] else 0.0


def drop_hazy_dates(series: pd.DataFrame, rel: float = 0.25, max_gap: int = 15) -> tuple[pd.DataFrame, list[str]]:
    """Remove dates on which the WHOLE site dips and immediately recovers (haze / thin cloud missed by the mask).

    A date goes only if the site-median NDVI is more than `rel` below BOTH neighbouring clear dates (within `max_gap`
    days). Real decline does not vanish within days across all zones. The latest date has no later neighbour, so it is
    never removed: a hazy newest image can at most cause a review, because high priority needs two consecutive images.
    """
    ok = series[series.clear >= MIN_CLEAR] if not series.empty else series
    if ok.empty:
        return series, []
    m, bad = ok.groupby("date").NDVI.median().sort_index(), []
    for i in range(1, len(m) - 1):
        near = (m.index[i] - m.index[i - 1]).days <= max_gap and (m.index[i + 1] - m.index[i]).days <= max_gap
        if near and m.iloc[i] < (1 - rel) * min(m.iloc[i - 1], m.iloc[i + 1]):
            bad.append(m.index[i])
    return series[~series.date.isin(bad)], [d.strftime("%Y-%m-%d") for d in bad]


def _windows(z: pd.DataFrame, baseline_days: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    last = z.date.max()
    end = last - pd.Timedelta(days=GAP_DAYS)
    base = z[(z.date <= end) & (z.date > end - pd.Timedelta(days=baseline_days))]
    return z.tail(RECENT_N), base


def lst_shift(lst: pd.DataFrame | None, zone_id: str, baseline_days: int) -> dict:
    """Change of a zone's temperature offset from the site median (removes weather, keeps the zone's own warming)."""
    out = {"now": np.nan, "prev": np.nan, "offset_change": np.nan, "date": None, "n": 0}
    if lst is None or lst.empty:
        return out
    wide = lst.pivot_table(index="date", columns="zone_id", values="LST").sort_index()
    if zone_id not in wide:
        return out
    s = wide[zone_id].dropna()
    if s.empty:
        return out
    out.update(now=float(s.iloc[-1]), prev=float(s.iloc[-2]) if len(s) > 1 else np.nan,
               date=s.index[-1].strftime("%Y-%m-%d"), n=int(len(s)))
    off = (wide[zone_id] - wide.median(axis=1)).dropna()
    base = off[(off.index < off.index[-1]) & (off.index > off.index[-1] - pd.Timedelta(days=baseline_days + GAP_DAYS))]
    if len(base) >= 2:
        out["offset_change"] = float(off.iloc[-1] - base.median())
    return out


def confidence(n_recent: int, n_base: int, clear: float, age_gap_days: float) -> str:
    """Strength of the DATA behind the score (not the probability that the alert is right)."""
    if n_base >= 6 and n_recent >= RECENT_N and clear >= 0.9 and age_gap_days <= 12:
        return "high"
    if n_base >= 4 and n_recent >= 3 and clear >= 0.75:
        return "medium"
    return "low"


def assess_site(series: pd.DataFrame, lst: pd.DataFrame | None = None, *, baseline_days: int = 60,
                unusual_share: dict | None = None, contamination: float = 0.05,
                importance: dict | str = "normal", zone_ids: list[str] | None = None) -> list[dict]:
    """Assess every zone. `series`: date, zone_id, NDVI, NDRE, NDMI, clear (0-1). Returns zones sorted by priority."""
    ids = zone_ids or sorted(series.zone_id.unique())
    ok = series[series.clear >= MIN_CLEAR].dropna(subset=["NDVI"]).sort_values("date") if not series.empty else series
    raw = {}
    for zid in ids:
        z = ok[ok.zone_id == zid] if not ok.empty else ok
        if z.empty:
            raw[zid] = None
            continue
        recent, base = _windows(z, baseline_days)
        ind = {}
        for i in INDICATORS:
            b = float(base[i].median()) if base[i].notna().any() else np.nan
            now = float(recent[i].tail(2).median()) if recent[i].notna().any() else np.nan
            vals = z[i].dropna()
            ind[i] = {"now": float(vals.iloc[-1]) if len(vals) else np.nan,
                      "prev": float(vals.iloc[-2]) if len(vals) > 1 else np.nan,
                      "baseline": b, "drop": _drop(i, b, now),
                      "below": [bool(_drop(i, b, v) >= NOTABLE[i]) if np.isfinite(b) else False for v in recent[i]]}
        raw[zid] = {"z": z, "recent": recent, "base": base, "ind": ind}
    enough = [r for r in raw.values() if r and len(r["recent"]) >= MIN_RECENT and len(r["base"]) >= MIN_BASELINE]
    site_drop = {i: max(0.0, float(np.nanmedian([r["ind"][i]["drop"] for r in enough]))) if len(enough) >= 4 else 0.0
                 for i in INDICATORS}

    out = []
    for zid in ids:
        imp = importance.get(zid, "normal") if isinstance(importance, dict) else importance
        rec = {"zone_id": zid, "score": None, "category": "NO_DATA", "components": {}, "reasons": [], "indicators": {},
               "confidence": "low", "importance": imp, "persistence": 0, "n_recent": 0, "n_baseline": 0,
               "first_date": None, "last_date": None, "baseline_from": None, "baseline_to": None, "clear": np.nan,
               "lst": lst_shift(lst, zid, baseline_days), "unusual_share": (unusual_share or {}).get(zid)}
        r = raw[zid]
        if r is None:
            rec["reasons"] = [{"code": "no_obs"}]
            out.append(rec)
            continue
        z, recent, base, ind = r["z"], r["recent"], r["base"], r["ind"]
        d = lambda t: t.strftime("%Y-%m-%d")  # noqa: E731
        rec.update(n_recent=len(recent), n_baseline=len(base), indicators=ind, first_date=d(recent.date.min()),
                   last_date=d(recent.date.max()), clear=float(recent.clear.mean()),
                   baseline_from=d(base.date.min()) if len(base) else None, baseline_to=d(base.date.max()) if len(base) else None)
        if len(recent) < MIN_RECENT or len(base) < MIN_BASELINE:
            rec["reasons"] = [{"code": "few_obs", "recent": len(recent), "base": len(base)}]
            out.append(rec)
            continue
        if ind["NDVI"]["baseline"] < MIN_BASE_NDVI:
            rec.update(category="NO_VEG", reasons=[{"code": "no_veg", "base": ind["NDVI"]["baseline"]}])
            out.append(rec)
            continue

        eff = {i: ind[i]["drop"] - SEASON_SHARE * site_drop[i] for i in INDICATORS if np.isfinite(ind[i]["drop"])}
        mags = {i: float(np.clip(v / FULL_SCALE[i], 0, 1)) for i, v in eff.items()}
        declined = [i for i in eff if ind[i]["drop"] >= NOTABLE[i] and eff[i] > 0]
        # persistence: consecutive latest observations in which at least one vegetation indicator stays below baseline
        flags = [any(ind[i]["below"][k] for i in ("NDVI", "NDRE")) for k in range(len(recent))]
        run = 0
        for f in reversed(flags):
            if not f:
                break
            run += 1
        sudden = run == 1 and any(ind[i]["now"] == ind[i]["now"] and _drop(i, ind[i]["baseline"], ind[i]["now"]) >= SUDDEN * NOTABLE[i]
                                  for i in ("NDVI", "NDRE"))
        lst_warm = np.isfinite(rec["lst"]["offset_change"]) and rec["lst"]["offset_change"] >= LST_NOTABLE_C
        share = rec["unusual_share"]
        unusual = float(np.clip((share / contamination - 1) / 2, 0, 1)) if share is not None and np.isfinite(share) else 0.0
        comp = {"magnitude": max(mags.values(), default=0.0), "persistence": run / RECENT_N,
                "agreement": (len(declined) + lst_warm) / (len(INDICATORS) + 1), "unusual": unusual}
        points = {k: round(WEIGHTS[k] * v, 1) for k, v in comp.items()}
        score = int(round(min(100.0, IMPORTANCE.get(imp, 1.0) * sum(points.values()))))
        # a single image or a single indicator can ask for a review, never for a high priority
        if score >= HIGH and run >= 2 and len(declined) >= 2:
            cat = "HIGH"
        elif score >= REVIEW or (run >= 2 and declined) or sudden:
            cat = "REVIEW"
        else:
            cat = "NORMAL"

        reasons = [{"code": "drop", "ind": i, "drop": float(ind[i]["drop"]), "from": ind[i]["baseline"], "to": ind[i]["now"]}
                   for i in sorted(declined, key=lambda i: -mags[i])]
        if run:
            reasons.append({"code": "persist", "k": run, "n": len(recent), "since": d(recent.date.iloc[len(recent) - run])})
        if lst_warm:
            reasons.append({"code": "lst", "v": float(rec["lst"]["offset_change"]), "date": rec["lst"]["date"]})
        if unusual > 0:
            reasons.append({"code": "unusual", "share": float(share)})
        if site_drop["NDVI"] >= NOTABLE["NDVI"]:
            reasons.append({"code": "site_wide", "drop": site_drop["NDVI"]})
        if not declined and not run:
            reasons.append({"code": "stable"})
        gap = (recent.date.max() - recent.date.iloc[-2]).days
        rec.update(score=score, category=cat, components=points, reasons=reasons, persistence=run, declined=declined,
                   confidence=confidence(len(recent), len(base), rec["clear"], gap))
        out.append(rec)
    order = {c: i for i, c in enumerate(CATEGORIES)}
    return sorted(out, key=lambda r: (order[r["category"]], -(r["score"] or 0), r["zone_id"]))


# ---------------------------------------------------------------------------------------------- explanations
NAMES = {"NDVI": ("vegetation greenness (NDVI)", "خضرة الغطاء النباتي (NDVI)"),
         "NDRE": ("red-edge vegetation response (NDRE)", "استجابة الحافة الحمراء (NDRE)"),
         "NDMI": ("canopy-moisture indicator (NDMI)", "مؤشر رطوبة الغطاء النباتي (NDMI)")}


def reason_text(r: dict, ar: bool) -> str:
    c = r["code"]
    if c == "drop":
        r = {**r, **{k: round(r[k], 2) + 0.0 for k in ("from", "to")}}  # + 0.0 avoids "-0.00"
        n = NAMES[r["ind"]][1 if ar else 0]
        if r["ind"] == "NDMI":
            return (f"انخفض {n} بمقدار {r['drop']:.2f} عن خط الأساس (من {r['from']:.2f} إلى {r['to']:.2f})." if ar else
                    f"The {n} fell {r['drop']:.2f} below its baseline (from {r['from']:.2f} to {r['to']:.2f}).")
        return (f"انخفضت {n} بنسبة {r['drop']:.0%} عن خط الأساس (من {r['from']:.2f} إلى {r['to']:.2f})." if ar else
                f"The {n} fell {r['drop']:.0%} below its baseline (from {r['from']:.2f} to {r['to']:.2f}).")
    if c == "persist":
        if r["k"] == 1:
            return ("ظهر الانخفاض في أحدث صورة فقط، ولم يتأكد استمراره بعد." if ar else
                    "The decline appears only in the latest image; its persistence is not confirmed yet.")
        return (f"استمر الانخفاض في آخر {r['k']} من {r['n']} صور صافية، منذ {r['since']}." if ar else
                f"The decline persisted in the last {r['k']} of {r['n']} clear images, since {r['since']}.")
    return {
        "lst": (f"The surface became {r.get('v', 0):.1f} °C warmer relative to the rest of the site than it used to be (supporting signal only).",
                f"ازدادت حرارة السطح {r.get('v', 0):.1f} °م مقارنةً ببقية الموقع عما كانت عليه (إشارة مساندة فقط)."),
        "unusual": (f"Isolation Forest marked {r.get('share', 0):.0%} of the sampled pixels as unusual within this site (secondary hint).",
                    f"صنّف نموذج Isolation Forest نسبة {r.get('share', 0):.0%} من البكسلات المأخوذة كأنماط غير معتادة داخل الموقع (تلميح ثانوي)."),
        "site_wide": (f"The whole site declined by about {r.get('drop', 0):.0%}; season or site-wide conditions may explain part of the change.",
                      f"انخفض الموقع كله بنحو {r.get('drop', 0):.0%}؛ وقد يفسر الموسم أو ظروف عامة جزءًا من التغير."),
        "stable": ("No notable decline relative to this zone's own history.", "لا يوجد انخفاض يُذكر مقارنةً بسجل هذا النطاق نفسه."),
        "no_obs": ("No sufficiently clear satellite observation in the selected period.", "لا توجد ملاحظة فضائية صافية كافية في الفترة المحددة."),
        "few_obs": (f"Too few clear observations to compare ({r.get('recent', 0)} recent, {r.get('base', 0)} in the baseline period).",
                    f"عدد الملاحظات الصافية غير كافٍ للمقارنة ({r.get('recent', 0)} حديثة، و{r.get('base', 0)} في فترة الأساس)."),
        "no_veg": ("No measurable vegetation signal in the baseline period, so a decline cannot be assessed from space at this resolution.",
                   "لا توجد إشارة نباتية قابلة للقياس في فترة الأساس، لذلك لا يمكن تقييم التراجع من الفضاء بهذه الدقة المكانية."),
    }[c][1 if ar else 0]


def headline(rec: dict, ar: bool) -> str:
    """One sentence generated only from this zone's own evidence."""
    cat, dec = rec["category"], rec.get("declined") or []
    if cat in ("NO_DATA", "NO_VEG") or not rec["reasons"]:
        return reason_text(rec["reasons"][0], ar) if rec["reasons"] else ""
    if cat == "NORMAL":
        return reason_text({"code": "stable"}, ar) if not dec else (
            "تغير محدود ضمن التباين المعتاد لهذا النطاق." if ar else "Limited change within this zone's ordinary variation.")
    parts = [NAMES[i][1 if ar else 0] for i in dec] or [NAMES["NDVI"][1 if ar else 0]]
    names = " و".join(parts) if ar else ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]
    k = rec["persistence"]
    if ar:
        tail = f" مستمر في آخر {k} صور" if k >= 3 else " مستمر في آخر صورتين" if k == 2 else " في أحدث صورة فقط"
        return ("أولوية فحص عالية: " if cat == "HIGH" else "يحتاج إلى مراجعة: ") + f"تراجع في {names}{tail}."
    tail = f" sustained over the last {k} images" if k >= 2 else " in the latest image only"
    return ("High inspection priority: " if cat == "HIGH" else "Review needed: ") + f"decline in {names}{tail}."


def action_text(category: str, ar: bool) -> str:
    return {
        "HIGH": ("Assign a field inspection first; check planting condition, irrigation delivery, soil, pests and recent maintenance before concluding a cause.",
                 "أسند فحصًا ميدانيًا أولًا، وافحص حالة الأشجار ووصول الري والتربة والآفات وأعمال الصيانة الأخيرة قبل تحديد السبب."),
        "REVIEW": ("Review the trend and recent site activity; inspect if the next clear image confirms the change.",
                   "راجع الاتجاه الزمني والأعمال الأخيرة في الموقع، وافحص ميدانيًا إذا أكدت الصورة الصافية التالية التغير."),
        "NORMAL": ("Continue routine monitoring; include some of these zones as control samples to detect missed issues.",
                   "استمر في المتابعة الدورية، وأدرج بعض هذه النطاقات عينةَ ضبط لاكتشاف الحالات الفائتة."),
        "NO_VEG": ("Check in the field whether planting exists here; this zone cannot be monitored for decline from this imagery.",
                   "تحقق ميدانيًا من وجود زراعة هنا؛ فلا يمكن متابعة التراجع في هذا النطاق من هذه الصور."),
        "NO_DATA": ("Wait for a clear image or widen the analysis period.", "انتظر صورة صافية أو وسّع فترة التحليل."),
    }[category][1 if ar else 0]
