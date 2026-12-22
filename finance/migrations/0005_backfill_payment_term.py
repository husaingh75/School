from django.db import migrations


def forwards(apps, schema_editor):
    """Existing receivables belong to the term of their student (Term 1 by the student backfill)."""
    Payment = apps.get_model("finance", "Payment")
    for p in Payment.objects.filter(term__isnull=True).select_related("student"):
        if p.student.term_id:
            p.term_id = p.student.term_id; p.save(update_fields=["term"])


class Migration(migrations.Migration):
    dependencies = [("finance", "0004_terms_bus_appearance"), ("students", "0006_backfill_term1")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
