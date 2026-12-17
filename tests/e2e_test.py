"""The whole customer workflow through the real interface, in account mode.

    python -m tests.e2e_test YOUR_PROJECT_ID     # real Sentinel-2 / Landsat through Google Earth Engine
    python -m tests.e2e_test                     # satellite download replaced by a generated series (no credentials)

Real in both: the app, its forms, uploads and buttons, sign-in, permissions, the SQLite database, the engine, reports.
The FIELD entries are test input typed by the script: nobody visited the area, which is irrigated farmland used to
test the method, not an afforestation site.
"""
import datetime as dt
import io
import json
import os
import sys

from tests import ui_test  # noqa: E402  (points SATRA_DATA_DIR at a temporary folder)
from tests.ui_test import App, check  # noqa: E402

PW = "correct-horse-battery"
PROJECT = sys.argv[1] if len(sys.argv) > 1 else ""
LAT, LON = 27.3986, 42.5262  # the Hail test area (public farmland imagery)
BOUNDARY = json.dumps({"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [[
    [LON - .018, LAT - .016], [LON + .018, LAT - .016], [LON + .018, LAT + .016], [LON - .018, LAT + .016], [LON - .018, LAT - .016]]]}})


def sample_photo() -> bytes:
    from PIL import Image, ImageDraw

    im = Image.new("RGB", (640, 420), "#C9D6C3")
    ImageDraw.Draw(im).text((40, 190), "TEST UPLOAD - not a field photograph", fill="#10261B")
    buf = io.BytesIO()
    im.save(buf, "JPEG")
    return buf.getvalue()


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
    a = App(lang="en", page="overview", project=PROJECT or "test-project")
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
    os.environ["SATRA_ACCOUNTS"] = "database"  # set here so that importing this file changes nothing
    a = visitor()
    a.clean("visitor")
    check("Sign in" in a.text() and "Create the organization" in a.text() and "Zone" not in a.text(), "nothing is visible before sign-in")
    if not PROJECT:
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
    a.at.file_uploader[0].upload("boundary.geojson", BOUNDARY.encode(), "application/geo+json")
    a.click("Add site")
    a.clean("add site")
    check("Site added." in a.text(), "site and project registered with an imported GeoJSON boundary")
    from src.records import SQLiteRecords
    store = SQLiteRecords()
    ws = next("org-" + o["org"] for o in store.list("_accounts", "org"))
    site = store.list(ws, "site")[0]
    check(len(site["boundary"]) == 5 and abs(site["lat"] - LAT) < .001, "the boundary and its centre are stored")
    obs = store.list(ws, "observation")
    check(len(obs) == 1 and len(obs[0]["zones"]) == 16 and obs[0]["processed_at"], "the observation is stored with its provenance")
    check([j["status"] for j in store.list(ws, "job")] == ["succeeded"], "the processing run is logged")
    if PROJECT:
        o = obs[0]
        print(f"REAL observation {o['acquired']} from {o['source']}; alerts: "
              + ", ".join(f"{x['zone_id']}={x['evidence']['score']}" for x in store.list(ws, "alert")))

    # 4-5. observations -> priority alert -> evidence
    a.set(page="alerts")
    a.clean("alerts")
    txt = a.text()
    check(("High inspection priority" in txt or "Review needed" in txt) and "baseline" in txt.lower() and "Sentinel-2" in txt,
          "a priority alert with its evidence and source")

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
    b.get("text_area", "observations").set_value("TEST ENTRY, no visit made: blocked drip line on the north side")
    b.get("number_input", "GPS latitude").set_value(LAT)
    b.get("number_input", "GPS longitude").set_value(LON)
    b.at.file_uploader[0].upload("photo.jpg", sample_photo(), "image/jpeg")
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
    ins = store.list(ws, "inspection")
    check(len(ins) == 1 and ins[0]["verified"] and ins[0]["data_class"] == "FIELD_VERIFIED", "one verified inspection is stored")
    check(store.list(ws, "alert") and any(x["status"] == "closed" for x in store.list(ws, "alert")), "its alert is closed")
    photos = store.list(ws, "photo")
    check(len(photos) == 1 and photos[0]["inspection_id"] == ins[0]["id"] and ins[0]["gps_lat"] == LAT, "photo and coordinates are stored with the inspection")
    d.set(page="alerts")
    d.get("selectbox", "Status").set_value("closed")
    d.run()
    d.get("text_input", "Action taken").set_value("TEST ENTRY: drip line replaced")
    d.click("Mark resolved")
    d.clean("resolve")
    check(any(x.get("resolved_at") for x in store.list(ws, "alert")), "the confirmed alert is resolved")
    check("blocked drip line" in reports.to_csv(reports.inspections_table(ins, False)).decode("utf-8-sig"), "the finding is in the export")
    d.set(page="overview")
    d.clean("overview")
    check("Recurring anomalies" in d.text() and "Pending assignments by inspector" in d.text(), "dashboard answers recurrence and workload")
    d.set(page="admin")
    check("verified a result" in d.text() and "submitted an inspection" in d.text(), "activity log shows the history")

    # second company sees nothing
    e = visitor()
    fill(e, {"Organization name": "Rival Ltd", "Your name": "R", "Administrator username": "rival", "New password (10 characters or more)": PW})
    e.click("Create the organization")
    check("Green Sites" not in e.text() and "North belt" not in e.text() and "Welcome" in e.text(), "another organization sees nothing")
    e.at.query_params["site"] = site["id"]
    e.set(site_id=site["id"], page="alerts")
    check("North belt" not in e.text() and "Zone" not in e.text(), "asking for the other organization's site by id shows nothing")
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
    check("Green Sites Co" in txt and "Rival Ltd" in txt and "North belt" not in txt and "drip line" not in txt, "platform page lists organizations without their records")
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
