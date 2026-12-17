"""Organisations and people, stored in the record store (opt-in: see README "Accounts").

Passwords are PBKDF2 hashes. Accounts are re-read on every page run, so disabling a person or resetting a password
ends their sessions at once. Registration can only ever create an ORGANISATION administrator; the platform
administrator exists only in the server's secrets. There is no e-mail service, so a forgotten password is reset by the
organisation administrator (or the platform administrator for an administrator).
"""
from __future__ import annotations

import datetime as dt
import re
import secrets
import uuid

from .access import ROLES, check_password, hash_password
from .records import Conflict

WS = "_accounts"  # a workspace no signed-in user or demonstration link can address
USERNAME = re.compile(r"[a-z0-9._-]{3,40}")
MIN_PASSWORD, MAX_FAILS, LOCK_MINUTES = 10, 5, 15


class AccountError(ValueError):
    """args[0] is a short code used for the translated message."""


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _username(value: str) -> str:
    name = (value or "").strip().lower()
    if not USERNAME.fullmatch(name):
        raise AccountError("username")
    return name


def check_new_password(password: str, username: str) -> None:
    p = password or ""
    if not MIN_PASSWORD <= len(p) <= 200 or username in p.lower() or len(set(p)) < 5:
        raise AccountError("password")


def _user(store, username: str) -> dict | None:
    return store.get(WS, f"user-{username}")


def _org(store, org: str) -> dict | None:
    return store.get(WS, f"org-{org}")


def session_of(u: dict, org: dict) -> dict:
    return {"username": u["username"], "name": u["name"], "role": u["role"], "org": u["org"], "org_name": org["name"],
            "ws": f"org-{u['org']}", "sites": [], "demo": False, "source": "database", "ver": u["ver"],
            "must_change": u["must_change"]}


def _new_user(store, *, org: str, username: str, name: str, role: str, password: str, must_change: bool) -> dict:
    try:
        return store.insert(WS, "user", {
            "id": f"user-{username}", "username": username, "name": name.strip() or username, "role": role, "org": org,
            "password_hash": hash_password(password), "active": True, "ver": 1, "must_change": must_change, "fails": 0,
            "locked_until": None})
    except Conflict as exc:
        raise AccountError("taken") from exc


def register(store, *, org_name: str, username: str, name: str, password: str) -> dict:
    """A new organisation with its first administrator."""
    org_name = (org_name or "").strip()
    if not 2 <= len(org_name) <= 100:
        raise AccountError("org_name")
    username = _username(username)
    check_new_password(password, username)
    org = "o" + uuid.uuid4().hex[:10]
    u = _new_user(store, org=org, username=username, name=name, role="admin", password=password, must_change=False)
    o = store.insert(WS, "org", {"id": f"org-{org}", "org": org, "name": org_name, "active": True, "plan": "pilot"})
    return session_of(u, o)


def sign_in(store, username: str, password: str) -> dict | None:
    """The session user, or None. Raises AccountError('locked') after repeated wrong passwords."""
    name = (username or "").strip().lower()
    u = _user(store, name) if USERNAME.fullmatch(name) else None
    if u and u["locked_until"] and u["locked_until"] > _now().isoformat():
        raise AccountError("locked")
    ok = check_password(password, (u or {}).get("password_hash") or f"pbkdf2$310000${'00' * 16}$0")
    if not u:
        return None
    if not ok:
        fails = u["fails"] + 1
        lock = (_now() + dt.timedelta(minutes=LOCK_MINUTES)).isoformat() if fails >= MAX_FAILS else None
        store.put(WS, "user", {**u, "fails": 0 if lock else fails, "locked_until": lock})
        return None
    org = _org(store, u["org"])
    if not (u["active"] and org and org["active"]):
        return None
    if u["fails"] or u["locked_until"]:
        u = store.put(WS, "user", {**u, "fails": 0, "locked_until": None})
    return session_of(u, org)


def current(store, user: dict) -> dict | None:
    """The stored state of a signed-in person, or None if the session must end."""
    u, org = _user(store, user["username"]), _org(store, user["org"])
    if not (u and org and u["active"] and org["active"] and u["ver"] == user["ver"]):
        return None
    return session_of(u, org)


