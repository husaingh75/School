"""Signal wiring: automatic cashboxes for new cashiers / non-cash methods, audit trail, login history."""
<<<<<<< HEAD
from django.conf import settings
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.core.cache import cache
from django.db.models.signals import post_save

<<<<<<< HEAD
from . import appearance, audit

FAIL_WINDOW = 15 * 60     # length of a lockout; on/off and the number of tries are in Settings


def client_ip(request):
    """The visitor's address. X-Forwarded-For is only believed behind a declared proxy (its last entry is the one
    the proxy added)."""
    if request is None:
        return ""
    if settings.TRUST_PROXY:
        last = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[-1].strip()
        if last:
            return last
    return request.META.get("REMOTE_ADDR", "")
=======
from . import audit

FAIL_LIMIT, FAIL_WINDOW = 5, 15 * 60     # failed sign-ins per IP before a 15 minute block


def client_ip(request):
    if request is None:
        return ""
    return request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip() or request.META.get("REMOTE_ADDR", "")
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39


def _cashier_box(sender, instance, created, raw=False, **kw):
    if raw:
        return
    from .models import Cashbox
    box = Cashbox.objects.filter(cashier=instance).first()
    if box is None and created:
        box = Cashbox.objects.create(name=instance.name, kind=Cashbox.Kind.TILL, cashier=instance,
                                     opening_balance=instance.opening_balance, is_active=instance.is_active)
    if box is not None and instance.user_id:
        box.users.add(instance.user_id)


def _method_box(sender, instance, created, raw=False, **kw):
    if raw or instance.is_cash:
        return
    from .models import Cashbox
    if not Cashbox.objects.filter(method=instance).exists():
        label = f"{instance.name} {instance.name_en}".lower()
        kind = Cashbox.Kind.WALLET if ("wallet" in label or "محفظة" in label) else Cashbox.Kind.BANK
        Cashbox.objects.create(name=instance.name, name_en=instance.name_en, kind=kind, method=instance,
                               opening_balance=instance.opening_balance, is_active=instance.is_active)


def _logged_in(sender, request, user, **kw):
    cache.delete(f"login_fail:{client_ip(request)}")
    audit.set_request(request)
    audit.log("login", user, user=user, model="auth.User", object_repr=user.username)


def _logged_out(sender, request, user, **kw):
    if user is not None:
        audit.log("logout", user, user=user, model="auth.User", object_repr=user.username)


def _failed(sender, credentials, request=None, **kw):
<<<<<<< HEAD
    if appearance.get()["login_lockout"]:
        key = f"login_fail:{client_ip(request)}"
        cache.set(key, cache.get(key, 0) + 1, FAIL_WINDOW)
=======
    ip = client_ip(request)
    key = f"login_fail:{ip}"
    cache.set(key, cache.get(key, 0) + 1, FAIL_WINDOW)
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    audit.set_request(request)
    audit.log("login_failed", None, model="auth.User", object_repr=str(credentials.get("username", ""))[:150])


def connect():
    from django.contrib.auth.models import User, Group
    from .models import (Cashier, PaymentMethod, Cashbox, SchoolSettings, Section, GradeLevel, FeeCategory, ExpenseItem,
                         AcademicYear, AcademicTerm, FeeSchedule, UserAccess, RoleAccess)
    from students.models import Student
    from finance.models import (Payment, Expense, StudentCharge, CashboxTransfer, CashCount, Advance, AdvanceSettlement,
                                ReceiptBook, CashierTransfer)
    post_save.connect(_cashier_box, sender=Cashier, weak=False, dispatch_uid="cashier_box")
    post_save.connect(_method_box, sender=PaymentMethod, weak=False, dispatch_uid="method_box")
    post_save.connect(lambda **kw: __import__("core.appearance", fromlist=["invalidate"]).invalidate(), sender=SchoolSettings,
                      weak=False, dispatch_uid="settings_invalidate")
    audit.register(Payment, Expense, StudentCharge, CashboxTransfer, CashCount, Advance, AdvanceSettlement, ReceiptBook,
                   CashierTransfer, Student, Cashbox, Cashier, PaymentMethod, SchoolSettings, Section, GradeLevel, FeeCategory,
                   ExpenseItem, AcademicYear, AcademicTerm, FeeSchedule, UserAccess, RoleAccess, User, Group)
    user_logged_in.connect(_logged_in, weak=False, dispatch_uid="audit_login")
    user_logged_out.connect(_logged_out, weak=False, dispatch_uid="audit_logout")
    user_login_failed.connect(_failed, weak=False, dispatch_uid="audit_login_failed")
