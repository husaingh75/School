"""Automatic audit trail: every create / update / delete of the registered models is written to AuditLog
with the user, the IP address and the old -> new value of each changed field."""
import threading
from datetime import date, datetime
from decimal import Decimal

from django.db.models.signals import pre_save, post_save, post_delete

_local = threading.local()
SKIP = {"password", "last_login", "data", "created_at", "history"}


def set_request(request):
    _local.user = getattr(request, "user", None)
<<<<<<< HEAD
    from .signals import client_ip
    _local.ip = client_ip(request)
=======
    _local.ip = (request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip() or request.META.get("REMOTE_ADDR", "")) if request else ""
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39


def current_user():
    u = getattr(_local, "user", None)
    return u if u is not None and getattr(u, "is_authenticated", False) else None


def _plain(v):
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if isinstance(v, (bytes, memoryview)):
        return None
    return v


def snapshot(obj):
    return {f.attname: _plain(getattr(obj, f.attname, None)) for f in obj._meta.concrete_fields if f.attname not in SKIP}


def log(action, obj=None, changes=None, user=None, model=None, object_id="", object_repr=""):
    from .models import AuditLog
    user = user or current_user()
    try:
        rep = object_repr or (str(obj) if obj is not None else "")
    except Exception:
        rep = ""
    AuditLog.objects.create(user=user, username=user.username if user else "system", action=action,
                            model=model or (obj._meta.label if obj is not None else ""),
                            object_id=str(object_id or (obj.pk if obj is not None else "")), object_repr=rep[:200],
                            changes=changes or {}, ip=getattr(_local, "ip", "")[:45])


def _pre(sender, instance, raw=False, **kw):
    if raw or instance.pk is None:
        instance._audit_old = None
        return
    old = sender.objects.filter(pk=instance.pk).first() if hasattr(sender.objects, "filter") else None
    instance._audit_old = snapshot(old) if old else None


def _post(sender, instance, created, raw=False, **kw):
    if raw:
        return
    new = snapshot(instance)
    if created or getattr(instance, "_audit_old", None) is None:
        log("create", instance, {k: [None, v] for k, v in new.items() if v not in (None, "", False)})
    else:
        diff = {k: [instance._audit_old.get(k), v] for k, v in new.items() if instance._audit_old.get(k) != v}
        if diff:
            log("update", instance, diff)


def _delete(sender, instance, **kw):
    log("delete", instance, {k: [v, None] for k, v in snapshot(instance).items() if v not in (None, "", False)})


def register(*models):
    for m in models:
        pre_save.connect(_pre, sender=m, weak=False, dispatch_uid=f"audit_pre_{m._meta.label}")
        post_save.connect(_post, sender=m, weak=False, dispatch_uid=f"audit_post_{m._meta.label}")
        post_delete.connect(_delete, sender=m, weak=False, dispatch_uid=f"audit_del_{m._meta.label}")