def members(store, org: str) -> list[dict]:
    return sorted(({k: u[k] for k in ("username", "name", "role", "active")} for u in store.list(WS, "user") if u["org"] == org),
                  key=lambda u: u["username"])


def _target(store, admin: dict, username: str) -> dict:
    """A member of the administrator's OWN organisation."""
    if admin["role"] != "admin" or admin["demo"]:
        raise AccountError("forbidden")
    u = _user(store, username)
    if not u or u["org"] != admin["org"]:
        raise AccountError("forbidden")
    return u


def add_member(store, admin: dict, *, username: str, name: str, role: str) -> str:
    """Returns a temporary password, shown once; the person must replace it at first sign-in."""
    if admin["role"] != "admin" or admin["demo"]:
        raise AccountError("forbidden")
    if role not in ROLES:
        raise AccountError("role")
    temp = secrets.token_urlsafe(12)
    _new_user(store, org=admin["org"], username=_username(username), name=name, role=role, password=temp, must_change=True)
    return temp


def change_member(store, admin: dict, username: str, *, role: str | None = None, active: bool | None = None) -> None:
    u = _target(store, admin, username)
    new = {**u, "role": role or u["role"], "active": u["active"] if active is None else active}
    if new["role"] not in ROLES:
        raise AccountError("role")
    if u["role"] == "admin" and (new["role"] != "admin" or not new["active"]):
        if not any(m["role"] == "admin" and m["active"] and m["username"] != username for m in members(store, admin["org"])):
            raise AccountError("last_admin")
    store.update(WS, "user", new)


def _set_password(store, u: dict, password: str, must_change: bool) -> dict:
    return store.update(WS, "user", {**u, "password_hash": hash_password(password), "ver": u["ver"] + 1,
                                     "must_change": must_change, "fails": 0, "locked_until": None})


def reset_password(store, admin: dict, username: str) -> str:
    u = _target(store, admin, username)
    temp = secrets.token_urlsafe(12)
    _set_password(store, u, temp, True)
    return temp


def change_password(store, user: dict, old: str, new: str) -> dict:
    """Returns the refreshed session; other sessions of the same person end."""
    u = _user(store, user["username"])
    if not u or not check_password(old, u["password_hash"]):
        raise AccountError("old_password")
    check_new_password(new, u["username"])
    if new == old:
        raise AccountError("password")
    return session_of(_set_password(store, u, new, False), _org(store, u["org"]))


def profile(store, user: dict) -> dict:
    o = _org(store, user["org"])
    return {k: o.get(k, "") for k in ("name", "city", "contact")}


def update_profile(store, admin: dict, *, name: str, city: str, contact: str) -> None:
    if admin["role"] != "admin" or admin["demo"]:
        raise AccountError("forbidden")
    if not 2 <= len(name.strip()) <= 100:
        raise AccountError("org_name")
    store.update(WS, "org", {**_org(store, admin["org"]), "name": name.strip(), "city": city.strip()[:80], "contact": contact.strip()[:120]})


# ------------------------------------------------------------------------------------------------ platform administrator
def organisations(store) -> list[dict]:
    """Names and usage counts only: the platform administrator never reads an organisation's operational records."""
    users = store.list(WS, "user")
    return [{"org": o["org"], "name": o["name"], "active": o["active"], "plan": o["plan"], "created": o["created_at"][:10],
             "users": sum(u["org"] == o["org"] for u in users),
             "admins": sorted(u["username"] for u in users if u["org"] == o["org"] and u["role"] == "admin")}
            for o in store.list(WS, "org")]


def platform_set_active(store, org: str, active: bool) -> None:
    o = _org(store, org)
    if o:
        store.update(WS, "org", {**o, "active": active})


def platform_reset(store, username: str) -> str:
    u = _user(store, username)
    if not u or u["role"] != "admin":
        raise AccountError("forbidden")
    temp = secrets.token_urlsafe(12)
    _set_password(store, u, temp, True)
    return temp
