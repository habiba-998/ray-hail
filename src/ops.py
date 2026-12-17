"""Operational workflow: alert -> task -> field inspection -> specialist verification -> KPIs and trial metrics.

Every record carries a `data_class`:
  SIMULATED       created on the demonstration site (never mixed with real figures)
  PENDING         real site, field result recorded but not yet confirmed by a specialist
  FIELD_VERIFIED  real site, field result confirmed by a specialist
Nothing here invents data: a metric without records is None, and small samples are marked as not conclusive.
"""
from __future__ import annotations

import datetime as dt
import math
import random
import uuid

from .records import Conflict, now

TASK_STATUS = ("pending", "assigned", "in_progress", "completed", "follow_up", "not_verified")
OPEN_TASK = ("pending", "assigned", "in_progress", "follow_up")
TRANSITIONS = {  # "completed" / "follow_up" are reached only by submitting an inspection
    "pending": ("assigned", "not_verified"),
    "assigned": ("in_progress", "pending", "not_verified"),
    "in_progress": ("assigned", "not_verified"),
    "follow_up": ("assigned", "in_progress"),
    "not_verified": ("assigned",),
    "completed": ("follow_up",),
}
ALERT_STATUS = ("new", "acknowledged", "tasked", "closed")
OUTCOMES = ("confirmed", "false_positive", "missed_issue", "no_issue", "inconclusive")
CONDITIONS = ("good", "partly_affected", "strongly_affected", "dead_or_missing", "no_planting")
FINDINGS = ("problem", "no_problem", "unclear")
CAUSES = ("irrigation", "soil_salinity", "pest_disease", "heat_drought", "mechanical", "maintenance", "season_harvest",
          "planting_failure", "other")
PRIORITIES = ("urgent", "normal", "low")
TARGETS = {"accuracy": 0.80, "prioritisation": 0.30, "inspection": 0.25}
TRIAL_WEEKS = 8
MIN_VERIFIED = 30  # conclusive verified zones needed before accuracy is compared with its target


class OpsError(ValueError):
    """Invalid operation; args[0] is a short code used for the translated message."""


def outcome_for(finding: str, has_alert: bool) -> str:
    if finding == "unclear":
        return "inconclusive"
    if has_alert:
        return "confirmed" if finding == "problem" else "false_positive"
    return "missed_issue" if finding == "problem" else "no_issue"


def _fresh(store, ws, rec: dict) -> dict:
    """The stored version of a record the caller read earlier; refuses to act on a copy that is out of date."""
    cur = store.get(ws, rec["id"])
    if cur is None or cur.get("rev") != rec.get("rev"):
        raise OpsError("stale")
    return cur


def _update(store, ws, kind: str, rec: dict) -> dict:
    try:
        return store.update(ws, kind, rec)
    except Conflict as exc:
        raise OpsError("stale") from exc


def _event(store, ws, actor, action, ref, **kw):
    store.put(ws, "event", {"actor": actor, "action": action, "ref": ref, **kw})


# ------------------------------------------------------------------------------------------------ observations and runs
def record_observation(store, ws, site: dict, results: list[dict], last_date: str) -> None:
    """Keep the values each image date produced, with their provenance. Written once per site and acquisition date."""
    num = lambda v: None if v is None or v != v else round(float(v), 4)  # noqa: E731 -- NaN is not valid JSON
    first = results[0]
    zones = [{"zone_id": r["zone_id"], "category": r["category"], "score": r["score"], "clear": num(r.get("clear")),
              **{k: num(r["indicators"].get(k, {}).get("now")) for k in ("NDVI", "NDRE", "NDMI")},
              **{f"{k}_baseline": num(r["indicators"].get(k, {}).get("baseline")) for k in ("NDVI", "NDRE", "NDMI")},
              "baseline_from": r.get("baseline_from"), "baseline_to": r.get("baseline_to")} for r in results]
    try:
        store.insert(ws, "observation", {
            "id": f"obs-{site['id']}-{last_date}", "site_id": site["id"], "acquired": last_date, "source": first.get("source"),
            "resolution_m": first.get("resolution_m"), "processed_at": first.get("processed_at"),
            "data_class": site["data_class"], "zones": zones})
    except Conflict:
        pass  # this acquisition is already stored


