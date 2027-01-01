from django.db import migrations


def mark_cash(apps, schema_editor):
    """Existing databases: flag the method(s) named Cash / نقدي as cash."""
    PM = apps.get_model("core", "PaymentMethod")
    for m in PM.objects.all():
        if m.name_en.strip().lower() == "cash" or m.name.strip() == "نقدي":
            m.is_cash = True
            m.save(update_fields=["is_cash"])


class Migration(migrations.Migration):
    dependencies = [("core", "0002_paymentmethod_is_cash_cashier_expenseitem")]
    operations = [migrations.RunPython(mark_cash, migrations.RunPython.noop)]
