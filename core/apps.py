from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "core"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from django.db.models.signals import post_save
        from django.utils import formats
        from . import appearance
        from .models import AcademicYear, AcademicTerm

        def make_terms(sender, instance, created, **kw):      # every new year gets Term 1 and Term 2
            if created and not kw.get("raw"):
                for n in (1, 2):
                    AcademicTerm.objects.get_or_create(year=instance, number=n, defaults={"is_current": n == 1 and instance.is_current})
        post_save.connect(make_terms, sender=AcademicYear, weak=False)

        orig = formats.get_format

        def get_format(format_type, lang=None, use_l10n=None):   # system-wide configurable date format
            if format_type in ("DATE_FORMAT", "SHORT_DATE_FORMAT"):
                return appearance.get()["date"]
            if format_type in ("DATETIME_FORMAT", "SHORT_DATETIME_FORMAT"):
                return appearance.get()["date"] + " H:i"
            return orig(format_type, lang, use_l10n)
        formats.get_format = get_format

        from . import signals
        signals.connect()
