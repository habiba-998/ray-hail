"""Registration, sign-in, password reset, user management and every role, through the real forms.

    python -m tests.auth_test

Uses a temporary SQLite database. No satellite service is needed.
"""
import os
import sys

from tests import ui_test  # noqa: E402  (points SATRA_DATA_DIR at a temporary folder)
from tests.ui_test import App, check  # noqa: E402

PW = "correct-horse-battery"
ROLES = {"manager": "Project manager", "specialist": "Environmental specialist", "gis": "GIS analyst",
         "inspector": "Field inspector", "evaluator": "Read-only evaluator"}


def visitor(secrets=None) -> App:
    a = App(lang="en", page="overview", secrets=secrets)
    return a


def widget(a: App, label: str, kind: str = "text_input"):
    return next(w for w in getattr(a.at, kind) if w.label == label)


def fill(a: App, **values) -> None:
    for label, value in values.items():
        widget(a, label).set_value(value)


def sign_in(username: str, password: str) -> App:
    a = visitor()
    fill(a, Username=username, Password=password)
    a.click("Sign in")
    return a


def errors(a: App) -> str:
    return " ".join(e.value for e in a.at.error)


def has(a: App, label: str) -> bool:
    return a.get("button", label) is not None


def register(org: str, user: str, password: str) -> App:
    a = visitor()
    fill(a, **{"Organization name": org, "Your name": user.title(), "Administrator username": user, "New password (10 characters or more)": password})
    a.click("Create the organization")
    return a


def choose_password(a: App, temp: str, new: str) -> None:
    fill(a, **{"Current password": temp, "New password (10 characters or more)": new})
    a.click("Change password")


def manage(admin: App, who: str, action: str, role: str | None = None) -> None:
    admin.set(page="org")
    widget(admin, "User", "selectbox").set_value(who)
    widget(admin, "Action", "selectbox").set_value(action)
    if role:
        widget(admin, "New role (for a role change)", "selectbox").set_value(role)
    admin.click("Apply")
    admin.clean(f"{action} {who}")


def main() -> int:
    os.environ["SATRA_ACCOUNTS"] = "database"

    # ---------------------------------------------------------------- registration and provisioning
    check("weak" not in errors(register("Weak Co", "weakuser", "short")) and "at least 10" in errors(register("Weak Co", "weakuser", "short")),
          "a short password is refused")
    admin = register("Org One", "boss.one", PW)
    admin.clean("registration")
    check("Welcome" in admin.text() and "Org One" in admin.text(), "registration provisions an organization and signs its administrator in")
    check("already used" in errors(register("Other", "boss.one", PW)), "a username cannot be registered twice")
    fill(admin, **{"Site name": "Test belt"})
    admin.get("number_input", "Latitude").set_value(27.5)
    admin.get("number_input", "Longitude").set_value(41.7)
    admin.click("Add site")
    admin.clean("first site")

    # ---------------------------------------------------------------- every role
    temps, sessions = {}, {}
    for role in ROLES:
        admin.set(page="org")
        fill(admin, Name=f"{role} person", Username=f"u.{role}")
        widget(admin, "Role", "selectbox").set_value(role)
        admin.click("Add user")
        temps[role] = admin.at.code[0].value.split()[1]
    for role, label in ROLES.items():
        s = sign_in(f"u.{role}", temps[role])
        check("Choose your own password" in s.text() and not has(s, "Add site"), f"{role}: temporary password must be replaced first")
        choose_password(s, temps[role], f"{PW}-{role[::-1]}")
        s.set(page="sites")
        s.clean(f"{role} sites")
        check(label in s.text(), f"{role}: signed in with that role")
        check(has(s, "Add site") == (role in ("manager", "gis")), f"{role}: may add sites only if permitted")
        s.set(page="org")
        check(not has(s, "Add user") and "Only the organization administrator" in s.text(), f"{role}: cannot manage users")
        s.set(page="admin")
        check("Activity log" not in s.text(), f"{role}: cannot read the activity log")
        sessions[role] = s
    admin.set(page="org")
    check(has(admin, "Add user") and "Organization administrator" in admin.text(), "administrator manages users")

    # ---------------------------------------------------------------- demonstration stays out of customer workspaces
    s = sessions["manager"]
    s.at.query_params["site"] = "demo-afforestation"
    s.set(site_id="demo-afforestation", page="sites")
    check("Demonstration afforestation" not in s.text() and "DEMONSTRATION" not in s.text() and widget(s, "Site", "selectbox").options == ["Test belt"],
          "asking for the demonstration site by id does not open it")

    # ---------------------------------------------------------------- role change, reset, disable
    manage(admin, "u.evaluator", "role", "gis")
    e = sessions["evaluator"]
    e.set(page="sites")
    check("GIS analyst" in e.text() and has(e, "Add site"), "a role change applies to the open session at once")

    manage(admin, "u.manager", "reset")
    temp = admin.at.code[0].value.split()[1]
    s.set(page="sites")
    check("Sign in" in s.text() and "Test belt" not in s.text(), "a password reset ends the open session")
    check("not correct" in errors(sign_in("u.manager", f"{PW}-reganam")), "the old password stops working")
    check("Choose your own password" in sign_in("u.manager", temp).text(), "the temporary password works once replaced")

    manage(admin, "u.inspector", "disable")
    i = sessions["inspector"]
    i.set(page="sites")
    check("Sign in" in i.text() and "Test belt" not in i.text(), "disabling an account ends its session")
    check("not correct" in errors(sign_in("u.inspector", f"{PW}-rotcepsni")), "a disabled account cannot sign in")
    manage(admin, "u.inspector", "enable")
    check(not errors(sign_in("u.inspector", f"{PW}-rotcepsni")), "an enabled account can sign in again")

    # ---------------------------------------------------------------- lockout, sign out, configuration
    for _ in range(5):
        sign_in("u.gis", "wrong-password-here")
    check("Too many wrong passwords" in errors(sign_in("u.gis", f"{PW}-sig")), "five wrong passwords lock the account")
    admin.click("Sign out")
    check("Sign in" in admin.text() and "Test belt" not in admin.text(), "sign out")
    closed = visitor(secrets={"satra": {"self_registration": False}})
    check(not has(closed, "Create the organization") and has(closed, "Sign in"), "self-registration can be switched off")

    print(f"\n{ui_test.COUNT[0]} checks, {'ALL PASS' if not ui_test.FAIL else str(len(ui_test.FAIL)) + ' FAILURE(S)'}")
    return 1 if ui_test.FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
