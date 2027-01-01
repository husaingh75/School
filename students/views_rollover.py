"""Term rollover wizard: choose source / target term, transfer mode and filters -> preview -> confirm -> run.
History with undo. Permission: 'Term rollover' (core.rollover_students) + add students."""
from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from core import scope
from core.models import AcademicTerm, GradeLevel
from . import rollover as R
from .models import Rollover, Student


def _allowed(user):
    if not (user.has_perm("core.rollover_students") and user.has_perm("students.add_student")):
        raise PermissionDenied


def _terms():
    return list(AcademicTerm.objects.select_related("year").order_by("year__start_date", "number"))


def _pick(params, key):
    v = (params.get(key) or "").strip()
    return AcademicTerm.objects.select_related("year").filter(pk=int(v)).first() if v.isdigit() else None


def _default_target(source, terms):
    """The term right after the source term (next number in the year, else the first term of the next year)."""
    if source is None:
        return None
    after = [t for t in terms if (t.year.start_date, t.number) > (source.year.start_date, source.number)]
    return after[0] if after else None


@login_required
def rollover_wizard(request):
    _allowed(request.user)
    p = request.POST if request.method == "POST" else request.GET
    terms = _terms()
    source = _pick(p, "source") or AcademicTerm.current()
    target = _pick(p, "target") or (None if p.get("target") else _default_target(source, terms))
    mode = p.get("mode") or "fees"
    try:
        start = date.fromisoformat(p.get("start") or "")
    except ValueError:
        start = date.today()
    statuses = p.getlist("status") if hasattr(p, "getlist") and "status" in p else [Student.Status.ACTIVE]
    params = QueryDict(mutable=True)
    for k in ("grade", "section", "bus_number", "ids"):
        params.setlist(k, p.getlist(k) if hasattr(p, "getlist") else [])
    params.setlist("status", statuses)
    params["bus"] = p.get("bus", "")
    ctx = {"terms": terms, "source": source, "target": target, "mode": mode, "start": start, "modes": R.MODES,
           "grades": GradeLevel.objects.all(), "sections": scope.sections_for(request.user), "statuses": Student.Status.choices,
           "bus_numbers": [(n, n) for n in sorted(set(Student.objects.for_user(request.user).exclude(bus_number="")
                                                      .values_list("bus_number", flat=True)))],
           "sel": {k: params.getlist(k) for k in ("grade", "section", "status", "bus_number")}, "bus": params["bus"],
           "history": Rollover.objects.select_related("source_term__year", "target_term__year", "created_by")[:20]}
    action = p.get("action", "")
    if action in ("preview", "run"):
        err = R.check(source, target, mode)
        if err:
            messages.error(request, err)
        elif action == "preview":
            ctx["pv"] = R.preview(request.user, source, target, mode, params)
        elif request.method == "POST":
            if p.get("confirm") != "1":
                messages.error(request, _("Tick the confirmation box first."))
                ctx["pv"] = R.preview(request.user, source, target, mode, params)
            elif not params.getlist("ids"):
                messages.error(request, _("Select at least one student."))
                ctx["pv"] = R.preview(request.user, source, target, mode, params)
            else:
                r = R.run(request.user, source, target, mode, start, params)
                messages.success(request, _("Rollover done: %(n)s students copied to %(t)s, %(s)s skipped.")
                                 % {"n": r.processed, "t": target, "s": r.skipped})
                return redirect("rollover_detail", pk=r.pk)
    return render(request, "students/rollover.html", ctx)


@login_required
def rollover_detail(request, pk):
    _allowed(request.user)
    r = get_object_or_404(Rollover.objects.select_related("source_term__year", "target_term__year", "created_by"), pk=pk)
    students = Student.objects.filter(pk__in=r.details.get("students", [])).select_related("grade", "section")
    from .models import StudentTermLink
    links = StudentTermLink.objects.filter(pk__in=r.details.get("links", [])).select_related("student__grade", "student__section")
    return render(request, "students/rollover_detail.html", {
        "r": r, "mode": R.MODES.get(r.mode), "students": students[:500], "links": links[:500],
        "skipped": r.details.get("skipped", [])[:500]})


@login_required
def rollover_undo(request, pk):
    _allowed(request.user)
    r = get_object_or_404(Rollover, pk=pk, undone_at__isnull=True)
    if request.method == "POST":
        removed, kept = R.undo(request.user, r)
        messages.success(request, _("Rollover undone: %(n)s removed.") % {"n": removed}
                         + (" " + _("%(k)s kept because receivables or other fees were already recorded on them.") % {"k": kept} if kept else ""))
    return redirect("rollover_detail", pk=pk)
