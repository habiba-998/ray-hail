"""The whole customer workflow through the real interface, in account mode.

    python -m tests.e2e_test

Real: the app, its forms and buttons, sign-in, permissions, the SQLite database, the priority engine and the reports.
STUBBED: only the satellite download (Google Earth Engine needs credentials). A generated series stands in for it, so
this run does NOT verify real image processing (use tests/ee_check.py with a project for that).
"""
import datetime as dt
import os
import tempfile

os.environ["SATRA_DATA_DIR"] = tempfile.mkdtemp(prefix="satra_e2e_")
os.environ["SATRA_ACCOUNTS"] = "database"
os.environ.pop("EE_PROJECT", None)

from tests import ui_test  # noqa: E402
from tests.ui_test import App, check  # noqa: E402

PW = "correct-horse-battery"


def stub_satellite() -> None:
    import pandas as pd

    import src.data_acquisition as gee
    import src.ui.core as core
    from src.demo_data import DemoAfforestation

    def both(bounds, zones):
        return DemoAfforestation(bounds).zone_series(pd.DataFrame(zones).assign(in_boundary=True))

    def nothing(*a, **k):
        raise RuntimeError("not available in this test")

    gee.init_earth_engine = lambda *a, **k: (True, "stub")
    core.ee_series = lambda b, z, s, e: both(b, z)[0]
    core.ee_lst = lambda b, z, s, e: both(b, z)[1]
    core.ee_samples = core.ee_weather = core.ee_image = nothing


def visitor() -> App:
    a = App(lang="en", page="overview", project="test-project")
    a.at.session_state["ws"] = None
    return a


def fill(a: App, values: dict) -> None:
    for label, value in values.items():
        kind = "selectbox" if label in ("Role",) else "text_input"
        w = next(w for w in getattr(a.at, kind) if w.label == label)
        w.set_value(value)


def sign_in(username: str, password: str) -> App:
    a = visitor()
    fill(a, {"Username": username, "Password": password})
    a.click("Sign in")
    return a


