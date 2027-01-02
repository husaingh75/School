"""Every existing student belongs to the default (Arabic) section."""
from django.db import migrations


def forwards(apps, schema_editor):
    Section, Student = apps.get_model("core", "Section"), apps.get_model("students", "Student")
    sec = Section.objects.filter(is_default=True).first() or Section.objects.order_by("sort_order", "id").first()
    Student.objects.filter(section__isnull=True).update(section=sec)


class Migration(migrations.Migration):
    dependencies = [("students", "0007_phase3_section"), ("core", "0009_phase3_backfill")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
