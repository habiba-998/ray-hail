"""Report export: PDF (Arabic / English), Excel workbook and CSV, built only from the analysis and stored records.

Every section names its evidence type (satellite observation, model output, field finding, recommendation) and every
file states its data class, so a simulated report cannot pass for a real one.
"""
from __future__ import annotations

import datetime as dt
import io
import re

import pandas as pd

from . import brand, ops, priority
from .labels import CLASS, L
from .sites import area_km2, site_name

FONTS = brand.ROOT / "assets" / "fonts"


def _num(v, nd=2, pct=False) -> str:
    return "—" if v is None or v != v else f"{v:.0%}" if pct else f"{v:.{nd}f}"


def zones_table(results: list[dict], ar: bool) -> pd.DataFrame:
    rows = []
    for r in results:
        ind = r["indicators"]
        rows.append({L("zone", ar): r["zone_id"], L("category", ar): L("cat_" + r["category"], ar), L("score", ar): r["score"],
                     **{f"{i} {L('latest', ar)}": ind.get(i, {}).get("now") for i in priority.INDICATORS},
                     **{f"{i} {L('baseline', ar)}": ind.get(i, {}).get("baseline") for i in priority.INDICATORS},
                     f"LST °C {L('latest', ar)}": r["lst"]["now"], L("persistence", ar): r["persistence"],
                     L("confidence", ar): L("conf_" + r["confidence"], ar), L("last_obs", ar): r["last_date"],
                     L("explanation", ar): " ".join(priority.reason_text(x, ar) for x in r["reasons"])})
    return pd.DataFrame(rows)


def alerts_table(alerts: list[dict], ar: bool) -> pd.DataFrame:
    return pd.DataFrame([{L("zone", ar): a["zone_id"], L("category", ar): L("cat_" + a["evidence"]["category"], ar),
                          L("score", ar): a["evidence"]["score"], L("status", ar): L("al_" + a["status"], ar),
                          L("result", ar): L("out_" + a["outcome"], ar) if a.get("outcome") else "", L("last_obs", ar): a["evidence"]["last_date"],
                          L("created", ar): a["created_at"][:16], L("data_class", ar): CLASS[a["data_class"]][1 if ar else 0]} for a in alerts])


def tasks_table(tasks: list[dict], ar: bool) -> pd.DataFrame:
    return pd.DataFrame([{L("zone", ar): t["zone_id"], L("status", ar): L("ts_" + t["status"], ar), L("assignee", ar): t["assignee"],
                          L("priority", ar): L("pr_" + t["priority"], ar), L("due", ar): t["due"] or "", L("origin", ar): L("or_" + t["origin"], ar),
                          L("instructions", ar): t["instructions"], L("created", ar): t["created_at"][:16]} for t in tasks])


def inspections_table(ins: list[dict], ar: bool) -> pd.DataFrame:
    return pd.DataFrame([{L("zone", ar): i["zone_id"], L("inspector", ar): i["inspector"], L("inspection_time", ar): i["started_at"][:16],
                          L("minutes", ar): i["minutes"], L("condition", ar): L("cond_" + i["condition"], ar),
                          L("finding", ar): L("find_" + i["finding"], ar), L("result", ar): L("out_" + i["outcome"], ar),
                          L("verified_by", ar): i.get("verified_by", "") if i["verified"] else L("awaiting", ar),
                          L("observations", ar): i["observations"], L("causes", ar): "، ".join(L("cause_" + c, ar) for c in i["causes"]),
                          L("data_class", ar): CLASS[i["data_class"]][1 if ar else 0]} for i in ins])


def in_period(records: list[dict], since: dt.date | None, until: dt.date | None) -> list[dict]:
    """Records created inside the reporting period (either end may be open). Days are UTC days."""
    lo, hi = since.isoformat() if since else "", until.isoformat() if until else "9999"
    return [r for r in records if lo <= r["created_at"][:10] <= hi]


def info_rows(ctx: dict, ar: bool) -> list[tuple[str, str]]:
    s, a, b = ctx["site"], ctx.get("records_from"), ctx.get("records_to")
    period = [("فترة السجلات الميدانية" if ar else "Field records period", f"{a or '…'} – {b or '…'}")] if a or b else []
    return period + [(L("site", ar), site_name(s, ar)), (L("data_class", ar), CLASS[s["data_class"]][1 if ar else 0]),
            (L("coverage", ar), f"{area_km2(s):.0f} {'كم²' if ar else 'km²'} · 16 {L('grid_cells', ar)}"),
            (L("sources", ar), L("sources_demo" if s["kind"] == "demo" else "sources_real", ar)),
            (L("period", ar), f"{ctx['start']} – {ctx['end']}"), (L("last_obs", ar), ctx["last_date"] or "—"),
            (L("n_images", ar), str(ctx["n_dates"])), (L("generated", ar), dt.datetime.now().strftime("%Y-%m-%d %H:%M"))]


