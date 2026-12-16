"""Roles and access control.

* Accounts configured ([satra_users.<username>] in Streamlit Secrets: name, role, org, password_hash, optional sites):
  people sign in, see only their organisation's workspace (and only their sites, if listed), and their role is enforced.
* No accounts configured: OPEN DEMONSTRATION MODE. Each browser gets its own private workspace and may switch between
  roles to explore them. This is role simulation, not authentication, and the interface says so.

Create a hash with:  python tools/make_password_hash.py
"""
from __future__ import annotations

import hashlib
import hmac
import secrets

ROLES = {
    "admin": ("Organization administrator", "مدير المنظمة"),
    "manager": ("Project manager", "مدير مشروع"),
    "specialist": ("Environmental specialist", "مختص بيئي"),
    "gis": ("GIS analyst", "محلل نظم جغرافية"),
    "inspector": ("Field inspector", "مفتش ميداني"),
    "evaluator": ("Read-only evaluator", "مقيّم (اطلاع فقط)"),
}
PERMS = {
    "admin": {"sites", "alerts", "tasks", "inspect", "verify", "trial", "admin", "export"},
    "manager": {"sites", "alerts", "tasks", "inspect", "trial", "export"},
    "specialist": {"alerts", "tasks", "inspect", "verify", "trial", "export"},
    "gis": {"sites", "alerts", "export"},
    "inspector": {"inspect"},
    "evaluator": {"export"},
}
ITERATIONS = 310_000


def can(role: str, action: str) -> bool:
    return action in PERMS.get(role, set())


def _digest(password: str, salt: str, iterations: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), iterations).hex()


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    return f"pbkdf2${ITERATIONS}${salt}${_digest(password, salt, ITERATIONS)}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, it, salt, digest = stored.split("$")
        return hmac.compare_digest(_digest(password, salt, int(it)), digest)
    except (ValueError, AttributeError):
        return False


def sign_in(users: dict, username: str, password: str) -> dict | None:
    name = username.strip().lower()
    u = users.get(name)
    # unknown users cost the same hashing time, so the response does not reveal which names exist
    ok = check_password(password, (u or {}).get("password_hash") or f"pbkdf2${ITERATIONS}${'00' * 16}$0")
    if not (u and ok and u.get("role") in ROLES and u.get("org")):
        return None
    return {"username": name, "name": u.get("name") or name, "role": u["role"], "ws": f"org-{u['org']}", "org": str(u["org"]),
            "sites": list(u.get("sites") or []), "demo": False}


def demo_user(ws: str, role: str) -> dict:
    return {"username": "demo", "name": "", "role": role if role in ROLES else "manager", "ws": f"demo-{ws}", "org": "",
            "sites": [], "demo": True}


def new_workspace_code() -> str:
    return secrets.token_urlsafe(12)


def visible_sites(user: dict, sites: list[dict]) -> list[dict]:
    return [s for s in sites if not user["sites"] or s["id"] in user["sites"] or s["kind"] == "demo"]
