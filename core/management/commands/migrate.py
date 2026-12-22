"""`migrate` with a safety net: if the database was used with another build of the system and its migration
history does not match this version, it is rebuilt safely first (see core/upgrade_repair.py), then migrated."""
from django.core.management.base import CommandError
from django.core.management.commands.migrate import Command as DjangoMigrate

from core import upgrade_repair


class Command(DjangoMigrate):
    def handle(self, *args, **options):
        alias = options.get("database") or "default"
        upgrade_repair.quarantine_stray_migrations(self.stdout)
        problems = upgrade_repair.diagnose(alias)
        if problems:
            w = self.stdout.write
            w(self.style.WARNING("The database history does not match this version / سجل قاعدة البيانات لا يطابق هذه النسخة:"))
            for p in problems:
                w(f"  - {p}")
            w("Repairing automatically (a backup is kept first) / جاري الإصلاح تلقائياً مع حفظ نسخة احتياطية أولاً...")
            try:
                backup = upgrade_repair.repair(self.stdout, alias)
            except upgrade_repair.RepairError as e:
                raise CommandError(f"Automatic repair failed, nothing was changed: {e}")
            w(self.style.SUCCESS(f"Database rebuilt. Backup: {backup}"))
        return super().handle(*args, **options)
