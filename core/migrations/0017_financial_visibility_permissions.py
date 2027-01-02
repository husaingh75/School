from django.db import migrations


CORE_PERMISSIONS = {
    "view_financial_results": "View financial results (income, expenses and net result)",
    "view_cashbox_balances": "View all cashbox balances",
    "view_own_cashbox_balances": "View assigned cashbox balances only",
}


def grant_legacy_visibility(apps, schema_editor):
    ContentType = apps.get_model("contenttypes", "ContentType")
    Permission = apps.get_model("auth", "Permission")
    Group = apps.get_model("auth", "Group")
    User = apps.get_model("auth", "User")
    ct, _ = ContentType.objects.get_or_create(app_label="core", model="accessright")
    created = {}
    for code, name in CORE_PERMISSIONS.items():
        created[code], _ = Permission.objects.get_or_create(
            content_type=ct, codename=code, defaults={"name": name})

    for group in Group.objects.all():
        codes = set(group.permissions.values_list("codename", flat=True))
        grant = []
        if "view_report_financial" in codes:
            grant.append(created["view_financial_results"])
        if {"view_balances", "view_report_cashboxes", "dash_cashboxes"} & codes:
            grant.append(created["view_cashbox_balances"])
        if grant:
            group.permissions.add(*grant)

    for user in User.objects.all():
        codes = set(user.user_permissions.values_list("codename", flat=True))
        grant = []
        if "view_report_financial" in codes:
            grant.append(created["view_financial_results"])
        if {"view_balances", "view_report_cashboxes", "dash_cashboxes"} & codes:
            grant.append(created["view_cashbox_balances"])
        if grant:
            user.user_permissions.add(*grant)


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0016_cashbox_account_expenseitem_account_and_more"),
        ("finance", "0009_alter_account_options_alter_invoice_options_and_more"),
        ("reports", "0004_alter_reportaccess_options"),
        ("contenttypes", "0002_remove_content_type_name"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [migrations.RunPython(grant_legacy_visibility, migrations.RunPython.noop)]