def record_job(store, ws, site_id: str, status: str, detail: str = "") -> None:
    """One line per site, day and outcome of the standard analysis."""
    store.put(ws, "job", {"id": f"job-{site_id}-{dt.date.today().isoformat()}-{status}", "site_id": site_id, "status": status,
                          "detail": detail[:200], "ran_at": now()})


# ------------------------------------------------------------------------------------------------ alerts
SNAP = ("score", "category", "components", "reasons", "declined", "persistence", "confidence", "importance", "first_date",
        "last_date", "baseline_from", "baseline_to", "n_recent", "n_baseline", "clear", "source", "resolution_m", "processed_at")


def sync_alerts(store, ws: str, site: dict, results: list[dict], in_boundary: dict | None = None) -> list[dict]:
    """Create / refresh alerts from the latest analysis. One open alert per zone; a newer image updates its evidence."""
    alerts = [a for a in store.list(ws, "alert") if a["site_id"] == site["id"]]
    current = {a["zone_id"]: a for a in alerts if a["status"] != "closed"}
    closed_on: dict[str, str] = {}
    for a in alerts:
        if a["status"] == "closed":
            closed_on[a["zone_id"]] = max(closed_on.get(a["zone_id"], ""), a["evidence"]["last_date"] or "")
    changed = False
    for r in results:
        zid, last = r["zone_id"], r["last_date"] or ""
        if not (in_boundary or {}).get(zid, True):
            continue
        cur, flagged = current.get(zid), r["category"] in ("HIGH", "REVIEW")
        point = {"date": last, "score": r["score"], "category": r["category"]}
        if flagged and cur is None:
            if last <= closed_on.get(zid, ""):
                continue  # already inspected and closed on this very evidence
            # the id comes from the evidence, so two sessions syncing at once cannot create the same alert twice
            rec = {"id": f"al-{site['id']}-{zid}-{last}", "site_id": site["id"], "zone_id": zid, "status": "new", "evidence": {k: r.get(k) for k in SNAP},
                   "data_class": site["data_class"], "history": [point], "cleared": False}
        elif cur is not None and last > (cur["history"][-1]["date"] or ""):
            # a newer image: refresh the evidence, or note that the change is no longer visible (a person closes alerts)
            rec = {**cur, "history": cur["history"] + [point], "cleared": r["category"] == "NORMAL"}
            if flagged:
                rec["evidence"] = {k: r.get(k) for k in SNAP}
        else:
            continue
        try:
            (store.insert if cur is None else store.update)(ws, "alert", rec)
        except Conflict:
            pass  # another session wrote it first; its version stands
        changed = True
    return [a for a in store.list(ws, "alert") if a["site_id"] == site["id"]] if changed else alerts


def acknowledge(store, ws, alert: dict, actor: str) -> dict:
    if alert["status"] != "new":
        raise OpsError("alert_status")
    alert = _fresh(store, ws, alert)
    a = _update(store, ws, "alert", {**alert, "status": "acknowledged", "acknowledged_by": actor, "decided_at": now()})
    _event(store, ws, actor, "acknowledge", a["id"], zone=a["zone_id"])
    return a


STAGES = ("new", "reviewed", "assigned", "in_progress", "awaiting_verification", "verified", "resolved", "rejected")


def stage(alert: dict, tasks: list[dict]) -> str:
    """Where an alert stands: New, Reviewed, Assigned, Inspection in progress, Verified, then Resolved or Rejected."""
    if alert["status"] == "closed":
        if alert.get("outcome") == "false_positive":
            return "rejected"
        return "resolved" if alert.get("resolved_at") else "verified"
    if alert["status"] == "new":
        return "new"
    task = next((t for t in tasks if t["id"] == alert.get("task_id")), None)
    if alert["status"] == "acknowledged" or task is None:
        return "reviewed"
    if task["status"] in ("completed", "follow_up"):
        return "awaiting_verification"
    return "in_progress" if task["status"] == "in_progress" else "assigned"


def resolve(store, ws, alert: dict, actor: str, note: str) -> dict:
    """Record what was done about a confirmed problem."""
    alert = _fresh(store, ws, alert)
    if alert["status"] != "closed" or alert.get("outcome") != "confirmed" or alert.get("resolved_at"):
        raise OpsError("alert_status")
    if len(note.strip()) < 5:
        raise OpsError("invalid", ["action_taken"])
    a = _update(store, ws, "alert", {**alert, "resolved_at": now(), "resolved_by": actor, "resolution": note.strip()})
    _event(store, ws, actor, "resolve", a["id"], zone=a["zone_id"])
    return a