def kpi_rows(k: dict, ar: bool) -> list[tuple[str, str]]:
    keys = ("active_alerts", "high_alerts", "pending_tasks", "inspections", "awaiting_verification", "confirmed", "false_positive", "missed")
    return [(L("k_" + x, ar), str(k[x])) for x in keys] + [(L("k_mean_inspection_min", ar), _num(k["mean_inspection_min"], 0))]


def _safe_cell(v):
    """Text typed by users must not run as a spreadsheet formula (numbers such as -0.05 stay as they are)."""
    if not isinstance(v, str) or v[:1] not in ("=", "+", "-", "@", "\t", "\r"):
        return v
    try:
        float(v)
        return v
    except ValueError:
        return "'" + v


def to_csv(df: pd.DataFrame) -> bytes:
    return df.map(_safe_cell).to_csv(index=False).encode("utf-8-sig")  # BOM: Excel opens Arabic correctly


def to_excel(ctx: dict, ar: bool) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xl:
        sheets = {
            L("summary", ar): pd.DataFrame(info_rows(ctx, ar) + kpi_rows(ctx["kpis"], ar), columns=[L("item", ar), L("value", ar)]),
            L("zones", ar): zones_table(ctx["results"], ar), L("alerts", ar): alerts_table(ctx["alerts"], ar),
            L("tasks", ar): tasks_table(ctx["tasks"], ar), L("inspections", ar): inspections_table(ctx["inspections"], ar),
            L("time_series", ar): ctx["series"].assign(date=ctx["series"].date.dt.strftime("%Y-%m-%d")).round(4),
            L("limits", ar): pd.DataFrame({L("limits", ar): [L(f"lim_{i}", ar) for i in range(1, 8)]})}
        for name, df in sheets.items():
            df.map(_safe_cell).to_excel(xl, sheet_name=name[:31], index=False)
            ws = xl.sheets[name[:31]]
            ws.sheet_view.rightToLeft = ar
            ws.freeze_panes = "A2"
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(60, max(len(str(c.value or "")) for c in col[:60]) + 3)
    return buf.getvalue()


