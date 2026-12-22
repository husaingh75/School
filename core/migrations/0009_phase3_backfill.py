"""Phase 3 backfill (existing installations keep every balance and every right they had):
* learning sections Arabic (default) and English;
* one cashbox per cashier (till) and per non-cash payment method (bank / wallet), same opening balance, plus a Main safe;
* every existing user and role keeps access to ALL sections (nothing becomes hidden after the upgrade);
* the default admin with the default password must change it at next sign-in;
* new permissions are created and granted to the roles that already had the equivalent older right."""
from django.db import migrations

CUSTOM = {   # codename -> name, for core.AccessRight
    "dash_cashboxes": "Dashboard: cashbox balances", "dash_today": "Dashboard: today's receipts and expenses",
    "dash_mtd": "Dashboard: month to date vs previous month", "dash_trend": "Dashboard: collections vs expenses trend",
    "dash_revenue_cat": "Dashboard: revenue by fee category", "dash_expense_cat": "Dashboard: expenses by category",
    "dash_rate_grade": "Dashboard: collection rate per grade", "dash_rate_section": "Dashboard: collection rate per section",
    "dash_bus_summary": "Dashboard: bus summary", "dash_ageing": "Dashboard: arrears ageing",
    "bulk_update_students": "Bulk update students", "view_audit": "View the audit log",
    "edit_locked_period": "Edit entries in a locked period",
}
REPORTS = {"view_report_cashboxes": "View cashbox balances and ledgers", "view_report_transfers": "View transfer register",
           "view_report_cashcounts": "View cash count differences", "view_report_cashier_perf": "View cashier performance",
           "view_report_day_sheet": "View cashier day sheet"}
FIN_WIDGETS = ["dash_cashboxes", "dash_today", "dash_mtd", "dash_trend", "dash_revenue_cat", "dash_expense_cat",
               "dash_rate_grade", "dash_rate_section", "dash_ageing"]


def crud(Perm, ct, model, label):
    out = {}
    for a, verb in (("view", "Can view"), ("add", "Can add"), ("change", "Can change"), ("delete", "Can delete")):
        out[a], _ = Perm.objects.get_or_create(content_type=ct, codename=f"{a}_{model}", defaults={"name": f"{verb} {label}"})
    return out


def forwards(apps, schema_editor):
    Section, Cashbox, Cashier, PM = (apps.get_model("core", m) for m in ("Section", "Cashbox", "Cashier", "PaymentMethod"))
    UA, RA, User, Group = apps.get_model("core", "UserAccess"), apps.get_model("core", "RoleAccess"), apps.get_model("auth", "User"), apps.get_model("auth", "Group")
    CT, Perm = apps.get_model("contenttypes", "ContentType"), apps.get_model("auth", "Permission")

    if not Section.objects.exists():
        Section.objects.create(name="عربي", name_en="Arabic", code="AR", sort_order=1, is_default=True)
        Section.objects.create(name="لغات (إنجليزي)", name_en="English", code="EN", sort_order=2)

    for c in Cashier.objects.all():
        if not Cashbox.objects.filter(cashier=c).exists():
            b = Cashbox.objects.create(name=c.name, kind="till", cashier=c, opening_balance=c.opening_balance, is_active=c.is_active)
            if c.user_id:
                b.users.add(c.user_id)
    for m in PM.objects.filter(is_cash=False):
        if not Cashbox.objects.filter(method=m).exists():
            label = f"{m.name} {m.name_en}".lower()
            kind = "wallet" if ("wallet" in label or "محفظة" in label) else "bank"
            Cashbox.objects.create(name=m.name, name_en=m.name_en, kind=kind, method=m, opening_balance=m.opening_balance, is_active=m.is_active)
    if not Cashbox.objects.filter(kind="safe").exists():
        Cashbox.objects.create(name="الخزينة الرئيسية", name_en="Main safe", kind="safe", sort_order=0)

    from django.contrib.auth.hashers import check_password
    for u in User.objects.all():
        acc, _ = UA.objects.get_or_create(user=u, defaults={"all_sections": True})
        if u.username == "admin" and check_password("admin123", u.password):
            acc.must_change_password = True; acc.save()
    for g in Group.objects.all():
        RA.objects.get_or_create(group=g, defaults={"all_sections": True})

    # ---- permissions
    ct_core, _ = CT.objects.get_or_create(app_label="core", model="accessright")
    ct_rep, _ = CT.objects.get_or_create(app_label="reports", model="reportaccess")
    P = {}
    for code, name in CUSTOM.items():
        P[code], _ = Perm.objects.get_or_create(content_type=ct_core, codename=code, defaults={"name": name})
    for code, name in REPORTS.items():
        P[code], _ = Perm.objects.get_or_create(content_type=ct_rep, codename=code, defaults={"name": name})
    cb = crud(Perm, CT.objects.get_or_create(app_label="core", model="cashbox")[0], "cashbox", "cashbox")
    sec = crud(Perm, CT.objects.get_or_create(app_label="core", model="section")[0], "section", "section")
    fs = crud(Perm, CT.objects.get_or_create(app_label="core", model="feeschedule")[0], "feeschedule", "fee schedule")
    ct_tr = CT.objects.get_or_create(app_label="finance", model="cashboxtransfer")[0]
    tr = crud(Perm, ct_tr, "cashboxtransfer", "cashbox transfer")
    tr["confirm"], _ = Perm.objects.get_or_create(content_type=ct_tr, codename="confirm_cashboxtransfer", defaults={"name": "Confirm or reject transfers"})
    ct_cc = CT.objects.get_or_create(app_label="finance", model="cashcount")[0]
    cc = crud(Perm, ct_cc, "cashcount", "cash count")
    cc["reopen"], _ = Perm.objects.get_or_create(content_type=ct_cc, codename="reopen_cashcount", defaults={"name": "Reopen a closed day"})
    ct_pay = CT.objects.get_or_create(app_label="finance", model="payment")[0]
    void, _ = Perm.objects.get_or_create(content_type=ct_pay, codename="void_payment", defaults={"name": "Void receivables"})

    for g in Group.objects.all():
        have = set(g.permissions.values_list("codename", flat=True))
        add = []
        if "dash_kpis" in have: add += [P[c] for c in FIN_WIDGETS]
        if "dash_bus" in have: add.append(P["dash_bus_summary"])
        for a in ("view", "add", "change", "delete"):
            if f"{a}_cashiertransfer" in have: add.append(tr[a])
            if f"{a}_cashier" in have: add.append(cb[a])
            if f"{a}_gradelevel" in have: add += [sec[a], fs[a]]
        if "change_cashiertransfer" in have: add.append(tr["confirm"])
        if "view_balances" in have:
            add += [P[c] for c in REPORTS] + [cc["view"], cc["add"], cb["view"]]
        if "delete_payment" in have: add.append(void)
        if "change_schoolsettings" in have: add += [P["view_audit"], cc["reopen"]]
        if add:
            g.permissions.add(*add)


class Migration(migrations.Migration):
    dependencies = [("core", "0008_phase3_sections_cashboxes"), ("finance", "0006_phase3_cashboxes"),
                    ("students", "0007_phase3_section"), ("contenttypes", "0002_remove_content_type_name"),
                    ("auth", "0012_alter_user_first_name_max_length")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