def recurring(alerts: list[dict]) -> list[tuple[str, str, int, str]]:
    """(site, zone, number of alerts, latest observation) for zones alerted more than once."""
    seen: dict[tuple, list] = {}
    for a in alerts:
        seen.setdefault((a["site_id"], a["zone_id"]), []).append(a["evidence"]["last_date"] or "")
    return sorted(((s, z, len(d), max(d)) for (s, z), d in seen.items() if len(d) > 1), key=lambda x: (-x[2], x[0], x[1]))


def workload(tasks: list[dict], today: str) -> list[tuple[str, int, int]]:
    """(inspector, open tasks, of which overdue)."""
    people: dict[str, list] = {}
    for t in tasks:
        if t["status"] in OPEN_TASK:
            people.setdefault(t["assignee"], []).append(overdue(t, today))
    return sorted(((n, len(v), sum(v)) for n, v in people.items()), key=lambda x: (-x[2], -x[1], x[0]))


# ------------------------------------------------------------------------------------------------ tasks
def create_task(store, ws, *, site: dict, zone_id: str, actor: str, alert: dict | None = None, assignee: str = "",
                priority: str = "normal", due: str | None = None, instructions: str = "", origin: str = "manual",
                assignee_user: str = "") -> dict:
    if priority not in PRIORITIES:
        raise OpsError("priority")
    if due and due < dt.date.today().isoformat():
        raise OpsError("due_past")
    if alert and alert["status"] in ("tasked", "closed"):
        raise OpsError("alert_status")
    if alert and (alert["zone_id"] != zone_id or alert["site_id"] != site["id"]):
        raise OpsError("alert_zone")
    status = "assigned" if assignee.strip() else "pending"
    tid = uuid.uuid4().hex[:12]
    if alert:  # claim the alert first: of two simultaneous requests only one can create a task
        alert = _fresh(store, ws, alert)
        _update(store, ws, "alert", {**alert, "status": "tasked", "task_id": tid, "decided_at": alert.get("decided_at") or now()})
    t = store.insert(ws, "task", {
        "id": tid,
        "site_id": site["id"], "zone_id": zone_id, "alert_id": alert["id"] if alert else None,
        "origin": "alert" if alert else origin, "assignee": assignee.strip(), "assignee_user": assignee_user, "priority": priority, "due": due,
        "instructions": instructions.strip(), "status": status, "data_class": site["data_class"], "created_by": actor,
        "satellite_category": alert["evidence"]["category"] if alert else "NORMAL",
        "log": [{"at": now(), "by": actor, "status": status, "note": ""}]})
    _event(store, ws, actor, "create_task", t["id"], zone=zone_id)
    return t


def set_task_status(store, ws, task: dict, status: str, actor: str, *, assignee: str | None = None, note: str = "",
                    assignee_user: str | None = None) -> dict:
    task = _fresh(store, ws, task)
    if status not in TRANSITIONS.get(task["status"], ()):
        raise OpsError("transition")
    who = task["assignee"] if assignee is None else assignee.strip()
    if status in ("assigned", "in_progress") and not who:
        raise OpsError("assignee")
    rec = {**task, "status": status, "assignee": who,
           "assignee_user": task.get("assignee_user", "") if assignee_user is None else assignee_user, "log": task["log"] + [{"at": now(), "by": actor, "status": status, "note": note}]}
    if status == "in_progress":
        rec["started_at"] = now()
    t = _update(store, ws, "task", rec)
    _event(store, ws, actor, f"task_{status}", t["id"], zone=t["zone_id"])
    return t


def control_sample(results: list[dict], tasks: list[dict], k: int, seed: int) -> list[str]:
    """Random sample of NOT-flagged zones without an open task: needed to estimate missed cases without selection bias."""
    busy = {t["zone_id"] for t in tasks if t["status"] in OPEN_TASK}
    pool = sorted(r["zone_id"] for r in results if r["category"] == "NORMAL" and r["zone_id"] not in busy)
    return sorted(random.Random(seed).sample(pool, min(k, len(pool))))


def overdue(task: dict, today: str) -> bool:
    return task["status"] in OPEN_TASK and bool(task["due"]) and task["due"] < today


