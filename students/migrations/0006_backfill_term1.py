from django.db import migrations


def forwards(apps, schema_editor):
    """Every existing student is enrolled in Term 1 of their academic year (or of the active year)."""
    Year, Term, Student = apps.get_model("core", "AcademicYear"), apps.get_model("core", "AcademicTerm"), apps.get_model("students", "Student")
    cur = Year.objects.filter(is_current=True).first() or Year.objects.order_by("-start_date").first()
    for s in Student.objects.filter(term__isnull=True):
        y = s.academic_year or cur
        t = Term.objects.filter(year=y, number=1).first() if y else None
        if t:
            s.term = t; s.save(update_fields=["term"])


class Migration(migrations.Migration):
    dependencies = [("students", "0005_terms_bus_appearance"), ("core", "0007_backfill_terms")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
