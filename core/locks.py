"""Locks: a closed cash day (per cashbox) and the global locked period (Settings -> Cash control).
`check(user, day, boxes)` returns an error message or None; views call it before creating, editing or deleting
anything dated `day` that moves money in one of `boxes`."""
from django.utils.translation import gettext as _

from . import appearance


def period_locked(user, day):
    lock = appearance.get().get("lock_before")
    if lock and day and day <= lock:
        return not (user is not None and user.has_perm("core.edit_locked_period"))
    return False


def closed_box(day, boxes):
    from finance.models import CashCount
    ids = [b.pk if hasattr(b, "pk") else b for b in boxes if b]
    if not ids or not day:
        return None
    c = (CashCount.objects.filter(cashbox_id__in=ids, status=CashCount.Status.CLOSED, date__gte=day)
         .select_related("cashbox").order_by("-date").first())
    return c


def check(user, day, boxes=()):
    if period_locked(user, day):
        return _("Entries on or before %(d)s are locked (Settings → Cash control).") % {"d": appearance.get()["lock_before"]}
    c = closed_box(day, boxes)
    if c:
        return _("Cashbox %(b)s is closed up to %(d)s. Reopen that day first.") % {"b": c.cashbox, "d": c.date}
    return None
