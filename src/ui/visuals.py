"""Map (Folium) and charts (Altair). Every mark is drawn from the data passed in; nothing is decorative."""
from __future__ import annotations

import html
import io

import altair as alt
import folium
import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image
from streamlit_folium import st_folium

from ..brand import PALETTE
from ..indices import PALETTES, VIS_RANGES
from ..labels import L
from ..preprocessing import zone_at
from .core import ICON, Ctx, ee_image, log, ltr, md
from .i18n import is_ar, tr
from .styles import CAT

ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
IND_COLOR = {"NDVI": "#2F8A5B", "NDRE": "#168C86", "NDMI": "#2E6DA4", "LST": "#B4552D"}


def _ramp(name: str, v: float) -> str:
    """Colour of a value on the layer's palette (same scale as the legend)."""
    lo, hi = VIS_RANGES[name]
    pal = [tuple(int(h.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) for h in PALETTES[name]]
    x = float(np.clip((v - lo) / (hi - lo), 0, 1)) * (len(pal) - 1)
    i = min(int(x), len(pal) - 2)
    return "#" + "".join(f"{round(a + (b - a) * (x - i)):02x}" for a, b in zip(pal[i], pal[i + 1]))


def layer_values(c: Ctx, layer: str, date: str) -> dict[str, float]:
    df = c.a.lst if layer == "LST" else c.a.series
    df = df[df.date == pd.Timestamp(date)]
    if layer != "LST":
        df = df[df.clear >= 0.6]
    return df.set_index("zone_id")[layer].dropna().to_dict() if not df.empty else {}


def site_map(c: Ctx, layer: str, date: str, imagery: bool, show: set[str], task_zones: set[str], height: int = 540) -> None:
    """Zone map. Clicking a cell selects it. The simulated site has no basemap, so it cannot be mistaken for a real place."""
    b, site, sel = c.a.bounds, c.site, st.session_state.get("zone")
    demo = site["kind"] == "demo"
    m = folium.Map(location=[(b[1] + b[3]) / 2, (b[0] + b[2]) / 2], zoom_start=14, tiles=None, control_scale=not demo)
    m.get_root().html.add_child(folium.Element("<style>.leaflet-container{background:#E7EBE4}</style>"))
    if not demo:
        folium.TileLayer(tiles=ESRI, attr=tr("Background: Esri World Imagery (undated)", "الخلفية: Esri World Imagery (غير مؤرخة)"), max_zoom=19).add_to(m)
    if imagery:
        try:
            if demo:
                from ..indices import true_color
                from .core import demo_site

                d = demo_site(b)
                img = Image.fromarray(true_color(d.bands(d.date_index(date)))).convert("RGB")
            else:
                img = Image.open(io.BytesIO(ee_image(b, date))).convert("RGB")
            folium.raster_layers.ImageOverlay(np.asarray(img), bounds=[[b[1], b[0]], [b[3], b[2]]],
                                              attribution=tr("Simulated image", "صورة محاكاة") if demo else "Contains modified Copernicus Sentinel data").add_to(m)
        except Exception as exc:  # noqa: BLE001
            log.warning("image layer failed: %s", exc)
            st.info(tr("The satellite image layer could not be loaded; the zones remain available.", "تعذّر تحميل طبقة الصورة الفضائية، وتبقى النطاقات متاحة."))
    cats = {r["zone_id"]: r for r in c.a.results}
    vals = layer_values(c, layer, date) if layer != "priority" else {}
    for z in c.a.zones.itertuples():
        r = cats[z.zone_id]
        cat = r["category"]
        hidden = cat not in show
        if layer == "priority":
            fill, text = CAT[cat][0], f"{z.zone_id} {ICON[cat]}"
            tip = f"{z.zone_id} · {L('cat_' + cat, is_ar())}" + (f" · {r['score']}/100" if r["score"] is not None else "")
        else:
            v = vals.get(z.zone_id)
            fill = "#9AA5AA" if v is None else _ramp(layer, v)
            text = z.zone_id + ("" if v is None else f" {v:.1f}" if layer == "LST" else f" {v:.2f}")
            tip = f"{z.zone_id} · {layer} " + ("—" if v is None else f"{v:.2f}")
        if z.zone_id in task_zones:
            text += " ⚑"
        outside = not z.in_boundary
        picked = z.zone_id == sel
        folium.Rectangle([[z.min_lat, z.min_lon], [z.max_lat, z.max_lon]], color="#FFFFFF" if picked else "#55646B", weight=5 if picked else 1.2,
                         dash_array=None if picked else "4 4", fill=True, fill_color=fill,
                         fill_opacity=0.04 if hidden or outside else (0.30 if imagery else 0.55 if layer == "priority" else 0.75),
                         tooltip=html.escape(tip)).add_to(m)
        if not hidden and not outside:
            folium.Marker([(z.min_lat + z.max_lat) / 2, (z.min_lon + z.max_lon) / 2], interactive=False, icon=folium.DivIcon(
                html=f"<div dir='ltr' style=\"font:700 13px 'IBM Plex Sans Arabic','Segoe UI',sans-serif;color:#fff;text-shadow:0 0 3px #000,0 0 5px #000;"
                     f"transform:translate(-50%,-50%);white-space:nowrap;display:inline-block;pointer-events:none\">{text}</div>")).add_to(m)
    if not demo:  # where inspectors reported they stood (typed coordinates)
        for i in c.memo.get("inspection") or []:
            if i["site_id"] == site["id"] and i.get("gps_lat") is not None:
                folium.CircleMarker([i["gps_lat"], i["gps_lon"]], radius=7, color="#FFFFFF", weight=2, fill=True, fill_color=PALETTE["navy"], fill_opacity=1,
                                    tooltip=html.escape(tr("Inspection location", "موقع الفحص") + f" · {i['zone_id']} · {i['started_at'][:10]}")).add_to(m)
    if site.get("boundary"):
        folium.PolyLine([[y, x] for x, y in site["boundary"]], color=PALETTE["navy"], weight=4, tooltip=tr("Boundary supplied by the user", "حدود أدخلها المستخدم")).add_to(m)
    phone = "Mobi" in (st.context.headers.get("User-Agent") or "")  # the map is about half as wide there
    zoom = int(np.clip(np.floor(np.log2(156543 * np.cos(np.radians(site["lat"])) * (330 if phone else 620) / (2 * site["half_km"] * 1000))), 10, 17))
    key = f"map_{site['id']}_{layer}_{date}_{imagery}_{sel}_{hash((tuple(sorted(show)), tuple(sorted(task_zones)), is_ar(), c.a.last_date))}"
    out = st_folium(m, height=height, use_container_width=True, center=[site["lat"], site["lon"]], zoom=zoom, returned_objects=["last_clicked"], key=key)
    click = (out or {}).get("last_clicked")
    if click:
        ck = (key, round(click["lat"], 6), round(click["lng"], 6))
        if ck != st.session_state.get("_click"):
            st.session_state._click = ck
            zid = zone_at(c.a.zones, click["lat"], click["lng"])
            if zid and zid != sel:
                st.session_state.zone = zid
                st.rerun()


def legend(c: Ctx, layer: str) -> None:
    if layer == "priority":
        items = "".join(f"<span><i class='sw' style='background:{CAT[k][0]}'></i>{ICON[k]} {L('cat_' + k, is_ar())}</span>" for k in CAT)
    else:
        lo, hi = VIS_RANGES[layer]
        unit = " °C" if layer == "LST" else ""
        items = (f"<span><b>{layer}</b></span><span dir='ltr'>{lo}{unit}<i class='ramp' style='background:linear-gradient(90deg,{','.join(PALETTES[layer])})'></i>{hi}{unit}</span>"
                 f"<span><i class='sw' style='background:#9AA5AA'></i>{tr('no clear value on this date', 'لا قيمة صافية في هذا التاريخ')}</span>")
    items += f"<span><i class='ln dash'></i>{tr('analysis grid cell (not a real boundary)', 'خلية تحليل (ليست حدودًا فعلية)')}</span>"
    if c.site.get("boundary"):
        items += f"<span><i class='ln'></i>{tr('boundary supplied by the user', 'حدود أدخلها المستخدم')}</span>"
    items += f"<span>⚑ {tr('open field task', 'مهمة ميدانية مفتوحة')}</span>"
    md(f"<div class='legend'>{items}</div>")


# ---------------------------------------------------------------------------------------------- charts
def _cfg(ch):
    return ch.configure_axis(labelFontSize=12, titleFontSize=12, titleFontWeight=500, gridColor="#E7EBE7", domainColor="#B9C3BE", labelColor="#465156",
                             titleColor="#5F6B70").configure_view(strokeWidth=0).configure_legend(labelFontSize=12, titleFontSize=12, orient="top", labelLimit=320)


def trend(series: pd.DataFrame, col: str, zone: str | None, baseline: tuple | None = None, height: int = 260) -> None:
    """Line of one indicator: the zone against the median of all zones; optional (value, from, to) baseline."""
    me, rest = (tr("Zone ", "النطاق ") + (zone or ""), tr("Site median", "وسيط الموقع"))
    df = series.dropna(subset=[col])
    parts = [df.groupby("date", as_index=False)[col].median().assign(s=rest)]
    if zone:
        parts.append(df[df.zone_id == zone][["date", col]].assign(s=me))
    d = pd.concat(parts).rename(columns={col: "v"})
    unit = " (°C)" if col == "LST" else ""
    colors = alt.Scale(domain=[me, rest] if zone else [rest], range=[IND_COLOR[col], "#9AA5AA"] if zone else [IND_COLOR[col]])
    base = alt.Chart(d).encode(x=alt.X("date:T", title=None, axis=alt.Axis(format="%d/%m/%y", labelAngle=0, tickCount=6, grid=False)),
                               y=alt.Y("v:Q", title=col + unit, scale=alt.Scale(zero=False)),
                               color=alt.Color("s:N", title=None, scale=colors, legend=alt.Legend() if zone else None),
                               tooltip=[alt.Tooltip("s:N", title=L("zone", is_ar())), alt.Tooltip("date:T", title=tr("Date", "التاريخ"), format="%Y-%m-%d"),
                                        alt.Tooltip("v:Q", title=col, format=".1f" if col == "LST" else ".3f")])
    ch = base.mark_line(strokeWidth=2.2) + base.mark_circle(size=26)
    if baseline and np.isfinite(baseline[0]):
        b = pd.DataFrame({"y": [baseline[0]], "x": [pd.Timestamp(baseline[1])], "x2": [pd.Timestamp(baseline[2])]})
        ch = (alt.Chart(b).mark_rect(opacity=.10, color="#142B45").encode(x="x:T", x2="x2:T") + alt.Chart(b).mark_rule(strokeDash=[6, 4], color="#142B45").encode(y="y:Q") + ch)
    st.altair_chart(_cfg(ch.properties(height=height)), width="stretch")


def bars(rows: list[tuple[str, float, str]], title: str, height: int | None = None) -> None:
    """Horizontal counts: (label, value, colour) with direct value labels."""
    md(f"<div class='muted'><b>{html.escape(title)}</b></div>")
    d = pd.DataFrame(rows, columns=["k", "v", "c"])
    if not d.v.sum():
        md(f"<div class='empty'>{tr('No records yet.', 'لا توجد سجلات بعد.')}</div>")
        return
    ar = is_ar()
    y = alt.Y("k:N", sort=list(d.k), title=None, axis=alt.Axis(labelLimit=190, ticks=False, domain=False, orient="right" if ar else "left"))
    x = alt.X("v:Q", title=None, axis=None, scale=alt.Scale(domain=[0, float(d.v.max()) * 1.15], reverse=ar))
    b = alt.Chart(d).encode(y=y, x=x)
    ch = b.mark_bar(size=16, cornerRadius=3).encode(color=alt.Color("c:N", scale=None), tooltip=[alt.Tooltip("k:N", title=" "), alt.Tooltip("v:Q", title="n")])
    ch += b.mark_text(align="right" if ar else "left", dx=-6 if ar else 6, fontSize=13, fontWeight=600, color="#263238").encode(text="v:Q")
    st.altair_chart(_cfg(ch.properties(height=height or 34 * len(d) + 8)), width="stretch")


def score_bars(r: dict) -> str:
    """Points behind a priority score, as accessible HTML."""
    names = {"magnitude": tr("Severity of change", "شدة التغير"), "persistence": tr("Persistence", "الاستمرار"),
             "agreement": tr("Agreement of indicators", "توافق المؤشرات"), "unusual": tr("Unusual pattern", "نمط غير معتاد")}
    full = {"magnitude": 40, "persistence": 30, "agreement": 20, "unusual": 10}
    return "<div class='bars'>" + "".join(
        f"<div class='r'><span>{names[k]}</span><span class='t'><i style='width:{100 * v / full[k]:.0f}%'></i></span>{ltr(f'{v:.0f} / {full[k]}')}</div>"
        for k, v in (r.get("components") or {}).items()) + "</div>"
