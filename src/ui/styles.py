"""CSS for the SATRA interface (tokens in src/brand.py): deep green, satellite navy and teal on warm off-white.

Red / amber / green / grey are used only for status and always together with text and an icon. Selectors target
Streamlit's stable data-testid attributes, keyed containers (.st-key-*) and our own classes only.
"""
from __future__ import annotations

import streamlit as st

from ..brand import PALETTE as P

GREEN, NAVY, TEAL, LINE, INK, MUTED = (P[k] for k in ("green", "navy", "teal", "line", "ink", "muted"))
# category: (accent, background, text)
CAT = {"HIGH": (P["red"], "#FBEDEC", "#8E2D2D"), "REVIEW": (P["amber"], "#FCF3E2", "#6F4B0C"), "NORMAL": (P["ok"], "#E9F4EE", "#1F5E3E"),
       "NO_VEG": ("#A9B2B6", "#F4F5F6", "#56626A"), "NO_DATA": (P["gray"], "#F0F2F3", "#4A555B")}
CLS = {"REAL": ("#BFD9C8", "#EAF2EE", GREEN), "SIMULATED": (P["amber"], "#FCF3E2", "#6F4B0C"), "PENDING": ("#9DB4CC", "#EEF3F9", "#1F3A52"),
       "FIELD_VERIFIED": (TEAL, "#E6F4F3", "#0E5E5A"), "UNAVAILABLE": (P["red"], "#FBEDEC", "#8E2D2D")}

_dyn = "\n".join(f".pill.{k} {{ background:{b}; color:{t}; border:1px solid {a}; }} .zone-card.{k} {{ border-inline-start-color:{a}; }} "
                 f".kpi.{k} {{ border-top-color:{a}; }}" for k, (a, b, t) in CAT.items())
_dyn += "\n".join(f".chip.dc.{k} {{ background:{b}; color:{t}; border:1px solid {a}; }}" for k, (a, b, t) in CLS.items())

NAV_COL = '[data-testid="stColumn"]:has(.st-key-nav):not(:has(.st-key-page_body))'

BASE_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Arabic:wght@400;500;600;700&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap');
html, body, [class*="css"], button, input, textarea, select {{ font-family:'IBM Plex Sans Arabic','IBM Plex Sans','Segoe UI',Tahoma,sans-serif; color:{INK}; }}
[data-testid="stMainBlockContainer"].block-container {{ padding-top:3.4rem !important; max-width:1360px; }}
[data-testid="stAppViewContainer"], [data-testid="stMain"] {{ background:{P["paper"]}; }}
:root {{ --fs-small:.86rem; }}
[data-testid="InputInstructions"] {{ display:none; }}  /* it overlaps the typed text in narrow fields */
[data-testid="stMain"] [data-testid="stMarkdownContainer"] {{ margin-bottom:0 !important; }}
.st-key-header [data-testid="stButtonGroup"] [role="radiogroup"], .st-key-header [data-testid="stButtonGroup"] > div {{ direction:ltr; }}

