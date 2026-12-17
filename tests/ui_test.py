"""Headless test of the whole application (Streamlit AppTest): pages, languages, roles, user journeys, failure and sign-in.

Run from the project root:
    python -m tests.ui_test                 # demonstration site, journeys A-D, failure path, sign-in
    python -m tests.ui_test YOUR_PROJECT_ID # additionally a real Earth Engine test scene

Records go to a temporary folder; nothing outside it is written.
"""
import os
import re
import sys
import tempfile

os.environ["SATRA_DATA_DIR"] = tempfile.mkdtemp(prefix="satra_test_")
os.environ.pop("EE_PROJECT", None)
os.environ["SATRA_DEMO"] = "1"  # the journeys use the simulated site; launch_mode() checks the public default

from streamlit.testing.v1 import AppTest  # noqa: E402

PAGES = "overview sites map analysis alerts tasks records trial reports data admin".split()
FAIL, COUNT = [], [0]


def check(cond, msg: str) -> None:
    COUNT[0] += 1
    print(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        FAIL.append(msg)


class App:
    """One browser session. `lang` is also patched in src.ui.i18n because AppTest evaluates option labels outside the session."""

    def __init__(self, ws="testworkspace1", lang="en", role="manager", site="demo-afforestation", page="overview", project="", secrets=None):
        self.at = AppTest.from_file("../app.py", default_timeout=600)
        for k, v in (secrets or {}).items():
            self.at.secrets[k] = v
        st = {"ws": ws, "lang": lang, "role": role, "site_id": site, "page": page, "_ee_project_override": project}
        for k, v in st.items():
            self.at.session_state[k] = v
        self.lang = lang
        self.run()
        self.run()  # the first run re-imports src.*, which drops the language patch

    def run(self):
        import src.ui.i18n as i18n
        i18n.lang = lambda: self.lang
        self.at.run()
        return self

    def set(self, **kw):
        self.lang = kw.get("lang", self.lang)
        for k, v in kw.items():
            self.at.session_state[k] = v
        return self.run()

    def get(self, kind, label=None, key=None):
        items = [w for w in getattr(self.at, kind) if (key is None or (w.key or "").startswith(key)) and (label is None or label in w.label)]
        return items[0] if items else None

    def click(self, label=None, key=None):
        import src.ui.i18n as i18n
        i18n.lang = lambda: self.lang
        self.get("button", label, key).click().run()
        return self

    def text(self) -> str:
        a = self.at
        parts = [m.value for m in a.markdown if "<style" not in m.value] + [x.value for k in ("caption", "info", "warning", "success", "error") for x in getattr(a, k)]
        parts += [w.label for k in ("button", "expander", "selectbox", "text_input", "number_input", "toggle") for w in getattr(a, k)]
        return re.sub(r"<[^>]+>", " ", " ".join(str(p) for p in parts))

    def clean(self, where):
        check(not self.at.exception and not self.at.error, f"{where}: no exception or error box {[e.message for e in self.at.exception][:1]}{[e.value for e in self.at.error][:1]}")


def every_page(app: App, where: str, data_chip: dict) -> None:
    for lang in ("ar", "en"):
        for page in PAGES:
            app.set(lang=lang, page=page)
            app.clean(f"{where} {lang}/{page}")
            txt = app.text()
            check(data_chip[lang] in txt, f"{where} {lang}/{page}: data class is visible")
            body = re.sub(r"اللغة / Language|العربية|ساترا", "", txt)
            if lang == "en":
                check(not re.search("[\u0600-\u06ff]{2,}", body), f"{where} en/{page}: no Arabic text left {re.findall('[\u0600-\u06ff]{2,}', body)[:3]}")
            else:
                check(not re.search("[٠-٩]", txt) and len(re.findall("[\u0600-\u06ff]+", txt)) > 40, f"{where} ar/{page}: Arabic text with one digit system")
            check(not re.search(r"\bRAYY\b|Traceback|\bnan\b|\bNone\b(?!: analysis)", txt), f"{where} {lang}/{page}: no old name, trace, nan or None {re.findall(".{25}None.{10}", txt)[:1]}")


def journeys() -> None:
    # A. Project manager (English): find the first zone, understand why, assign it
    a = App(ws="journeyspace01")
    a.clean("A start")
    txt = a.text()
    check("first" in txt.lower() and "fell" in txt and "since" in txt, "A: overview names the first zone and the reason")
    a.click(key="ov_alert")
    check(a.at.session_state["page"] == "alerts", "A: the overview opens the alert")
    a.click("Acknowledge")
    check("Alert acknowledged." in a.text() and "Reviewed" in a.text(), "A: alert acknowledged")
    a.get("text_input", "Assign to").set_value("Inspector One")
    a.click("Create inspection task")
    check("Task created for zone" in a.text(), "A: alert converted to a task")
    a.set(page="tasks")
    check("Inspector One" in a.text() and "Assigned" in a.text() and "Satellite alert" in a.text(), "A: task lists inspector, status and origin")
    a.set(page="reports")
    a.clean("A reports")
    labels = [getattr(b, "label", "") or getattr(getattr(b, "proto", None), "label", "") for b in a.at.get("download_button")]
    check(len(labels) == 6, f"A: six downloads offered {labels}")

    # B. Field inspector (Arabic): receive, start, submit; invalid form is refused
    b = App(ws="journeyspace01", lang="ar", role="inspector", page="tasks")
    b.clean("B start")
    check("Inspector One" in b.text(), "B: the task survives into another session")
    check(b.get("button", "إنشاء مهمة الفحص") is None and b.get("expander", "الإسناد أو تغيير الحالة") is None, "B: an inspector cannot create or reassign tasks")
    b.click("بدء الفحص")
    check("نموذج الفحص" in b.text(), "B: the inspection form opens")
    b.click("إرسال الفحص")
    check(any("لم يُحفظ" in e.value and "حالة الغطاء النباتي" in e.value for e in b.at.error), "B: an incomplete form is refused and names the missing fields")
    import datetime as dt
    b.get("time_input", "وقت البداية").set_value(dt.time(0, 0))
    b.get("time_input", "وقت النهاية").set_value(dt.time(0, 40))
    b.get("selectbox", "حالة الغطاء النباتي").set_value("partly_affected")
    b.get("selectbox", "النتيجة الميدانية").set_value("problem")
    b.get("text_area", "الملاحظات الميدانية").set_value("خط تنقيط مسدود في الجهة الشمالية")
    b.get("multiselect", "أسباب محتملة").set_value(["irrigation"])
    b.click("إرسال الفحص")
    check(b.at.session_state["page"] == "records" and "حُفظ الفحص" in b.text(), "B: inspection saved")
    check("خط تنقيط مسدود" in b.text() and "مبدئي" in b.text() and "بانتظار تحقق مختص بيئي" in b.text(), "B: the record is provisional until a specialist verifies it")
    check(b.get("button", "حفظ القرار") is None, "B: an inspector cannot verify")

    # C. Environmental specialist (English): study the indicators, then verify
    s = App(ws="journeyspace01", role="specialist", page="analysis")
    s.clean("C analysis")
    for phrase in ("NDVI", "Baseline", "cause unknown", "does not measure soil water", "not a probability"):
        check(phrase in s.text(), f"C: analysis shows '{phrase}'")
    s.get("selectbox", "Satellite source").set_value("L89")
    s.run()
    s.clean("C Landsat temperature")
    s.get("selectbox", "Length of period").set_value(90)
    s.get("selectbox", "Comparison").set_value(30)
    s.click("Apply")
    s.clean("C custom period")
    check("Alerts are not created or changed from this view." in s.text(), "C: a custom period does not touch alerts")
    s.click("Back to latest")
    s.set(page="records")
    before = s.text()
    s.get("selectbox", "Your own priority rating").set_value("HIGH")
    s.get("text_input", "Specialist name").set_value("Specialist S")
    s.click("Save decision")
    check("Decision saved" in s.text() and "Verified by" in s.text() and "provisional" in before and "provisional" not in s.text(), "C: the specialist verifies the result")
    s.set(page="trial")
    check("Simulated example, not a result" in s.text() and "Target — to be validated through the proposed field trial." in s.text(), "C: simulated results are never shown as achieved targets")
    s.set(page="alerts")
    al = s.get("selectbox", "Status")
    al.set_value("closed")
    s.run()
    check("Verified" in s.text() or "Rejected" in s.text(), "C: the verified alert is closed and stays in the history")
    if s.get("button", "Mark resolved"):
        s.get("text_input", "Action taken").set_value("Drip line repaired")
        s.click("Mark resolved")
        check("Resolved" in s.text() and "Drip line repaired" in s.text(), "C: a confirmed alert is resolved with the action taken")

    # D. Evaluator (Arabic): reads everything, changes nothing
    e = App(ws="journeyspace01", lang="ar", role="evaluator")
    for phrase in ("من أين يبدأ الفريق الميداني", "كيف تعمل المنصة", "ما زال يحتاج إلى تحقق ميداني", "منفّذ", "ولم يُقَس بعد"):
        check(phrase in e.text(), f"D: overview answers «{phrase}»")
    allowed = ("nav_", "ov_", "gt_", "rec_", "mp_", "s_apply", "b_", "dl_")
    for page in PAGES:
        e.set(page=page)
        e.clean(f"D {page}")
        extra = [x.label for x in e.at.button if not (x.key or "").startswith(allowed)]
        check(not extra, f"D {page}: no editing controls {extra}")


def navigation_and_filters() -> None:
    n = App(ws="navigationspace")
    for page in PAGES:
        n.click(key=f"nav_{page}")
        check(n.at.session_state["page"] == page and not n.at.exception, f"navigation button opens {page}")
    n.set(page="map")
    for layer in ("NDVI", "NDRE", "NDMI", "LST", "priority"):
        n.get("selectbox", "Layer").set_value(layer)
        n.run()
        n.clean(f"map layer {layer}")
    n.get("toggle", "image").set_value(True)
    n.run()
    n.clean("map with the simulated image")
    for z in ("A1", "B4", "D4"):
        n.get("selectbox", "Zone").set_value(z)
        n.run()
        check(f"Zone {z}" in n.text() and n.at.session_state["zone"] == z, f"map details follow zone {z}")
    n.get("multiselect", "Show categories").set_value([])
    n.run()
    n.clean("map with every category hidden")
    n.set(page="alerts")
    n.get("selectbox", "Priority").set_value("REVIEW")
    n.run()
    check("Alerts shown: 2" in n.text(), "alert filter by priority")
    n.set(page="tasks")
    n.get("button", "Load example field records").click()
    n.run()
    check("DEMONSTRATION" in n.text() and "Example inspector" in n.text(), "example records load and are labelled")
    n.get("number_input", "Number of zones").set_value(2)
    n.click("Create control tasks")
    check("Control tasks created" in n.text() and "Control sample" in n.text(), "control sample creates tasks for unflagged zones")
    n.set(page="trial")
    n.get("number_input", "Minutes").set_value(50.0)
    n.get("text_input", "How was it measured").set_value("stopwatch, test")
    n.click("Add measurement")
    check("Measurement added." in n.text() and "stopwatch, test" in n.text(), "trial measurement saved with its source")
    n.set(page="sites")
    n.get("text_input", "Site name").set_value("Bad")
    n.get("number_input", "Latitude").set_value(60.0)
    n.get("number_input", "Longitude").set_value(10.0)
    n.click("Add site")
    check(any("coordinates" in x.value for x in n.at.error), "a site outside Saudi Arabia is refused")
    n.get("selectbox", "Site importance").set_value("high")
    n.click("Save importance")
    check("Priorities were recalculated" in n.text() and not n.at.exception, "site importance is saved")
    n.set(role="admin", page="admin")
    check("Activity log" in n.text() and not re.search("internal estimate|Fixed cost|Initial funding", n.text()), "no internal cost estimates are shown, even to administrators")


def unavailable() -> None:
    u = App(ws="failurespace001", site="hail-scene-1", project="satra-nonexistent-project-000")
    for page in PAGES:
        u.set(page=page)
        check(not u.at.exception, f"satellite failure {page}: no exception")
        txt = u.text()
        check("DATA UNAVAILABLE" in txt and "No simulated values are shown in their place." in txt, f"satellite failure {page}: state is explicit")
        check("DEMONSTRATION – simulated data" not in txt or page == "data", f"satellite failure {page}: nothing simulated is substituted")
        check(not re.search("EEException|Traceback|nonexistent-project", txt), f"satellite failure {page}: no technical detail leaks")


def missing_table() -> None:
    """Supabase configured, migration not run: the app keeps working on temporary storage and says so."""
    import http.server
    import threading

    class NotFound(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(404)
            self.end_headers()

        do_POST = do_GET

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), NotFound)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    import streamlit as st
    st.cache_resource.clear()
    m = App(ws="missingtable01", secrets={"supabase": {"url": f"http://127.0.0.1:{srv.server_port}", "service_key": "test"}})
    m.clean("missing database table")
    check("Permanent storage is not set up yet" in m.text() and "High inspection priority" in m.text(), "missing database table: the app works and warns that storage is temporary")
    m.set(page="admin")
    m.clean("missing database table, admin")
    srv.shutdown()
    st.cache_resource.clear()


