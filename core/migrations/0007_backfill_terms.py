from django.db import migrations


def forwards(apps, schema_editor):
    Year, Term = apps.get_model("core", "AcademicYear"), apps.get_model("core", "AcademicTerm")
    for y in Year.objects.all():
        for n in (1, 2):
            Term.objects.get_or_create(year=y, number=n, defaults={"is_current": False})
    # new "academic term" permissions follow whoever already manages academic years
    CT, Perm, Group = (apps.get_model("contenttypes", "ContentType"), apps.get_model("auth", "Permission"), apps.get_model("auth", "Group"))
    ct, _c = CT.objects.get_or_create(app_label="core", model="academicterm")
    for act in ("add", "change", "delete", "view"):
        new, _c = Perm.objects.get_or_create(content_type=ct, codename=f"{act}_academicterm", defaults={"name": f"Can {act} academic term"})
        old = Perm.objects.filter(content_type__app_label="core", codename=f"{act}_academicyear").first()
        if old:
            for g in Group.objects.filter(permissions=old):
                g.permissions.add(new)
    cur = Year.objects.filter(is_current=True).first() or Year.objects.order_by("-start_date").first()
    if cur:
        Term.objects.filter(year=cur, number=1).update(is_current=True)


class Migration(migrations.Migration):
    dependencies = [("core", "0006_terms_bus_appearance"), ("contenttypes", "0002_remove_content_type_name"), ("auth", "0012_alter_user_first_name_max_length")]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
