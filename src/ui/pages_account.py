"""Sign-in, organisation registration, user management and the platform administrator's page."""
from __future__ import annotations

import time

import streamlit as st

from .. import access, accounts
from ..accounts import AccountError
from .core import empty, esc, md, note, table, title
from .i18n import is_ar, ltr, tr

ERRORS = {
    "username": ("Username: 3 to 40 characters, Latin letters, digits, dot, dash or underscore.", "اسم المستخدم: من 3 إلى 40 خانة من الحروف اللاتينية أو الأرقام أو النقطة أو الشرطة."),
    "password": ("Password: at least 10 characters, varied, not containing the username, and different from the old one.", "كلمة المرور: 10 خانات على الأقل ومتنوعة ولا تحتوي اسم المستخدم وتختلف عن السابقة."),
    "old_password": ("The current password is not correct.", "كلمة المرور الحالية غير صحيحة."),
    "org_name": ("Enter the organization name.", "أدخل اسم المنظمة."),
    "taken": ("This username is already used.", "اسم المستخدم مستخدم من قبل."),
    "locked": ("Too many wrong passwords. Try again in 15 minutes.", "محاولات خاطئة كثيرة. حاول بعد 15 دقيقة."),
    "forbidden": ("You are not allowed to do this.", "ليست لديك صلاحية لهذا الإجراء."),
    "role": ("Choose a role.", "اختر الدور."),
    "last_admin": ("The organization needs at least one active administrator.", "تحتاج المنظمة إلى مدير نشط واحد على الأقل."),
    "registrations": ("Too many registrations just now. Try again later.", "طلبات تسجيل كثيرة الآن. حاول لاحقًا."),
}
_REGISTRATIONS: list[float] = []  # per server process
PER_HOUR = 10


def _fail(exc: AccountError) -> None:
    st.error(tr(*ERRORS[exc.args[0]]))


def _wrong() -> None:
    st.error(tr("The username or password is not correct.", "اسم المستخدم أو كلمة المرور غير صحيحة."))


def _enter(user: dict) -> None:
    for key in ("site_id", "zone", "task_id"):  # the requested page is kept
        st.session_state.pop(key, None)
    st.query_params.clear()
    st.session_state.user = user
    st.rerun()


def sign_in_forms(store, secret_users: dict, platform: dict, *, database: bool, registration: bool) -> None:
    """Everything a visitor who is not signed in can do."""
    with st.form("f_login", border=True):
        title(tr("Sign in", "تسجيل الدخول"), tr("Use the account given to you by your organization administrator.",
                                                "استخدم الحساب الذي زوّدك به مدير المنظمة."))
        name = st.text_input(tr("Username", "اسم المستخدم"), max_chars=60)
        pw = st.text_input(tr("Password", "كلمة المرور"), type="password", max_chars=200)
        if st.form_submit_button(tr("Sign in", "دخول"), type="primary"):
            fails = st.session_state.get("_fails", 0)
            key = name.strip().lower()
            found = None
            try:
                if fails < 8:
                    if platform and key == str(platform.get("username", "")).lower():
                        if access.check_password(pw, str(platform.get("password_hash", ""))):
                            found = {"platform": True, "username": key, "demo": False}
                    elif key in secret_users or not database:
                        found = access.sign_in(secret_users, name, pw)
                    else:
                        found = accounts.sign_in(store, name, pw)
            except AccountError as exc:
                _fail(exc)
            else:
                if found:
                    st.session_state.pop("_fails", None)
                    _enter(found)
                st.session_state["_fails"] = fails + 1
                _wrong()
    if not database:
        return
    st.caption(tr("Forgotten password: ask your organization administrator to issue a temporary one.", "عند نسيان كلمة المرور اطلب من مدير المنظمة كلمة مرور مؤقتة."))
    if registration:
        with st.expander(tr("Register a new organization", "تسجيل منظمة جديدة"), icon=":material/domain_add:"):
            with st.form("f_register", border=False):
                org = st.text_input(tr("Organization name", "اسم المنظمة"), max_chars=100)
                full = st.text_input(tr("Your name", "اسمك"), max_chars=60)
                user = st.text_input(tr("Administrator username", "اسم مستخدم المدير"), max_chars=40)
                pw1 = st.text_input(tr("New password (10 characters or more)", "كلمة مرور جديدة (10 خانات أو أكثر)"), type="password", max_chars=200)
                if st.form_submit_button(tr("Create the organization", "إنشاء المنظمة")):
                    now = time.time()
                    _REGISTRATIONS[:] = [t for t in _REGISTRATIONS if now - t < 3600]
                    try:
                        if len(_REGISTRATIONS) >= PER_HOUR:
                            raise AccountError("registrations")
                        found = accounts.register(store, org_name=org, username=user, name=full, password=pw1)
                    except AccountError as exc:
                        _fail(exc)
                    else:
                        _REGISTRATIONS.append(now)
                        _enter(found)
    if st.button(tr("Explore the demonstration (simulated data)", "استكشاف العرض التوضيحي (بيانات محاكاة)"), key="b_demo", icon=":material/visibility:"):
        st.session_state["_demo"] = True
        st.query_params.clear()
        st.rerun()