# ------------------------------------------------------------------------------------------------ inspections
def validate_inspection(f: dict) -> list[str]:
    errs = []
    if not str(f.get("inspector") or "").strip():
        errs.append("inspector")
    if f.get("condition") not in CONDITIONS:
        errs.append("condition")
    if f.get("finding") not in FINDINGS:
        errs.append("finding")
    if len(str(f.get("observations") or "").strip()) < 5:
        errs.append("observations")
    if any(c not in CAUSES for c in f.get("causes") or []):
        errs.append("causes")
    try:
        a, b = dt.datetime.fromisoformat(f["started_at"]), dt.datetime.fromisoformat(f["ended_at"])
        if not dt.timedelta(0) < b - a <= dt.timedelta(hours=24):
            errs.append("time")
    except (KeyError, TypeError, ValueError):
        errs.append("time")
    lat, lon = f.get("gps_lat"), f.get("gps_lon")
    if (lat is None) != (lon is None) or (lat is not None and not (-90 <= lat <= 90 and -180 <= lon <= 180)):
        errs.append("gps")
    return errs


def submit_inspection(store, ws, task: dict, form: dict, actor: str) -> dict:
    task = _fresh(store, ws, task)
    if task["status"] not in ("assigned", "in_progress", "follow_up"):
        raise OpsError("task_status")
    errs = validate_inspection(form)
    if errs:
        raise OpsError("invalid", errs)
    alert = store.get(ws, task["alert_id"]) if task.get("alert_id") else None
    secs = (dt.datetime.fromisoformat(form["ended_at"]) - dt.datetime.fromisoformat(form["started_at"])).total_seconds()
    status = "follow_up" if form.get("follow_up") else "completed"
    ins_id = f"in-{task['id']}-{task.get('rev')}"
    # move the task first: a second submission of the same visit finds it changed and writes nothing
    _update(store, ws, "task", {**task, "status": status, "inspection_id": ins_id, "completed_at": now(),
                                "log": task["log"] + [{"at": now(), "by": actor, "status": status, "note": ""}]})
    ins = store.insert(ws, "inspection", {
        **form, "id": ins_id, "task_id": task["id"], "alert_id": task.get("alert_id"), "site_id": task["site_id"], "zone_id": task["zone_id"],
        "origin": task["origin"], "satellite_category": task["satellite_category"],
        "satellite_evidence": alert["evidence"] if alert else None, "minutes": round(secs / 60, 1),
        "outcome": outcome_for(form["finding"], bool(task.get("alert_id"))), "verified": False,
        "data_class": "SIMULATED" if task["data_class"] == "SIMULATED" else "PENDING", "submitted_by": actor})
    _event(store, ws, actor, "inspection", ins["id"], zone=task["zone_id"])
    return ins


def verify(store, ws, ins: dict, *, outcome: str, specialist: str, specialist_priority: str | None = None, note: str = "") -> dict:
    """Specialist decision on an inspection. Closes the alert unless the result is inconclusive."""
    allowed = ("confirmed", "false_positive", "inconclusive") if ins.get("alert_id") else ("missed_issue", "no_issue", "inconclusive")
    if outcome not in allowed:
        raise OpsError("outcome")
    if not specialist.strip():
        raise OpsError("specialist")
    ins = _fresh(store, ws, ins)
    out = _update(store, ws, "inspection", {
        **ins, "outcome": outcome, "verified": True, "verified_at": now(), "verified_by": specialist.strip(),
        "specialist_priority": specialist_priority, "verification_note": note.strip(),
        "data_class": "SIMULATED" if ins["data_class"] == "SIMULATED" else "FIELD_VERIFIED"})
    alert = store.get(ws, ins["alert_id"]) if ins.get("alert_id") else None
    if alert:
        done = outcome != "inconclusive"
        _update(store, ws, "alert", {**alert, "outcome": outcome, "status": "closed" if done else alert["status"],
                                "closed_at": now() if done else None})
    _event(store, ws, specialist.strip(), "verify", ins["id"], zone=ins["zone_id"], outcome=outcome)
    return out


# ------------------------------------------------------------------------------------------------ KPIs
def _minutes(a: str | None, b: str | None) -> float | None:
    try:
        return (dt.datetime.fromisoformat(b) - dt.datetime.fromisoformat(a)).total_seconds() / 60
    except (TypeError, ValueError):
        return None


