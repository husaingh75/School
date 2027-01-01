from django.contrib import messages
<<<<<<< HEAD
from django.views.decorators.http import require_POST
from .models import UserPreference
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm, SetPasswordForm
from django.contrib.auth.models import User, Group, Permission
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.utils.translation import gettext as _

from . import backup, permissions
from .forms import (ProfileForm, GeneralForm, AppearanceForm, TermForm, YearForm, GradeForm, MethodForm, CategoryForm, UserForm,
                    ExpenseItemForm, CashierForm, SectionForm, FeeScheduleForm, CashboxForm, CashControlForm, RoleAccessForm, RevenueLinkForm)
from .models import (SchoolSettings, AcademicYear, AcademicTerm, GradeLevel, PaymentMethod, FeeCategory, ExpenseItem, Cashier,
                     Section, FeeSchedule, Cashbox, UserAccess)


<<<<<<< HEAD
WIDTHS = {"third": "col-12 col-lg-4", "half": "col-12 col-lg-6", "full": "col-12"}


@login_required
@require_POST
def dashboard_layout(request):
    """Save (or reset) this user's widget order, visibility and width."""
    from . import dashboard as D
    keys = [k for k, *_rest in D.allowed(request.user)]
    rows = []
    if "reset" not in request.POST:
        for k in request.POST.getlist("k"):
            if k in keys:
                w = request.POST.get("w_" + k, "")
                rows.append({"k": k, "w": w if w in WIDTHS else "", "on": ("on_" + k) in request.POST})
    UserPreference.objects.update_or_create(user=request.user, defaults={"dash_layout": rows})
    return redirect("dashboard")


=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
@login_required
def dashboard(request):
    """Shell page: filter bar + one placeholder per widget the user may see; widgets load from dashboard_widget()."""
    from . import dashboard as D, scope
    F = D.DashFilters(request)