def password_form(store, user: dict) -> None:
    with st.form("f_password", border=True):
        old = st.text_input(tr("Current password", "كلمة المرور الحالية"), type="password", max_chars=200)
        new = st.text_input(tr("New password (10 characters or more)", "كلمة مرور جديدة (10 خانات أو أكثر)"), type="password", max_chars=200)
        if st.form_submit_button(tr("Change password", "تغيير كلمة المرور"), type="primary"):
            try:
                st.session_state.user = accounts.change_password(store, user, old, new)
            except AccountError as exc:
                _fail(exc)
            else:
                st.session_state["_flash"] = (tr("Password changed.", "تم تغيير كلمة المرور."), "✅")
                st.rerun()


def _temporary(username: str, password: str) -> None:
    st.success(tr("Temporary password, shown only now. Give it to the person securely:", "كلمة مرور مؤقتة تظهر الآن فقط. سلّمها لصاحبها بطريقة آمنة:"))
    st.code(f"{username}  {password}", language=None)


def organisation_page(c) -> None:
    ar, me = is_ar(), c.user
    title(tr("Organization and users", "المنظمة والمستخدمون"), me["org_name"])
    md(f"<div class='facts'><div><span>{tr('Plan', 'الخطة')}</span><b>{tr('Pilot (no billing)', 'تجريبية (دون فوترة)')}</b></div>"
       f"<div><span>{tr('Sites', 'المواقع')}</span><b>{ltr(len(c.sites))}</b></div><div><span>{tr('Users', 'المستخدمون')}</span><b>{ltr(len(me['roster']))}</b></div></div>")
    if me["role"] == "admin":
        role_name = lambda r: access.ROLES[r][1 if ar else 0]  # noqa: E731
        info = accounts.profile(c.store, me)
        with st.expander(tr("Company profile", "ملف المنظمة"), icon=":material/apartment:"):
            with st.form("f_profile", border=False):
                name = st.text_input(tr("Organization name", "اسم المنظمة"), value=info["name"], max_chars=100)
                city = st.text_input(tr("City or region", "المدينة أو المنطقة"), value=info["city"], max_chars=80)
                contact = st.text_input(tr("Work contact (optional)", "جهة التواصل للعمل (اختياري)"), value=info["contact"], max_chars=120)
                if st.form_submit_button(tr("Save profile", "حفظ الملف")):
                    try:
                        accounts.update_profile(c.store, me, name=name, city=city, contact=contact)
                    except AccountError as exc:
                        _fail(exc)
                    else:
                        st.session_state["_flash"] = (tr("Profile saved.", "حُفظ الملف."), "✅")
                        st.rerun()
        table([tr("Name", "الاسم"), tr("Username", "اسم المستخدم"), tr("Role", "الدور"), tr("Active", "نشط")],
              [[esc(m["name"]), ltr(m["username"]), esc(role_name(m["role"])), "✓" if m["active"] else "–"] for m in me["roster"]], raw=(0, 1, 2))
        with st.form("f_member", border=True, clear_on_submit=True):
            x, y, z = st.columns(3)
            full = x.text_input(tr("Name", "الاسم"), max_chars=60)
            user = y.text_input(tr("Username", "اسم المستخدم"), max_chars=40)
            role = z.selectbox(tr("Role", "الدور"), list(access.ROLES), index=4, format_func=role_name)
            if st.form_submit_button(tr("Add user", "إضافة مستخدم"), type="primary"):
                try:
                    temp = accounts.add_member(c.store, me, username=user, name=full, role=role)
                except AccountError as exc:
                    _fail(exc)
                else:
                    st.session_state["_temp"] = (user.strip().lower(), temp)
                    st.rerun()
        if "_temp" in st.session_state:
            _temporary(*st.session_state.pop("_temp"))
        others = [m for m in me["roster"] if m["username"] != me["username"]]
        if others:
            with st.form("f_manage", border=True):
                x, y, z = st.columns(3)
                who = x.selectbox(tr("User", "المستخدم"), [m["username"] for m in others])
                what = y.selectbox(tr("Action", "الإجراء"), ["role", "disable", "enable", "reset"], format_func={
                    "role": tr("Change role", "تغيير الدور"), "disable": tr("Disable account", "إيقاف الحساب"),
                    "enable": tr("Enable account", "تفعيل الحساب"), "reset": tr("Reset password", "إعادة تعيين كلمة المرور")}.get)
                role = z.selectbox(tr("New role (for a role change)", "الدور الجديد (عند تغيير الدور)"), list(access.ROLES), format_func=role_name)
                if st.form_submit_button(tr("Apply", "تطبيق")):
                    try:
                        if what == "reset":
                            st.session_state["_temp"] = (who, accounts.reset_password(c.store, me, who))
                        else:
                            accounts.change_member(c.store, me, who, role=role if what == "role" else None,
                                                   active={"disable": False, "enable": True}.get(what))
                    except AccountError as exc:
                        _fail(exc)
                    else:
                        st.rerun()
    else:
        note(tr("Only the organization administrator manages users.", "يدير المستخدمين مدير المنظمة فقط."))
    with st.expander(tr("Change my password", "تغيير كلمة المرور الخاصة بي"), icon=":material/key:"):
        password_form(c.store, me)


