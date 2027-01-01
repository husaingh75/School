"""Sign-in with per-IP throttling, and the audit log screen."""
from datetime import date

from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render
from django.utils.translation import gettext as _

<<<<<<< HEAD
from . import appearance
from .filters import strs
from .models import AuditLog
from .signals import client_ip


class ThrottledLoginView(auth_views.LoginView):
    """When the lockout is on (Settings): after N failed sign-ins from one address, refuse it for 15 minutes."""
    template_name = "registration/login.html"

    def post(self, request, *a, **kw):
        conf = appearance.get()
        if conf["login_lockout"] and cache.get(f"login_fail:{client_ip(request)}", 0) >= conf["login_max_attempts"]:
=======
from .filters import strs
from .models import AuditLog
from .signals import FAIL_LIMIT, client_ip


class ThrottledLoginView(auth_views.LoginView):
    """After FAIL_LIMIT failed sign-ins from one IP address, refuse further attempts from it for 15 minutes."""
    template_name = "registration/login.html"

    def post(self, request, *a, **kw):
        if cache.get(f"login_fail:{client_ip(request)}", 0) >= FAIL_LIMIT:
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
            form = self.get_form()
            form.is_bound = False
            ctx = self.get_context_data(form=form)
            ctx["blocked"] = _("Too many failed sign-in attempts. Try again in 15 minutes.")
            return self.render_to_response(ctx, status=429)
        return super().post(request, *a, **kw)


ACTIONS = ["create", "update", "delete", "login", "logout", "login_failed", "void", "bulk_update", "bulk_undo", "restore"]


@login_required
@permission_required("core.view_audit", raise_exception=True)
def audit_log(request):
    p = request.GET
    qs = AuditLog.objects.all()
    users = [int(x) for x in p.getlist("user") if x.isdigit()]
    if users:
        qs = qs.filter(user__in=users)
    acts = strs(p, "action")
    if acts:
        qs = qs.filter(action__in=acts)
    models_ = strs(p, "model")
    if models_:
        qs = qs.filter(model__in=models_)
    d1, d2 = p.get("from", ""), p.get("to", "")
    try:
        if d1: qs = qs.filter(at__date__gte=date.fromisoformat(d1))
        if d2: qs = qs.filter(at__date__lte=date.fromisoformat(d2))
    except ValueError:
        pass
    q = p.get("q", "").strip()[:100]
    if q:
        qs = qs.filter(Q(object_repr__icontains=q) | Q(object_id=q) | Q(username__icontains=q) | Q(ip=q))
    qs = qs.order_by("-at", "-id")
    if p.get("export") == "xlsx":
        from .excel import tables_response
        return tables_response("audit_log.xlsx", [(_("Audit log"), [_("Date"), _("User"), _("Action"), _("Record type"), _("Record"), _("Changes"), _("IP address")],
            [[a.at.strftime("%Y-%m-%d %H:%M:%S"), a.username, a.action, a.model, f"{a.object_repr} #{a.object_id}".strip(" #"),
              "; ".join(f"{k}: {v[0] if isinstance(v, list) and len(v) == 2 else ''} → {v[1] if isinstance(v, list) and len(v) == 2 else v}" for k, v in (a.changes or {}).items()),
              a.ip] for a in qs[:20000]])])
    page = Paginator(qs, 100).get_page(p.get("page"))
    for a in page.object_list:
        a.diff = [(k, v[0], v[1], True) if isinstance(v, list) and len(v) == 2 else (k, None, v, False) for k, v in (a.changes or {}).items()]
    keep = p.copy(); keep.pop("page", None)
    return render(request, "core/audit_log.html", {
        "page": page, "rows": page.object_list, "qs_keep": keep.urlencode(), "d1": d1, "d2": d2, "q": q,
        "user_opts": [(u.pk, u.username) for u in User.objects.order_by("username")], "sel_users": users,
        "action_opts": [(a, a) for a in ACTIONS], "sel_actions": acts,
        "model_opts": [(m, m) for m in AuditLog.objects.order_by("model").values_list("model", flat=True).distinct() if m], "sel_models": models_})
