"""Existing installations: create the new custom permissions and give every existing role the access
it effectively had before, so nobody loses a screen after upgrading."""
from django.db import migrations

CORE = ["dash_kpis", "dash_students", "dash_bus", "dash_payments", "dash_expenses", "dash_debtors",
        "view_balances", "manage_backup", "excel_full"]
REPORTS = ["view_report_daily", "view_report_monthly", "view_report_yearly", "view_report_grades",
           "view_report_arrears", "view_report_financial"]
NAMES = {"dash_kpis": "Dashboard: financial summary cards", "dash_students": "Dashboard: total students card",
         "dash_bus": "Dashboard: bus subscribers card", "dash_payments": "Dashboard: latest payments",
         "dash_expenses": "Dashboard: latest expenses", "dash_debtors": "Dashboard: top debtors",
         "view_balances": "View balances screen", "manage_backup": "Backup and restore database",
         "excel_full": "Full Excel export and import"}


def forwards(apps, schema_editor):
    CT, Perm, Group = apps.get_model("contenttypes", "ContentType"), apps.get_model("auth", "Permission"), apps.get_model("auth", "Group")
    ct_core, _ = CT.objects.get_or_create(app_label="core", model="accessright")
    ct_rep, _ = CT.objects.get_or_create(app_label="reports", model="reportaccess")
    perms = {}
    for code in CORE:
        perms[code], _ = Perm.objects.get_or_create(content_type=ct_core, codename=code, defaults={"name": NAMES[code]})
    for code in REPORTS:
        perms[code], _ = Perm.objects.get_or_create(content_type=ct_rep, codename=code, defaults={"name": code.replace("_", " ").capitalize()})
    for g in Group.objects.all():
        have = set(g.permissions.values_list("codename", flat=True))
        add = ["dash_kpis", "dash_students", "dash_bus", "dash_debtors"]
        if "view_payment" in have: add.append("dash_payments")
        if "view_expense" in have: add += ["dash_expenses", "view_balances"]
        if "change_schoolsettings" in have: add += ["manage_backup", "excel_full"]
        if "view_report" in have: add += REPORTS
        g.permissions.add(*[perms[c] for c in add])
    Perm.objects.filter(content_type=ct_rep, codename="view_report").delete()   # replaced by one permission per report


class Migration(migrations.Migration):
    dependencies = [("core", "0004_accessright_paymentmethod_opening_balance"), ("reports", "0002_alter_reportaccess_options"),
                    ("contenttypes", "0002_remove_content_type_name"), ("auth", "0012_alter_user_first_name_max_length")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