def _mean(xs) -> float | None:
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def kpis(alerts: list[dict], tasks: list[dict], inspections: list[dict]) -> dict:
    active = [a for a in alerts if a["status"] != "closed"]
    v = [i for i in inspections if i.get("verified")]
    return {
        "active_alerts": len(active), "high_alerts": sum(a["evidence"]["category"] == "HIGH" for a in active),
        "pending_tasks": sum(t["status"] in ("pending", "assigned", "in_progress") for t in tasks),
        "follow_up": sum(t["status"] == "follow_up" for t in tasks), "inspections": len(inspections),
        "awaiting_verification": sum(not i.get("verified") for i in inspections),
        "confirmed": sum(i["outcome"] == "confirmed" for i in v), "false_positive": sum(i["outcome"] == "false_positive" for i in v),
        "missed": sum(i["outcome"] == "missed_issue" for i in v), "inconclusive": sum(i["outcome"] == "inconclusive" for i in v),
        "mean_decision_min": _mean(_minutes(a["created_at"], a.get("decided_at")) for a in alerts),
        "mean_inspection_min": _mean(i.get("minutes") for i in inspections),
        "n_decisions": sum(bool(a.get("decided_at")) for a in alerts),
    }


# ------------------------------------------------------------------------------------------------ field trial
def validate_trial(t: dict) -> list[str]:
    errs = []
    try:
        if dt.date.fromisoformat(t["end"]) <= dt.date.fromisoformat(t["start"]):
            errs.append("dates")
    except (KeyError, TypeError, ValueError):
        errs.append("dates")
    if not str(t.get("participants") or "").strip():
        errs.append("participants")
    return errs


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    if not n:
        return None
    p, d = k / n, 1 + z * z / n
    c, h = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (c - h) / d), min(1.0, (c + h) / d)


def classification(inspections: list[dict]) -> dict:
    """Confusion counts from specialist-verified inspections; accuracy = (TP + TN) / all conclusive results."""
    v = [i for i in inspections if i.get("verified")]
    c = {o: sum(i["outcome"] == o for i in v) for o in OUTCOMES}
    tp, fp, fn, tn = c["confirmed"], c["false_positive"], c["missed_issue"], c["no_issue"]
    n = tp + fp + fn + tn
    pairs = [(i["specialist_priority"], i["satellite_category"]) for i in v if i.get("specialist_priority")]
    agree = kappa = None
    if pairs:
        m = len(pairs)
        agree = sum(a == b for a, b in pairs) / m
        pe = sum(sum(a == x for a, _ in pairs) * sum(b == x for _, b in pairs) for x in {x for p in pairs for x in p}) / m ** 2
        kappa = (agree - pe) / (1 - pe) if pe < 1 else None
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "n": n, "inconclusive": c["inconclusive"],
            "accuracy": (tp + tn) / n if n else None, "accuracy_ci": wilson(tp + tn, n),
            "precision": tp / (tp + fp) if tp + fp else None, "recall": tp / (tp + fn) if tp + fn else None,
            "has_controls": fn + tn > 0, "n_rated": len(pairs), "agreement": agree, "kappa": kappa}


def reduction(measures: list[dict], metric: str) -> dict:
    """Relative time reduction = 1 - mean(trial) / mean(baseline), from entered measurements in minutes."""
    b = [m["value"] for m in measures if m["metric"] == metric and m["phase"] == "baseline"]
    t = [m["value"] for m in measures if m["metric"] == metric and m["phase"] == "trial"]
    mb, mt = _mean(b), _mean(t)
    return {"baseline": mb, "trial": mt, "n_baseline": len(b), "n_trial": len(t),
            "reduction": 1 - mt / mb if mb and mt is not None else None}


def target_status(value: float | None, target: float, *, data_class: str, n: int, need: int) -> str:
    """not_measured | demo | insufficient | met | not_met. Only real, sufficient data can be compared with a target."""
    if value is None:
        return "not_measured"
    if data_class == "SIMULATED":
        return "demo"
    if n < need:
        return "insufficient"
    return "met" if value >= target else "not_met"


