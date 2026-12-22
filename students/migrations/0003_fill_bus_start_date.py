from django.db import migrations
from django.db.models import F


def fill(apps, schema_editor):
    """Existing bus students: start date = enrollment date."""
    Student = apps.get_model("students", "Student")
    Student.objects.filter(bus_enabled=True, bus_start_date__isnull=True).update(bus_start_date=F("enrollment_date"))


class Migration(migrations.Migration):
    dependencies = [("students", "0002_student_bus_start_date")]
    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