def launch_mode() -> None:
    """The public default: nothing simulated anywhere, and no substitute values when the satellite service is missing."""
    os.environ.pop("SATRA_DEMO")
    try:
        a = App(ws="launchworkspace1", site="demo-afforestation")
        for lang in ("en", "ar"):
            for page in PAGES:
                if page == "org":
                    continue
                a.set(lang=lang, page=page)
                a.clean(f"launch {lang}/{page}")
                check(not re.search("DEMONSTRATION|Demonstration afforestation|Load example field|توضيحي – بيانات محاكاة|موقع تشجير توضيحي", a.text()),
                      f"launch {lang}/{page}: nothing simulated is offered")
        a.set(lang="en", page="overview")
        check("DATA UNAVAILABLE" in a.text() and "Working in this prototype" not in a.text(), "launch: missing data is stated, and no presentation text")
    finally:
        os.environ["SATRA_DEMO"] = "1"


def signed_in() -> None:
    from src.access import hash_password
    users = {"satra_users": {
        "lead": {"name": "Lead", "role": "manager", "org": "one", "password_hash": hash_password("test-password-1"), "sites": ["hail-scene-2"]},
        "other": {"name": "Other", "role": "specialist", "org": "two", "password_hash": hash_password("test-password-2")}}}

    def login(name, pw):
        x = App(page="tasks", secrets=users)
        check("Sign in" in x.text() and "Zone" not in x.text(), f"sign-in ({name}): nothing is visible before sign-in")
        x.at.text_input[0].set_value(name)
        x.at.text_input[1].set_value(pw)
        x.click("Sign in")
        return x

    bad = login("lead", "wrong")
    check(any("not correct" in e.value for e in bad.at.error), "sign-in: a wrong password is refused")
    one = login("lead", "test-password-1")
    check("Lead · Project manager" in one.text() and one.get("selectbox", "View as") is None, "sign-in: the role is fixed by the account")
    opts = one.get("selectbox", "Site").options
    check(len(opts) == 1 and "scene 2" in opts[0], f"sign-in: only permitted sites, and never the demonstration site {opts}")
    from src import ops
    from src.records import SQLiteRecords
    ops.create_task(SQLiteRecords(), "org-one", site={"id": "hail-scene-2", "data_class": "REAL"}, zone_id="A1", actor="Lead", assignee="Field Person One")
    one.set(page="tasks")
    check("Field Person One" in one.text(), "sign-in: organization one has records")
    two = login("other", "test-password-2")
    check("Field Person One" not in two.text(), "sign-in: organization two cannot see them")
    two.click("Sign out")
    check("Sign in" in two.text() and "Zone" not in two.text(), "sign-out returns to the sign-in page")


def main(project: str | None) -> int:
    chip = {"ar": "توضيحي – بيانات محاكاة", "en": "DEMONSTRATION – simulated data"}
    every_page(App(ws="pagesworkspace1"), "demo", chip)
    journeys()
    navigation_and_filters()
    unavailable()
    missing_table()
    signed_in()
    launch_mode()
    if project:
        r = App(ws="realworkspace01", site="hail-scene-1", project=project)
        every_page(r, "real", {"ar": "بيانات حقيقية – رصد فضائي", "en": "REAL DATA – satellite observations"})
        r.set(lang="en", page="map")
        r.get("toggle", "image").set_value(True)
        r.run()
        r.clean("real map with the Sentinel-2 image")
        check("simulated" not in r.text().lower(), "real map: nothing simulated")
    print(f"\n{COUNT[0]} checks, " + ("ALL PASS" if not FAIL else f"{len(FAIL)} FAILURE(S)"))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))