<<<<<<< HEAD
    allowed = {k: {"key": k, "title": _(t), "size": size, "group": g, "w": "", "on": True}
               for k, _p, t, size, g in D.allowed(request.user)}
    # saved order first; widgets added since the last save follow. Only permitted keys are ever shown.
    pref = UserPreference.objects.filter(user=request.user).first()
    layout = []
    for row in (pref.dash_layout if pref else []):
        w = allowed.pop(row.get("k"), None)
        if w:
            w["w"], w["on"] = row.get("w", ""), row.get("on", True)
            w["size"] = WIDTHS.get(w["w"], w["size"])
            layout.append(w)
    layout += allowed.values()
    return render(request, "core/dashboard.html", {
        "layout": layout, "widgets": [w for w in layout if w["on"]], "F": F, "periods": [("today", _("Today")), ("week", _("Week")), ("month", _("Month")), ("year", _("Year"))],
=======
    widgets = [{"key": k, "title": _(t), "size": size, "group": g} for k, _p, t, size, g in D.allowed(request.user)]
    return render(request, "core/dashboard.html", {
        "widgets": widgets, "F": F, "periods": [("today", _("Today")), ("week", _("Week")), ("month", _("Month")), ("year", _("Year"))],
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
        "years": AcademicYear.objects.all(), "terms": AcademicTerm.objects.filter(year=F.year_obj) if F.year_obj else AcademicTerm.objects.none(),
        "sections": scope.sections_for(request.user), "grades": GradeLevel.objects.all()})


@login_required
def dashboard_widget(request, key):
    """JSON for one widget. 403 when the user lacks that widget's permission; cached 60 s per user + filters (?nocache=1 skips)."""
    from django.http import JsonResponse
    from . import dashboard as D
    if key not in D.WIDGET_KEYS:
        raise Http404
    data = D.compute(request, key, use_cache=request.GET.get("nocache") != "1")
    if data is None:
        raise PermissionDenied
    return JsonResponse(data)


def custom_font(request, pk):
    """Serve an uploaded font (no sign-in needed: the sign-in page uses the system font too)."""
    from django.http import HttpResponse
    from .models import CustomFont
    f = get_object_or_404(CustomFont, pk=pk, is_active=True)
    r = HttpResponse(bytes(f.data), content_type=f.content_type)
    r["Cache-Control"] = "public, max-age=86400"
    r["X-Content-Type-Options"] = "nosniff"
    return r


<<<<<<< HEAD
def site_icon(request):
    """Serve the uploaded favicon (no sign-in needed: the sign-in page shows it too)."""
    from django.http import HttpResponse
    from .models import SiteIcon
    icon = get_object_or_404(SiteIcon, pk=1)
    r = HttpResponse(bytes(icon.data), content_type=icon.content_type)
    r["Cache-Control"] = "public, max-age=86400"     # the page links it with a version, so a new one shows at once
    r["X-Content-Type-Options"] = "nosniff"
    return r


=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
@login_required
def set_theme(request):
    from django.http import JsonResponse
    from .models import UserPreference
    theme = "dark" if request.POST.get("theme") == "dark" else "light"
    UserPreference.objects.update_or_create(user=request.user, defaults={"theme": theme})
    r = JsonResponse({"theme": theme}); r.set_cookie("theme", theme, max_age=31536000)
    return r


# ---- Settings: one page, one tab per list ----------------------------------
LIST_TABS = {
    "years":      (AcademicYear, YearForm),
    "grades":     (GradeLevel, GradeForm),
    "methods":    (PaymentMethod, MethodForm),
    "categories": (FeeCategory, CategoryForm),
    "expense_items": (ExpenseItem, ExpenseItemForm),
    "cashiers":   (Cashier, CashierForm),
    "terms":      (AcademicTerm, TermForm),
    "sections":   (Section, SectionForm),
    "fee_schedules": (FeeSchedule, FeeScheduleForm),
    "cashboxes":  (Cashbox, CashboxForm),
}
TAB_ORDER = ["general", "appearance", "cash_control", "required_fields", "years", "terms", "sections", "grades", "fee_schedules", "methods", "categories",
             "expense_items", "revenue_links", "cashiers", "cashboxes", "users"]
FORM_TABS = ("general", "appearance", "cash_control", "required_fields")


@login_required
def settings_view(request, tab="general"):
    if tab not in TAB_ORDER:
        raise Http404
    if not permissions.tab_allowed(request.user, tab):
        raise PermissionDenied
    pk = request.GET.get("edit")
    if tab == "revenue_links":
        return revenue_links(request)
    need = "change" if (pk or tab in FORM_TABS) else "add"
    if request.method == "POST" and not permissions.tab_allowed(request.user, tab, need):
        raise PermissionDenied
    ctx = {"tab": tab, "tabs": permissions.allowed_tabs(request.user),
           "can_add": permissions.tab_allowed(request.user, tab, "add") or tab in FORM_TABS,
           "can_change": permissions.tab_allowed(request.user, tab, "change"),
           "can_delete": permissions.tab_allowed(request.user, tab, "delete")}
    if tab == "general":
        form = GeneralForm(request.POST or None, instance=SchoolSettings.load())
        if request.method == "POST" and form.is_valid():
            form.save(); messages.success(request, _("Saved.")); return redirect("settings", tab=tab)
    elif tab == "appearance":
        from . import appearance
        from .forms import FontUploadForm
        from .models import CustomFont
        act = request.POST.get("action", "")
<<<<<<< HEAD
        from .forms import IconUploadForm
        from .models import SiteIcon
        if act == "icon_upload":
            iform = IconUploadForm(request.POST, request.FILES)
            if iform.is_valid():
                SiteIcon.objects.update_or_create(pk=1, defaults={"content_type": iform.content_type,
                                                                  "data": iform.cleaned_data["file"].read()})
                messages.success(request, _("Saved."))
            else:
                for errs in iform.errors.values():
                    for e in errs:
                        messages.error(request, e)
            return redirect("settings", tab=tab)
        if act == "icon_delete":
            SiteIcon.objects.filter(pk=1).delete()
            messages.success(request, _("Deleted."))
            return redirect("settings", tab=tab)
        ctx["icon_form"] = IconUploadForm()
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
        if act == "font_upload":
            fform = FontUploadForm(request.POST, request.FILES)
            if fform.is_valid():
                f = fform.cleaned_data["file"]
                CustomFont.objects.create(name=fform.cleaned_data["name"].strip(), filename=f.name[:120], fmt=fform.kind[0],
                                          content_type=fform.kind[1], size=f.size, data=f.read(), uploaded_by=request.user)
                appearance.invalidate()
                messages.success(request, _("Font added. Choose it below as the system or reports font."))
                return redirect("settings", tab=tab)
            for errs in fform.errors.values():
                for e in errs:
                    messages.error(request, e)
            return redirect("settings", tab=tab)
        if act == "font_delete":
            CustomFont.objects.filter(pk=request.POST.get("font") or 0).delete()
            appearance.invalidate()
            messages.success(request, _("Deleted."))
            return redirect("settings", tab=tab)
        ctx["fonts"] = CustomFont.objects.defer("data")
        ctx["font_form"] = FontUploadForm()
        form = AppearanceForm(request.POST or None, instance=SchoolSettings.load())
        if request.method == "POST" and form.is_valid():
            form.save(); messages.success(request, _("Saved.")); return redirect("settings", tab=tab)
        ctx["report_rules"] = form.rule_rows()
    elif tab == "cash_control":
        form = CashControlForm(request.POST or None, instance=SchoolSettings.load())
        if request.method == "POST" and form.is_valid():
            form.save(); messages.success(request, _("Saved.")); return redirect("settings", tab=tab)
    elif tab == "required_fields":
        from . import required
        form = None
        if request.method == "POST":
            required.save({k: request.POST.getlist(k) for k in required.FORMS})
            sec = Section.objects.filter(pk=request.POST.get("default_section") or 0, is_active=True).first()
            if sec and not sec.is_default:
                sec.is_default = True
                sec.save()
            messages.success(request, _("Saved.")); return redirect("settings", tab=tab)
        ctx.update(req_student=required.rows("student"), req_receipt=required.rows("receipt"),
                   sections=Section.objects.filter(is_active=True), default_section=Section.default())
    elif tab == "users":
        inst = get_object_or_404(User, pk=pk) if pk else None
        form = UserForm(request.POST or None, instance=inst)
        if inst and inst.is_superuser and not request.user.is_superuser:
            raise PermissionDenied
        ctx["items"] = User.objects.prefetch_related("groups").select_related("access").order_by("username")
        if request.method == "POST" and form.is_valid():
            u = form.save()
            from . import scope
            scope.clear(u)
            messages.success(request, _("Saved.")); return redirect("settings", tab=tab)
    else:
        model, form_cls = LIST_TABS[tab]
        inst = get_object_or_404(model, pk=pk) if pk else None
        form = form_cls(request.POST or None, instance=inst)
        ctx["items"] = model.objects.all()
        if tab == "cashboxes":
            from finance.services import cashbox_balances
            ctx["items"] = [dict(o=r["box"], balance=r["balance"]) for r in cashbox_balances(list(Cashbox.objects.prefetch_related("users").select_related("section")))]
        elif tab == "fee_schedules":
            ctx["items"] = FeeSchedule.objects.select_related("section", "grade")
        if request.method == "POST" and form.is_valid():
            form.save(); messages.success(request, _("Saved.")); return redirect("settings", tab=tab)
    ctx["form"] = form
    ctx["editing"] = bool(pk)
    ctx["show_form"] = (ctx["can_change"] if (pk or tab in FORM_TABS) else ctx["can_add"])
    return render(request, "core/settings.html", ctx)


def _default_revenue(e):
    if e.item_id:
        return e.item.default_revenue_item()
    return e.category.linked_revenue.order_by("id").first()


def revenue_links(request):
    """Settings → Revenue links: expense category / item ↔ revenue items, plus the bulk 'assign to existing expenses' tool."""
    from django.db import transaction
    from finance.models import Expense
    from . import audit
    u = request.user
    can_change = permissions.tab_allowed(u, "revenue_links", "change")
    revenue = list(FeeCategory.objects.exclude(kind=FeeCategory.Kind.EXPENSE).order_by("id"))
    cats = list(FeeCategory.objects.filter(kind=FeeCategory.Kind.EXPENSE).prefetch_related("linked_revenue", "items__revenue_items"))
    action = request.POST.get("action")
    if request.method == "POST" and not can_change:
        raise PermissionDenied
    if action == "links":
        valid = {r.pk for r in revenue}
        for c in cats:
            c.linked_revenue.set([int(x) for x in request.POST.getlist(f"cat_{c.pk}") if x.isdigit() and int(x) in valid])
            for it in c.items.all():
                it.revenue_items.set([int(x) for x in request.POST.getlist(f"item_{it.pk}") if x.isdigit() and int(x) in valid])
        audit.log("update", None, {"links": "revenue links saved"}, model="core.RevenueLinks", object_repr=_("Revenue links"))
        messages.success(request, _("Saved."))
        return redirect("settings", tab="revenue_links")
    bulk = RevenueLinkForm(request.POST if action in ("preview", "apply") else None)
    preview = None
    if action in ("preview", "apply") and bulk.is_valid():
        c = bulk.cleaned_data
        qs = Expense.objects.for_user(u).select_related("item", "category", "revenue_item")
        if c["date_from"]: qs = qs.filter(date__gte=c["date_from"])
        if c["date_to"]: qs = qs.filter(date__lte=c["date_to"])
        if c["categories"]: qs = qs.filter(category__in=c["categories"])
        if c["items"]: qs = qs.filter(item__in=c["items"])
        if c["only_unlinked"]: qs = qs.filter(revenue_item__isnull=True)
        changes = []
        for e in qs.order_by("date", "id"):
            new = None if c["mode"] == "clear" else (c["revenue_item"] if c["mode"] == "fixed" else _default_revenue(e))
            if (new.pk if new else None) != e.revenue_item_id:
                changes.append((e, new))
        if action == "apply":
            with transaction.atomic():
                for e, new in changes:
                    e.revenue_item = new
                    e.save(update_fields=["revenue_item"])
            messages.success(request, _("%(n)s expenses updated.") % {"n": len(changes)})
            return redirect("settings", tab="revenue_links")
        preview = {"count": len(changes), "rows": changes[:50], "total": sum((e.amount for e, _n in changes), 0)}
    ctx = {"tab": "revenue_links", "tabs": permissions.allowed_tabs(u), "can_change": can_change, "revenue": revenue,
           "rows": [{"cat": c, "sel": {r.pk for r in c.linked_revenue.all()},
                     "items": [{"item": i, "sel": {r.pk for r in i.revenue_items.all()}} for i in c.items.all()]} for c in cats],
           "bulk": bulk, "preview": preview}
    return render(request, "core/revenue_links.html", ctx)


@login_required
def settings_delete(request, tab, pk):
    if tab not in TAB_ORDER or tab in FORM_TABS or tab == "revenue_links" or not permissions.tab_allowed(request.user, tab, "delete"):
        raise PermissionDenied
    if request.method == "POST":
        model = User if tab == "users" else LIST_TABS[tab][0]
        obj = get_object_or_404(model, pk=pk)
        if getattr(obj, "system_code", ""):
            messages.error(request, _("System categories cannot be deleted."))
        elif tab == "users" and obj == request.user:
            messages.error(request, _("You cannot delete your own account."))
        elif tab == "users" and obj.is_superuser and not request.user.is_superuser:
            raise PermissionDenied
        elif tab == "sections" and (obj.students.exists() or Section.objects.count() == 1):
            messages.error(request, _("This item is in use and cannot be deleted. Deactivate it instead."))
        else:
            try:
                obj.delete(); messages.success(request, _("Deleted."))
            except Exception:  # ProtectedError: record is in use
                messages.error(request, _("This item is in use and cannot be deleted. Deactivate it instead."))
    return redirect("settings", tab=tab)


# ---- Roles / permissions matrix + admin password reset -----------------------
def _style_form(form):
    for f in form.fields.values():
        f.widget.attrs["class"] = "form-control"
    return form


@login_required
@permission_required("auth.view_group", raise_exception=True)
def roles_view(request):
    can_pw = request.user.has_perm("auth.change_user")
    pw_form, target = None, None
    if can_pw:
        target = User.objects.filter(pk=request.POST.get("user") or request.GET.get("user") or 0).first()
        pw_form = _style_form(SetPasswordForm(target, request.POST or None)) if target else None
    if request.method == "POST" and request.POST.get("action") == "password":
        if not can_pw:
            raise PermissionDenied
        if target and target.is_superuser and not request.user.is_superuser:
            messages.error(request, _("Only an administrator can change an administrator's password."))
        elif target and pw_form.is_valid():
            pw_form.save()
            if target == request.user:
                update_session_auth_hash(request, target)
            messages.success(request, _("Password changed for %(u)s.") % {"u": target.username})
            return redirect("roles")
        elif not target:
            messages.error(request, _("Choose a user."))
    return render(request, "core/roles.html", {
        "groups": Group.objects.prefetch_related("permissions", "user_set").order_by("name"),
        "can_pw": can_pw, "pw_form": pw_form, "target": target, "users": User.objects.order_by("username")})


@login_required
def role_form(request, pk=None):
    need = "auth.change_group" if pk else "auth.add_group"
    if not request.user.has_perm(need):
        raise PermissionDenied
    group = get_object_or_404(Group, pk=pk) if pk else None
    aform = RoleAccessForm(request.POST or None, group=group)
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        clash = Group.objects.filter(name__iexact=name).exclude(pk=group.pk if group else None).exists()
        if not name:
            messages.error(request, _("Role name is required."))
        elif clash:
            messages.error(request, _("A role with this name already exists."))
        elif not aform.is_valid():
            messages.error(request, _("Check the section settings."))
        else:
            if not group:
                group = Group.objects.create(name=name)
            else:
                group.name = name; group.save()
            permissions.set_perms(group, request.POST.getlist("perms"), "permissions")
            aform.save(group)
            messages.success(request, _("Saved."))
            return redirect("roles")
    sel = permissions.selected_codes(group.permissions.all()) if group else set()
    if request.method == "POST":
        sel = set(request.POST.getlist("perms"))
    return render(request, "core/role_form.html", {"group": group, "matrix": permissions.build_matrix(sel), "aform": aform,
                                                   "name": request.POST.get("name", group.name if group else ""),
                                                   "actions": permissions.ACTIONS})


@login_required
@permission_required("auth.delete_group", raise_exception=True)
def role_delete(request, pk):
    if request.method == "POST":
        g = get_object_or_404(Group, pk=pk)
        g.delete(); messages.success(request, _("Deleted."))
    return redirect("roles")


@login_required
@permission_required("auth.change_user", raise_exception=True)
def user_permissions(request, pk):
    target = get_object_or_404(User, pk=pk)
    if target.is_superuser and not request.user.is_superuser:
        raise PermissionDenied
    if request.method == "POST":
        codes = [c for c in request.POST.getlist("perms") if c not in permissions.DASH_CODES]
        permissions.set_perms(target, codes, "user_permissions")
        permissions.set_widget_overrides(target, {c: request.POST.get(f"w_{c}", "") for c in permissions.DASH_CODES})
        messages.success(request, _("Saved."))
        return redirect("settings", tab="users")
    direct = permissions.selected_codes(target.user_permissions.all())
    inherited = permissions.selected_codes(Permission.objects.filter(group__user=target))
    ov = permissions.widget_overrides(target)
    widgets = [{"label": _(label), "code": cells["view"], "value": ov[cells["view"]], "role": cells["view"] in inherited}
               for label, cells in permissions.MATRIX[0][1]]
    matrix = [sec for sec in permissions.build_matrix(direct, inherited)][1:]
    return render(request, "core/user_permissions.html", {
        "target": target, "matrix": matrix, "actions": permissions.ACTIONS, "widgets": widgets})


# ---- Own profile + own password ---------------------------------------------
@login_required
def profile(request):
    pform = _style_form(PasswordChangeForm(request.user, request.POST if request.POST.get("action") == "password" else None))
    iform = _style_form(ProfileForm(request.POST if request.POST.get("action") == "info" else None, instance=request.user))
    if request.method == "POST":
        if request.POST.get("action") == "password" and pform.is_valid():
            user = pform.save()
            update_session_auth_hash(request, user)       # stay signed in
            UserAccess.objects.filter(user=user).update(must_change_password=False)
            messages.success(request, _("Your password was changed."))
            return redirect("profile")
        if request.POST.get("action") == "info" and iform.is_valid():
            iform.save(); messages.success(request, _("Saved.")); return redirect("profile")
        if request.POST.get("action") == "theme":
            from . import themes
            from .models import UserPreference
            pref, _c = UserPreference.objects.get_or_create(user=request.user)
            palette = request.POST.get("palette", "navy")
            if palette not in themes.PRESETS and palette != "custom":
                palette = "navy"
            pref.palette = palette
            if palette == "custom":
                cols = [request.POST.get(k, "") for k in ("side_bg", "side_text", "accent")]
                if not all(themes.valid(c) for c in cols):
                    messages.error(request, _("Choose valid colours."))
                    return redirect("profile")
                pref.side_bg, pref.side_text, pref.accent = cols
            pref.save()
            messages.success(request, _("Saved.")); return redirect("profile")
    must = UserAccess.objects.filter(user=request.user, must_change_password=True).exists()
    from . import themes
    pref = getattr(request.user, "pref", None) if hasattr(request.user, "pref") else None
    bg, tx, ac = themes.colours(pref)
    return render(request, "core/profile.html", {"pform": pform, "iform": iform, "must_change": must,
                                                 "presets": [(k, v[0], v[1], v[2], v[3]) for k, v in themes.PRESETS.items()],
                                                 "palette": pref.palette if pref else "navy", "cur": {"bg": bg, "tx": tx, "ac": ac}})


# ---- Backup & restore -------------------------------------------------------
@login_required
@permission_required("core.manage_backup", raise_exception=True)
def backup_view(request):
    if request.method == "POST":
        action = request.POST.get("action")
        if not backup.is_sqlite():
            messages.error(request, _("Use pg_dump / mysqldump for this database engine."))
        elif action == "download":
            path = backup.make_backup()
            return FileResponse(open(path, "rb"), as_attachment=True, filename=path.name)
        elif action == "restore" and request.FILES.get("file"):
            try:
                backup.restore_backup(request.FILES["file"])
                messages.success(request, _("Database restored successfully. Please sign in again."))
                return redirect("login")
            except ValueError as e:
                messages.error(request, str(e))
        return redirect("backup")
    saved = sorted(backup.settings.BACKUP_DIR.glob("*.sqlite3"), reverse=True)[:10] if backup.settings.BACKUP_DIR.exists() else []
    return render(request, "core/backup.html", {"saved": saved, "sqlite": backup.is_sqlite()})
