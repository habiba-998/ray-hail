"""Authorised operations. The pages call ONLY these functions to change data.

Each one checks the signed-in role and site scope on the server, takes people's identity from the session (never from a
form, once accounts exist) and then runs the rule in src/ops.py. In open demonstration mode (`user["demo"]`) roles are
simulated and names are typed, but the role checks still apply.

Limit: this is application-level enforcement. The database is reached with one server-side key, so the database itself
does not know who the person is.
"""
from __future__ import annotations

from . import access, ops
from .ops import OpsError

ASSIGNABLE = ("admin", "manager", "specialist", "inspector")  # roles that may carry out an inspection


def _need(user: dict, perm: str, site_id: str | None = None) -> None:
    if not access.can(user["role"], perm) or (site_id and user["sites"] and site_id not in user["sites"]):
        raise OpsError("forbidden")


def inspectors(user: dict) -> dict[str, str]:
    """{username: display name} of the organisation members who can be given a task (empty in demonstration mode)."""
    return {m["username"]: m["name"] for m in user.get("roster", []) if m["role"] in ASSIGNABLE}


def _assignee(user: dict, value: str) -> tuple[str, str]:
    """(display name, username) from what the form sent."""
    value = (value or "").strip()
    if user["demo"] or not value:
        return value, ""
    people = inspectors(user)
    if value not in people:
        raise OpsError("assignee_unknown")
    return people[value], value


def acknowledge(store, user: dict, alert: dict, actor: str) -> dict:
    _need(user, "alerts", alert["site_id"])
    return ops.acknowledge(store, user["ws"], alert, actor)


def resolve(store, user: dict, alert: dict, actor: str, note: str) -> dict:
    _need(user, "tasks", alert["site_id"])
    return ops.resolve(store, user["ws"], alert, actor, note)


def create_task(store, user: dict, *, site: dict, zone_id: str, actor: str, assignee: str = "", **kw) -> dict:
    _need(user, "tasks", site["id"])
    name, username = _assignee(user, assignee)
    return ops.create_task(store, user["ws"], site=site, zone_id=zone_id, actor=actor, assignee=name, assignee_user=username, **kw)


def _own(user: dict, task: dict) -> bool:
    return user["demo"] or task.get("assignee_user") == user["username"]


def set_task_status(store, user: dict, task: dict, status: str, actor: str, *, assignee: str | None = None) -> dict:
    """Managers change any task; a person who can only inspect may start a task that is assigned to them."""
    if access.can(user["role"], "tasks"):
        _need(user, "tasks", task["site_id"])
    else:
        _need(user, "inspect", task["site_id"])
        if status != "in_progress" or assignee is not None or not _own(user, task):
            raise OpsError("forbidden")
    name = username = None
    if assignee is not None:
        name, username = _assignee(user, assignee)
    return ops.set_task_status(store, user["ws"], task, status, actor, assignee=name, assignee_user=username)


def submit_inspection(store, user: dict, task: dict, form: dict, actor: str) -> dict:
    _need(user, "inspect", task["site_id"])
    if not user["demo"]:
        if user["role"] == "inspector" and not _own(user, task):
            raise OpsError("not_yours")
        form = {**form, "inspector": user["name"], "submitted_user": user["username"]}
    return ops.submit_inspection(store, user["ws"], task, form, actor)


def verify(store, user: dict, ins: dict, *, outcome: str, specialist: str = "", specialist_priority: str | None = None,
           note: str = "") -> dict:
    _need(user, "verify", ins["site_id"])
    if not user["demo"]:
        if ins.get("submitted_user") == user["username"]:
            raise OpsError("own_inspection")  # nobody verifies their own field result
        specialist = user["name"]
    return ops.verify(store, user["ws"], ins, outcome=outcome, specialist=specialist, specialist_priority=specialist_priority, note=note)


def put(store, user: dict, kind: str, rec: dict) -> dict:
    """Plain records that have no workflow of their own: sites, field trials and time measurements."""
    _need(user, {"site": "sites", "trial": "trial", "measure": "trial"}[kind], rec.get("override_for") or rec.get("site_id"))
    return store.put(user["ws"], kind, rec)