# ------------------------------------------------------------------------------------------------ demo scenario
def load_demo_scenario(store, ws, site: dict, alerts: list[dict], results: list[dict], ar: bool = False) -> int:
    """Fill the DEMONSTRATION site with labelled example records so every screen can be explored. Refuses real sites."""
    if site["data_class"] != "SIMULATED":
        raise OpsError("demo_only")
    if any(t["site_id"] == site["id"] for t in store.list(ws, "task")):
        raise OpsError("demo_loaded")
    actor, n = "demo", 0
    end = dt.datetime.now(dt.timezone.utc).replace(microsecond=0) - dt.timedelta(hours=3)
    tx = lambda en, arabic: arabic if ar else en  # noqa: E731
    tag = tx("[example]", "[مثال]")
    people = (tx("Example inspector 1", "مفتش المثال 1"), tx("Example inspector 2", "مفتش المثال 2"))
    expert = tx("Example specialist", "مختص المثال")

    def inspect(zone, j, minutes, condition, finding, obs, causes, *, alert=None, outcome=None, rating=None):
        t = create_task(store, ws, site=site, zone_id=zone, actor=actor, alert=alert, assignee=people[j % 2],
                        priority="urgent" if rating == "HIGH" else "normal", origin="control", instructions=tag)
        t = set_task_status(store, ws, t, "in_progress", actor)
        ins = submit_inspection(store, ws, t, {
            "inspector": people[j % 2], "started_at": (end - dt.timedelta(minutes=minutes)).isoformat(), "ended_at": end.isoformat(),
            "condition": condition, "finding": finding, "observations": obs, "causes": causes, "action": "", "follow_up": False,
            "gps_lat": None, "gps_lon": None}, actor)
        if outcome:
            verify(store, ws, ins, outcome=outcome, specialist=expert, specialist_priority=rating)

    new = {a["zone_id"]: a for a in alerts if a["status"] == "new"}
    flagged = [r["zone_id"] for r in results if r["zone_id"] in new]
    if flagged:
        inspect(flagged[0], 0, 42, "strongly_affected", "problem", f"{tag} " + tx("Dry dripper line and wilted saplings.", "خط تنقيط جاف وشتلات ذابلة."),
                ["irrigation"], alert=new[flagged[0]], outcome="confirmed", rating="HIGH")
        n += 1
    if len(flagged) > 2:
        inspect(flagged[2], 1, 51, "good", "no_problem", f"{tag} " + tx("Healthy trees, recently pruned.", "أشجار سليمة بعد تقليم حديث."),
                ["maintenance"], alert=new[flagged[2]], outcome="false_positive", rating="NORMAL")
        n += 1
    if len(flagged) > 1:
        create_task(store, ws, site=site, zone_id=flagged[1], actor=actor, alert=new[flagged[1]], assignee=people[1],
                    due=(dt.date.today() + dt.timedelta(days=3)).isoformat(), instructions=f"{tag} " + tx("Check irrigation delivery and sapling condition.", "افحص وصول الري وحالة الشتلات."))
        n += 1
    for j, z in enumerate(control_sample(results, store.list(ws, "task"), 2, 7)):
        inspect(z, j, 30 + 5 * j, "good", "no_problem", f"{tag} " + tx("No visible issue.", "لا توجد مشكلة ظاهرة."), [],
                outcome="no_issue" if j == 0 else None, rating="NORMAL" if j == 0 else None)
        n += 1
    day = dt.date.today()
    tr = store.put(ws, "trial", {"site_id": site["id"], "start": (day - dt.timedelta(days=14)).isoformat(),
                                 "end": (day + dt.timedelta(days=7 * TRIAL_WEEKS - 14)).isoformat(), "participants": ", ".join(people),
                                 "approval": "demo", "limitations": f"{tag} " + tx("Simulated records only.", "سجلات محاكاة فقط."), "evaluation": "", "data_class": "SIMULATED"})
    for metric, phase, vals in (("prioritisation", "baseline", (120, 135)), ("prioritisation", "trial", (85, 95)),
                                ("inspection", "baseline", (70, 64)), ("inspection", "trial", (52, 55))):
        for v in vals:
            store.put(ws, "measure", {"trial_id": tr["id"], "metric": metric, "phase": phase, "value": float(v), "by": actor,
                                      "source": f"{tag} " + tx("Invented value", "قيمة مختلقة"), "date": day.isoformat(),
                                      "data_class": "SIMULATED"})
    return n