def platform_page(store) -> None:
    title(tr("Platform administration", "إدارة المنصة"), tr("Organizations and their usage. Their operational records are not visible here.",
                                                          "المنظمات واستخدامها. لا تظهر هنا سجلاتها التشغيلية."))
    orgs = accounts.organisations(store)
    if not orgs:
        empty(tr("No organization has registered yet.", "لم تُسجَّل أي منظمة بعد."))
        return
    table([tr("Organization", "المنظمة"), tr("Created", "تاريخ التسجيل"), tr("Users", "المستخدمون"), tr("Administrators", "المديرون"), tr("Active", "نشطة")],
          [[esc(o["name"]), ltr(o["created"]), ltr(o["users"]), ltr(", ".join(o["admins"])), "✓" if o["active"] else "–"] for o in orgs], raw=(0, 1, 2, 3))
    with st.form("f_platform", border=True):
        x, y = st.columns(2)
        names = {o["org"]: o["name"] for o in orgs}
        org = x.selectbox(tr("Organization", "المنظمة"), list(names), format_func=names.get)
        what = y.selectbox(tr("Action", "الإجراء"), ["suspend", "activate"], format_func={"suspend": tr("Suspend", "إيقاف"), "activate": tr("Activate", "تفعيل")}.get)
        if st.form_submit_button(tr("Apply", "تطبيق")):
            accounts.platform_set_active(store, org, what == "activate")
            st.rerun()
    with st.form("f_platform_reset", border=True):
        who = st.text_input(tr("Administrator username to reset", "اسم مستخدم المدير المراد إعادة تعيينه"), max_chars=40)
        if st.form_submit_button(tr("Reset password", "إعادة تعيين كلمة المرور")):
            try:
                _temporary(who.strip().lower(), accounts.platform_reset(store, who.strip().lower()))
            except AccountError as exc:
                _fail(exc)
