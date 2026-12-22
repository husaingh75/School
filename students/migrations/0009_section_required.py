import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("students", "0008_backfill_section")]
    operations = [migrations.AlterField(
        model_name="student", name="section",
        field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="students", to="core.section", verbose_name="Section"))]