/* header */
.st-key-header {{ background:#fff; border:1px solid {LINE}; border-top:3px solid {TEAL}; border-radius:12px; padding:12px 18px 14px; gap:.4rem; }}
.st-key-header [data-testid="stColumn"]:has(.st-key-page_col) {{ display:none; }}
.st-key-header [data-testid="stWidgetLabel"] p {{ font-size:var(--fs-small); color:{MUTED}; font-weight:600; }}
.brand {{ display:flex; align-items:center; gap:14px; min-width:0; }}
.brand img {{ width:60px; height:60px; flex:0 0 60px; display:block; }}
.brand-name {{ font-size:1.9rem; font-weight:700; color:{GREEN}; line-height:1.1; display:flex; align-items:baseline; gap:10px; }}
.brand-latin {{ font-size:.85rem; letter-spacing:.26em; color:{NAVY}; font-weight:700; }}
.brand-sub {{ color:{MUTED}; font-size:.9rem; line-height:1.4; margin-top:2px; }}
.statusbar {{ display:flex; flex-wrap:wrap; align-items:center; gap:8px 26px; padding-top:10px; border-top:1px solid {LINE}; }}
.statusbar .fact {{ display:flex; gap:6px; align-items:baseline; font-size:.92rem; }}
.statusbar .lbl {{ color:{MUTED}; }} .statusbar .val {{ font-weight:600; }}
.chip, .pill {{ display:inline-flex; align-items:center; gap:6px; border-radius:999px; padding:3px 11px; font-weight:600; font-size:var(--fs-small); line-height:1.45; }}
td .chip, td .pill {{ white-space:nowrap; }}
.chip.ok {{ background:#E9F4EE; color:#1F5E3E; border:1px solid {P["ok"]}; }} .chip.wait {{ background:#EEF3F9; color:#1F3A52; border:1px solid #9DB4CC; }}
.databadge {{ border-radius:10px; padding:9px 14px; font-size:.95rem; margin:2px 0; line-height:1.6; }}
.databadge.demo {{ background:#FCF3E2; border:1px solid {P["amber"]}; color:#5C3F00; font-weight:600; }}
.databadge.unavailable {{ background:#FBEDEC; border:1px solid {P["red"]}; color:#7A1F1B; font-weight:600; }}
.databadge.info {{ background:#EEF3F9; border:1px solid #9DB4CC; color:#1F3A52; }}

/* shell: navigation column + content */
{NAV_COL} {{ flex:0 0 240px !important; width:240px !important; min-width:240px; position:sticky; top:3.6rem; align-self:flex-start; }}
/* the content takes what the fixed-width navigation leaves; percentage widths would wrap below it on laptop screens */
@media (min-width:1001px) {{ [data-testid="stColumn"]:has(.st-key-page_body) {{ flex:1 1 0 !important; min-width:0 !important; }} }}
.st-key-nav {{ background:#fff; border:1px solid {LINE}; border-radius:12px; padding:10px; gap:.12rem; }}
.nav-group {{ font-size:.8rem; font-weight:600; color:{MUTED}; padding:8px 10px 2px; }}
.st-key-nav button {{ justify-content:flex-start !important; min-height:40px; border-radius:8px; border:0; padding:4px 10px; width:100%; }}
.st-key-nav button > div, .st-key-nav button > span {{ justify-content:flex-start; width:100%; }}
.st-key-nav button p {{ font-size:.94rem; font-weight:500; line-height:1.3; text-align:start; }}
.st-key-nav button[kind="tertiary"]:hover {{ background:#EAF2EE; }}

/* controls */
div.stButton > button, div.stFormSubmitButton > button, div.stDownloadButton > button {{ min-height:44px; font-weight:600; border-radius:10px; }}
[data-testid="stSelectbox"] div[data-baseweb="select"] > div {{ min-height:44px; }}
[data-testid="stExpander"] details {{ border-radius:10px; border-color:{LINE}; background:#fff; }}
[class*="st-key-card_"] {{ background:#fff; border-radius:12px; }}
button:focus-visible, a:focus-visible, summary:focus-visible {{ outline:3px solid {TEAL} !important; outline-offset:2px; }}

/* typography */
.q {{ font-size:1.55rem; font-weight:700; color:{NAVY}; line-height:1.3; margin:2px 0 4px; }}
.lead {{ max-width:75ch; }}
.section-title {{ font-size:1.12rem; font-weight:700; color:{NAVY}; margin:18px 0 4px; line-height:1.35; }}
.muted {{ color:{MUTED}; font-size:.95rem; line-height:1.6; }}
.note-card {{ background:#EEF3F9; border:1px solid #D3DFEB; border-radius:10px; padding:10px 14px; font-size:.95rem; color:#1F3A52; line-height:1.65; }}
.note-card.warn {{ background:#FCF3E2; border-color:{P["amber"]}; color:#5C3F00; }}
.empty {{ border:1px dashed #B9C3BE; border-radius:12px; padding:20px; text-align:center; color:{MUTED}; background:#fff; line-height:1.6; }}

/* content blocks */
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(138px,1fr)); gap:10px; }}
.kpi {{ background:#fff; border:1px solid {LINE}; border-top:4px solid {GREEN}; border-radius:10px; padding:10px 12px; }}
.kpi .n {{ font-size:1.65rem; font-weight:700; line-height:1.15; color:{NAVY}; }}
.kpi .l {{ font-size:var(--fs-small); line-height:1.4; margin-top:2px; }}
.zone-card {{ border-radius:12px; padding:14px 16px; background:#fff; border:1px solid {LINE}; border-inline-start:7px solid; }}
.zone-card .top {{ display:flex; flex-wrap:wrap; align-items:center; gap:8px 12px; }}
.zone-card .z {{ font-size:1.25rem; font-weight:700; color:{NAVY}; }}
.zone-card .s {{ font-weight:600; margin-top:6px; line-height:1.6; }}
.why {{ margin:6px 0 0; padding-inline-start:20px; line-height:1.7; font-size:.96rem; }}
.why li {{ margin-bottom:3px; }}
.facts {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(118px,1fr)); gap:8px 18px; margin:8px 0 2px; }}
.facts div span {{ display:block; color:{MUTED}; font-size:.83rem; }} .facts div b {{ font-weight:600; font-size:.96rem; overflow-wrap:anywhere; }}
.bars {{ display:grid; gap:6px; margin-top:8px; }}
.bars .r {{ display:grid; grid-template-columns:minmax(110px,170px) 1fr 70px; gap:10px; align-items:center; font-size:.9rem; }}
.bars .t {{ background:#EDF0EE; border-radius:4px; height:10px; overflow:hidden; }} .bars .t i {{ display:block; height:100%; background:{TEAL}; border-radius:4px; }}
{_dyn}
.legend {{ display:flex; flex-wrap:wrap; gap:6px 14px; font-size:.9rem; align-items:center; }}
.legend > span {{ display:inline-flex; align-items:center; gap:6px; }}
.legend .sw {{ width:14px; height:14px; border-radius:3px; display:inline-block; }} .legend .ln {{ width:20px; border-top:3px solid {NAVY}; }}
.legend .ln.dash {{ border-top:2px dashed #66737A; }} .legend .ramp {{ width:150px; height:12px; border-radius:3px; }}
.tbl {{ overflow-x:auto; border:1px solid {LINE}; border-radius:10px; background:#fff; }}
.ind-table {{ width:100%; border-collapse:collapse; font-size:.92rem; margin:0 !important; }}
.ind-table th {{ background:#F1F4F1; color:#465156 !important; font-weight:600; padding:8px 11px !important; text-align:start !important; white-space:nowrap; border:0 !important; }}
.ind-table td {{ padding:8px 11px !important; border:0 !important; border-top:1px solid #E9EDE9 !important; vertical-align:top; line-height:1.55; text-align:start; min-width:60px; }}
.flow {{ display:grid; grid-template-columns:repeat(4, minmax(0,1fr)); gap:10px; counter-reset:s; list-style:none; padding:0 !important; margin:0 !important; }}
.flow li {{ background:#fff; border:1px solid {LINE}; border-radius:10px; padding:11px 12px; margin:0 !important; }}
.flow b {{ display:block; color:{NAVY}; line-height:1.4; }} .flow b::before {{ counter-increment:s; content:counter(s) ". "; }}
.flow small {{ display:block; color:{MUTED}; line-height:1.5; margin:3px 0 7px; font-size:.86rem; }}
.two {{ display:grid; grid-template-columns:1fr 1fr; gap:14px; }}
.two > div {{ background:#fff; border:1px solid {LINE}; border-radius:10px; padding:12px 16px; }}
.two ul {{ margin:6px 0 0; padding-inline-start:20px; line-height:1.7; font-size:.95rem; }}
.footer {{ color:{MUTED}; font-size:.83rem; text-align:center !important; margin-top:26px; padding-top:12px; border-top:1px solid {LINE}; line-height:1.7; }}

/* tablets and phones: the navigation column is replaced by the page picker in the header */
@media (max-width:1000px) {{
  {NAV_COL} {{ display:none; }}
  .st-key-header [data-testid="stHorizontalBlock"] {{ flex-wrap:wrap !important; gap:.5rem 1rem !important; }}
  .st-key-header [data-testid="stColumn"] {{ display:block !important; flex:1 1 calc(50% - 1rem) !important; min-width:calc(50% - 1rem) !important; width:calc(50% - 1rem) !important; }}
  .st-key-header [data-testid="stColumn"]:first-child {{ flex-basis:100% !important; min-width:100% !important; }}
}}
@media (max-width:640px) {{
  [data-testid="stMainBlockContainer"].block-container {{ padding-left:12px !important; padding-right:12px !important; }}
  .st-key-header {{ padding:10px 12px 12px; }}
  .brand img {{ width:44px; height:44px; flex-basis:44px; }} .brand-name {{ font-size:1.45rem; }} .brand-sub {{ font-size:.82rem; }}
  .statusbar {{ gap:5px 14px; }} .statusbar .fact {{ font-size:.85rem; }} .statusbar .opt {{ display:none; }}
  .q {{ font-size:1.28rem; }}
  .kpis {{ grid-template-columns:repeat(2, minmax(0,1fr)); gap:8px; }} .kpi .n {{ font-size:1.4rem; }}
  .flow, .two {{ grid-template-columns:1fr; }}
  .bars .r {{ grid-template-columns:105px 1fr 56px; }}
  .ind-table {{ font-size:.86rem; }} .ind-table th, .ind-table td {{ padding:7px 8px !important; }}
}}
</style>
"""

RTL_CSS = """
<style>
/* Arabic: the whole page flows right-to-left; maps, charts, calendars and code keep their own direction */
[data-testid="stMain"], [data-testid="stMain"] .stMarkdown, [data-baseweb="popover"], [data-testid="stToast"] { direction:rtl; text-align:right; }
[data-testid="stVegaLiteChart"], [data-testid="stMain"] iframe, [data-baseweb="calendar"], [data-testid="stMain"] code { direction:ltr; }
[data-testid="stMain"] input, [data-testid="stMain"] textarea { text-align:right; }
</style>
"""


def inject(rtl: bool) -> None:
    st.markdown(BASE_CSS + (RTL_CSS if rtl else ""), unsafe_allow_html=True)