def main() -> int:
    a = visitor()
    a.clean("visitor")
    check("Sign in" in a.text() and "Create the organization" in a.text() and "Zone" not in a.text(), "nothing is visible before sign-in")
    stub_satellite()

    # 1-2. register the company and its administrator
    fill(a, {"Organization name": "Green Sites Co", "Your name": "Huda Admin", "Administrator username": "huda", "New password (10 characters or more)": PW})
    a.click("Create the organization")
    a.clean("registration")
    txt = a.text()
    check("Welcome" in txt and "Green Sites Co" in txt and "Add your first monitoring site" in txt, "registration opens an empty workspace")
    check("Demonstration afforestation" not in txt and "Hail" not in txt, "no demonstration or test-scene data in a customer workspace")

    # users
    temps = {}
    for name, full, role in (("sami", "Sami Inspector", "inspector"), ("noura", "Noura Specialist", "specialist")):
        fill(a, {"Name": full, "Username": name, "Role": role})
        a.click("Add user")
        a.clean(f"add {name}")
        temps[name] = a.at.code[0].value.split()[1]

    # 3. site and project
    fill(a, {"Site name": "North belt", "Project or owner (optional)": "Belt 2027"})
    a.get("number_input", "Latitude").set_value(27.5)
    a.get("number_input", "Longitude").set_value(41.7)
    a.click("Add site")
    a.clean("add site")
    check("Site added." in a.text(), "site and project registered")

    # 4-5. observations -> priority alert -> evidence
    a.set(page="alerts")
    a.clean("alerts")
    txt = a.text()
    check("High inspection priority" in txt and "baseline" in txt.lower() and "Sentinel-2" in txt, "a priority alert with its evidence and source")

    # 6. assign
    a.get("selectbox", "Assign to").set_value("sami")
    a.click("Create inspection task")
    check("Task created for zone" in a.text(), "inspection task assigned to a member")

    # temporary password must be replaced
    b = sign_in("sami", temps["sami"])
    check("Choose your own password" in b.text() and "Zone" not in b.text(), "a temporary password gives no access until replaced")
    fill(b, {"Current password": temps["sami"], "New password (10 characters or more)": PW + "-sami"[::-1]})
    b.click("Change password")
    b.clean("inspector password")

    # 7-8. field record
    b.set(page="tasks")
    b.click("Start inspection")
    b.clean("start")
    b.get("time_input", "Start time").set_value(dt.time(0, 0))
    b.get("time_input", "End time").set_value(dt.time(0, 35))
    b.get("selectbox", "Vegetation condition").set_value("partly_affected")
    b.get("selectbox", "Finding").set_value("problem")
    b.get("text_area", "observations").set_value("Blocked drip line on the north side")
    b.click("Submit inspection")
    b.clean("submit")
    check("Inspection saved" in b.text() and "Sami Inspector" in b.text(), "inspection submitted under the signed-in name")
    check(b.get("button", "Save decision") is None, "the inspector cannot verify")

    # 9. verify
    c = sign_in("noura", temps["noura"])
    fill(c, {"Current password": temps["noura"], "New password (10 characters or more)": PW + "-noura"[::-1]})
    c.click("Change password")
    c.set(page="records")
    c.click("Save decision")
    c.clean("verify")
    check("Decision saved" in c.text() and "Noura Specialist" in c.text(), "specialist verifies the alert")

    # 10. report, after a restart of the session
    d = sign_in("huda", PW)
    d.set(page="reports")
    d.clean("reports")
    check(len(d.at.get("download_button")) == 6, "report downloads offered")
    from src import reports
    from src.records import SQLiteRecords
    store = SQLiteRecords()
    ws = next("org-" + o["org"] for o in store.list("_accounts", "org"))
    ins = store.list(ws, "inspection")
    check(len(ins) == 1 and ins[0]["verified"] and ins[0]["data_class"] == "FIELD_VERIFIED", "one verified inspection is stored")
    check(store.list(ws, "alert") and any(x["status"] == "closed" for x in store.list(ws, "alert")), "its alert is closed")
    check("Blocked drip line" in reports.to_csv(reports.inspections_table(ins, False)).decode("utf-8-sig"), "the finding is in the export")
    d.set(page="admin")
    check("verified a result" in d.text() and "submitted an inspection" in d.text(), "activity log shows the history")

    # second company sees nothing
    e = visitor()
    fill(e, {"Organization name": "Rival Ltd", "Your name": "R", "Administrator username": "rival", "New password (10 characters or more)": PW})
    e.click("Create the organization")
    check("Green Sites" not in e.text() and "North belt" not in e.text() and "Welcome" in e.text(), "another organization sees nothing")
    for lang in ("ar",):
        for page in ("overview", "sites", "map", "analysis", "alerts", "tasks", "records", "trial", "reports", "org", "data", "admin"):
            d.set(lang=lang, page=page)
            d.clean(f"customer {lang}/{page}")

    # platform administrator: defined only in server secrets; sees organizations, not their records
    from src.access import hash_password
    boss = {"satra_platform": {"username": "platform.owner", "password_hash": hash_password(PW + "-platform")}}

    def as_platform() -> App:
        x = App(lang="en", page="overview", secrets=boss)
        fill(x, {"Username": "platform.owner", "Password": PW + "-platform"})
        x.click("Sign in")
        return x

    p = as_platform()
    p.clean("platform")
    txt = p.text()
    check("Green Sites Co" in txt and "Rival Ltd" in txt and "North belt" not in txt and "Blocked drip" not in txt, "platform page lists organizations without their records")
    p.get("selectbox", "Action").set_value("suspend")
    p.click("Apply")
    p.clean("suspend")
    orgs = {o["name"]: o["active"] for o in store.list("_accounts", "org")}
    check(sum(not v for v in orgs.values()) == 1, "one organization suspended")
    name = next(n for n, v in orgs.items() if not v)
    blocked = sign_in("huda" if name == "Green Sites Co" else "rival", PW)
    check("not correct" in " ".join(e.value for e in blocked.at.error), "a suspended organization cannot sign in")

    print(f"\n{ui_test.COUNT[0]} checks, {'ALL PASS' if not ui_test.FAIL else str(len(ui_test.FAIL)) + ' FAILURE(S)'}")
    return 1 if ui_test.FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