def to_pdf(ctx: dict, ar: bool) -> bytes:
    from fpdf import FPDF
    from fpdf.enums import XPos, YPos

    hexrgb = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))  # noqa: E731
    green, navy, line, muted = (hexrgb(brand.PALETTE[k]) for k in ("green", "navy", "line", "muted"))
    al = "R" if ar else "L"
    # inside right-to-left text a date must use "/" (a number separator in the bidi algorithm) to keep its order
    fix = (lambda s: re.sub(r"(\d{4})-(\d\d)-(\d\d)", r"\1/\2/\3", str(s))) if ar else str

    class Doc(FPDF):
        def footer(self):
            self.set_y(-12)
            self.set_font("plex", "", 8)
            self.set_text_color(*muted)
            self.cell(0, 6, f"{brand.NAME_AR if ar else brand.NAME_EN}  ·  {CLASS[ctx['site']['data_class']][1 if ar else 0]}  ·  {self.page_no()}", align="C")

    pdf = Doc(format="A4")
    pdf.add_font("plex", "", str(FONTS / "IBMPlexSansArabic-Regular.ttf"))
    pdf.add_font("plex", "B", str(FONTS / "IBMPlexSansArabic-Bold.ttf"))
    pdf.set_text_shaping(True)  # joins Arabic letters and orders mixed text (bidi)
    pdf.set_auto_page_break(True, 16)
    pdf.set_margins(15, 14, 15)
    pdf.add_page()

    def text(s, size=10, style="", color=(38, 50, 56), gap=1.5, h=None):
        pdf.set_font("plex", style, size)
        pdf.set_text_color(*color)
        pdf.multi_cell(0, h or size * 0.62, fix(s), align=al, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(gap)

    def head(s):
        if pdf.get_y() > 250:
            pdf.add_page()
        pdf.ln(2)
        text(s, 13, "B", navy, 0.5)
        pdf.set_draw_color(*line)
        pdf.line(15, pdf.get_y(), 195, pdf.get_y())
        pdf.ln(2)

    def table(rows, widths, header=True):
        pdf.set_font("plex", "", 8.5)
        pdf.set_fill_color(255, 255, 255)
        pdf.set_text_color(38, 50, 56)
        pdf.set_draw_color(*line)
        data = [list(reversed(r)) for r in rows] if ar else rows
        with pdf.table(col_widths=tuple(reversed(widths)) if ar else widths, text_align="RIGHT" if ar else "LEFT", line_height=5.2,
                       first_row_as_headings=header, borders_layout="HORIZONTAL_LINES") as tb:
            for r in data:
                row = tb.row()
                for c in r:
                    row.cell(fix(c))
        pdf.ln(2)

    k, res = ctx["kpis"], ctx["results"]
    text(brand.NAME_AR if ar else brand.NAME_EN, 22, "B", green, 0)
    text(L("report_title", ar), 14, "B", navy, 1)
    if ctx["site"]["data_class"] == "SIMULATED":
        pdf.set_fill_color(252, 243, 226)
        pdf.set_font("plex", "B", 10)
        pdf.set_text_color(122, 84, 16)
        pdf.multi_cell(0, 7, L("report_demo", ar), align="C", fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(3)
    high, rev = (sum(r["category"] == c for r in res) for c in ("HIGH", "REVIEW"))
    head(L("exec_summary", ar))
    text(L("exec_text", ar).format(high=high, rev=rev, total=len(res), date=ctx["last_date"] or "—", insp=k["inspections"],
                                   conf=k["confirmed"], fp=k["false_positive"], wait=k["awaiting_verification"]))
    head(L("sec_data", ar))
    table([list(x) for x in info_rows(ctx, ar)], (50, 130), header=False)
    head(L("sec_priority", ar))
    flagged = [r for r in res if r["category"] in ("HIGH", "REVIEW")]
    if flagged:
        table([[L(x, ar) for x in ("zone", "category", "score", "confidence", "explanation")]] +
              [[r["zone_id"], L("cat_" + r["category"], ar), r["score"], L("conf_" + r["confidence"], ar),
                " ".join(priority.reason_text(x, ar) for x in r["reasons"])] for r in flagged], (14, 28, 16, 20, 102))
    else:
        text(L("no_flagged", ar))
    head(L("sec_trend", ar))
    s = ctx["series"]
    if not s.empty:
        m = s[s.clear >= priority.MIN_CLEAR].assign(month=s.date.dt.strftime("%Y-%m")).groupby("month")[list(priority.INDICATORS)].mean()
        table([[L("month", ar), *priority.INDICATORS]] + [[i, *(_num(v) for v in r)] for i, r in zip(m.index, m.to_numpy())], (45, 45, 45, 45))
    head(L("sec_field", ar))
    if ctx["tasks"]:
        table([[L(x, ar) for x in ("zone", "status", "assignee", "due")]] +
              [[t["zone_id"], L("ts_" + t["status"], ar), t["assignee"] or "—", t["due"] or "—"] for t in ctx["tasks"]], (20, 45, 75, 40))
    if ctx["inspections"]:
        table([[L(x, ar) for x in ("zone", "finding", "result", "observations")]] +
              [[i["zone_id"], L("find_" + i["finding"], ar), L("out_" + i["outcome"], ar) + ("" if i["verified"] else f" ({L('awaiting', ar)})"),
                i["observations"]] for i in ctx["inspections"]], (16, 34, 40, 90))
    if not ctx["tasks"] and not ctx["inspections"]:
        text(L("no_field", ar))
    head(L("sec_kpi", ar))
    table([list(x) for x in kpi_rows(k, ar)], (130, 50), header=False)
    c = ops.classification(ctx["inspections"])
    text(L("verif_text", ar).format(n=c["n"], tp=c["tp"], fp=c["fp"], fn=c["fn"], tn=c["tn"]))
    head(L("sec_targets", ar))
    text(L("targets_text", ar))
    head(L("sec_next", ar))
    for c_ in ("HIGH", "REVIEW"):
        if any(r["category"] == c_ for r in res):
            text(f"{L('cat_' + c_, ar)}: {priority.action_text(c_, ar)}")
    head(L("limits", ar))
    for i in range(1, 8):
        text("• " + L(f"lim_{i}", ar), 9, gap=0.3)
    return bytes(pdf.output())
