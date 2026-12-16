"""Language state and small text helpers. Interface strings are written next to their use as tr(english, arabic); shared
terms live in src/labels.py."""
from __future__ import annotations

import streamlit as st


def lang() -> str:
    return st.session_state.get("lang", "ar")


def is_ar() -> bool:
    return lang() == "ar"


def ltr(s) -> str:
    """Isolate numbers/dates so they read correctly inside right-to-left text."""
    return f"<bdi dir='ltr' style='white-space:nowrap'>{s}</bdi>"


def tr(en: str, ar: str) -> str:
    return ar if is_ar() else en


def days_ago(n: int | None) -> str:
    """'N days ago' with Arabic number agreement (اليوم / قبل يوم واحد / قبل يومين / قبل 3 أيام / قبل 15 يومًا)."""
    if n is None:
        return "—"
    if not is_ar():
        return "today" if n == 0 else "1 day ago" if n == 1 else f"{n} days ago"
    if n <= 0:
        return "اليوم"
    if n == 1:
        return "قبل يوم واحد"
    if n == 2:
        return "قبل يومين"
    return f"قبل {n} أيام" if n <= 10 else f"قبل {n} يومًا"
