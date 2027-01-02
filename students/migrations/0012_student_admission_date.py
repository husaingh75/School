from django.db import migrations, models
from django.db.models import F


def fill(apps, schema_editor):
    """Existing students keep their statements unchanged: admission date = current enrollment date."""
    apps.get_model("students", "Student").objects.filter(admission_date__isnull=True).update(admission_date=F("enrollment_date"))


class Migration(migrations.Migration):
    dependencies = [("students", "0011_phase5_bus_discount")]
    operations = [
        migrations.AddField(model_name="student", name="admission_date",
                            field=models.DateField(blank=True, null=True, verbose_name="Admission date")),
        migrations.RunPython(fill, migrations.RunPython.noop),
    ]
