import json
from collections import Counter, OrderedDict
from datetime import date
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import F as DF, Q
from django.db.models.functions import Length
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.utils.translation import gettext as _

from core import audit, locks, scope
from core.filters import Filters, ids as qids, strs
from core.models import AcademicTerm, AcademicYear, FeeCategory, FeeSchedule, GradeLevel, Section
from core.numbers import parse_decimal
from finance.services import student_balances, totals as bal_totals
from .forms import StudentForm
from .numbering import next_code
from .models import Student, BulkOperation


# ---- filters shared by the list, Excel export, print view, bulk selection and bulk statements -------------
def filtered_students(request, F=None):
    F = F or Filters(request)
    p = F.params
    qs = F.apply_students(Student.objects.select_related("grade", "term__year", "section"))
    if F.q:
        qs = qs.filter(Q(full_name__icontains=F.q) | Q(code__icontains=F.q) | Q(guardian_phone__icontains=F.q))
    statuses = strs(p, "status", set(Student.Status.values))
    if statuses:
        qs = qs.filter(status__in=statuses)
    bus = p.get("bus", "")
    if bus == "1":
        qs = qs.filter(bus_enabled=True)
    elif bus == "0":
        qs = qs.filter(bus_enabled=False)
    numbers = strs(p, "bus_number")
    if numbers:
        qs = qs.filter(bus_number__in=numbers)
    sort = p.get("sort", "")
    if sort.lstrip("-") in SORTS:
        desc = sort.startswith("-")
        qs = qs.order_by(*[e.desc() if desc else e.asc() for e in SORTS[sort.lstrip("-")]()], "id")
    else:
        sort = ""
    qs = qs.prefetch_related("term_links__term__year")
    return qs, {"statuses": statuses, "bus": bus, "numbers": numbers, "sort": sort}


def natural_key(code):
    import re
    return [(0, int(t), "") if t.isdigit() else (1, 0, t.lower()) for t in re.findall(r"\d+|\D+", code or "")]


# Students list sorting: ?sort=code | -code | name | -name. Numbers sort naturally (2 before 10, S9 before S10).
SORTS = {"code": lambda: [Length("code"), DF("code")], "name": lambda: [DF("full_name")]}


def filter_choices(request):
    return {"grades": GradeLevel.objects.all(), "terms": AcademicTerm.objects.select_related("year"),
            "sections": scope.sections_for(request.user), "statuses": Student.Status.choices,
            "bus_numbers": [(n, n) for n in sorted(set(Student.objects.for_user(request.user).exclude(bus_number="")
                                                    .values_list("bus_number", flat=True)))],
            "years": AcademicYear.objects.all()}


@login_required
@permission_required("students.view_student", raise_exception=True)
def student_list(request):
    F = Filters(request)
    qs, extra = filtered_students(request, F)
    counters = {"total": qs.values("code").distinct().count(), "ledgers": qs.count(),
                "withdrawn": qs.filter(status=Student.Status.WITHDRAWN).values("code").distinct().count(),
                "bus": qs.filter(status=Student.Status.ACTIVE, bus_enabled=True).count()}
    all_rows = student_balances(qs)
    if extra["sort"].lstrip("-") == "code":       # natural order: A2 before A10, 9 before 10
        all_rows.sort(key=lambda r: natural_key(r["student"].code), reverse=extra["sort"].startswith("-"))
    tot = bal_totals(all_rows)
    if request.GET.get("export") == "xlsx":
        from core.excel import tables_response
        hide = F.access
        head = [_("Student ID"), _("Full name"), _("Grade level")] + ([] if hide["hide_section"] else [_("Section")]) + \
               ([] if hide["hide_term"] else [_("Term")]) + [_("Status"), _("Bus number"), _("Tuition discount"), _("Net tuition"),
                                                             _("Bus discount"), _("Bus fee"), _("Extra charges"), _("Expected"), _("Paid"), _("Remaining")]
        body = []
        for r in all_rows:
            s = r["student"]
            body.append([s.code, s.full_name, str(s.grade)] + ([] if hide["hide_section"] else [str(s.section)]) +
                        ([] if hide["hide_term"] else [s.term.label if s.term else ""]) +
                        [s.get_status_display(), s.bus_number, r["tuition_discount"], r["tuition"], r["bus_discount"], r["bus"], r["extras"],
                         r["expected"], r["paid"], r["balance"]])
        n = len(head)
        body.append([_("Total")] + [""] * (n - 10) + [tot["tuition_discount"], tot["tuition"], tot["bus_discount"], tot["bus"], tot["extras"],
                                                     tot["expected"], tot["paid"], tot["balance"]])
        return tables_response("students.xlsx", [(_("Students"), head, body)])
    print_mode = request.GET.get("print") == "1"
    page = Paginator(all_rows, 100).get_page(request.GET.get("page")) if not print_mode else None
    ctx = {"rows": all_rows if print_mode else page.object_list, "page": page, "counters": counters, "tot": tot,
           "F": F, "x": extra, "qs_keep": F.querystring(), "print_mode": print_mode,
           "filtered": bool(request.GET.urlencode().replace("page=", "")),
           "can_bulk": request.user.has_perm("core.bulk_update_students") and request.user.has_perm("students.change_student"),
           "bulk_fields": BULK_FIELDS_UI, "last_op": BulkOperation.objects.filter(undone_at__isnull=True).first()}
    ctx.update(filter_choices(request))
    if ctx["can_bulk"]:
        ctx["charge_cats"] = FeeCategory.objects.filter(kind="fee", is_active=True, system_code="")
    return render(request, "students/list.html", ctx)


def scoped_student(request, pk):
    return get_object_or_404(Student.objects.for_user(request.user).select_related("grade", "section", "term__year")
                             .prefetch_related("term_links__term__year"), pk=pk)


@login_required
def student_form(request, pk=None):
    if not request.user.has_perm("students.change_student" if pk else "students.add_student"):
        raise PermissionDenied
    inst = scoped_student(request, pk) if pk else None
    suggested = "" if pk else next_code()
    form = StudentForm(request.POST or None, instance=inst, user=request.user,
                       initial={} if pk else {"term": AcademicTerm.current(), "academic_year": AcademicYear.current(),
<<<<<<< HEAD
                                              "enrollment_date": date.today(), "admission_date": date.today(), "code": suggested})
=======
                                              "enrollment_date": date.today(), "code": suggested})
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        saved = False
        for _attempt in range(5):           # two users saving at the same moment: take the next free number
            try:
                with transaction.atomic():
                    obj.save()
                saved = True
                break
            except IntegrityError:
                if not form.auto_code:
                    form.add_error("code", _("This student number is already used in this term."))
                    break
                obj.pk = None
                obj.code = next_code(exclude=[obj.code])
        if saved:
            if not pk:    # new student: go straight to the record so other fees can be added
                messages.success(request, _("Student saved with number %(code)s. You can now add other fees below.") % {"code": obj.code})
                return redirect("student_edit", pk=obj.pk)
            messages.success(request, _("Saved."))
            return redirect("student_list")
    sched = {f"{f.section_id}:{f.grade_id}": {"t": str(f.tuition), "b": str(f.bus_fee)} for f in FeeSchedule.objects.all()}
    grade_default = {str(g.pk): str(g.default_tuition) for g in GradeLevel.objects.all()}
<<<<<<< HEAD
    ctx = {"form": form, "editing": bool(pk), "student": inst, "fee_data": {"sched": sched, "grade": grade_default, "section": "",
                 "years": {str(y.pk): y.start_date.isoformat() for y in AcademicYear.objects.all()},
                 "cur_year": str(AcademicYear.current().pk) if AcademicYear.current() else ""},
=======
    ctx = {"form": form, "editing": bool(pk), "student": inst, "fee_data": {"sched": sched, "grade": grade_default, "section": ""},
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
           "req": form.required_names, "suggested": suggested,
           "bus_req": json.dumps([n for n in ("bus_number", "bus_start_date") if n in form.required_names]), "ledgers": inst.ledgers() if inst else []}
    if "section" not in form.fields and not inst:
        allowed = scope.sections_for(request.user, active_only=True)
        d = scope.access(request.user)["default_section"]
        s = (allowed.filter(pk=d).first() if d else None) or allowed.filter(is_default=True).first() or allowed.first()
        ctx["fee_data"]["section"] = str(s.pk) if s else ""
    if inst:
        from finance.forms import ChargeForm
        ctx.update(charge_form=ChargeForm(), charges=inst.charges.select_related("category").order_by("date", "id"),
                   charges_total=sum((c.amount for c in inst.charges.all()), Decimal("0")))
    return render(request, "students/form.html", ctx)


@login_required
@permission_required("students.delete_student", raise_exception=True)
def student_delete(request, pk):
    s = scoped_student(request, pk)
    if request.method == "POST":
        if s.payments.exists():
            messages.error(request, _("This student has receivables and cannot be deleted. Set the status to Withdrawn instead."))
            return redirect("student_edit", pk=pk)
        s.delete(); messages.success(request, _("Deleted."))
    return redirect("student_list")


def _back(request, name, pk):
    """Return to the page the form came from (only our own student pages are allowed)."""
    from django.urls import reverse
    nxt = request.POST.get("next", "")
    return nxt if nxt.startswith("/students/") and "//" not in nxt else reverse(name, args=[pk])


# ---- Statement & extra charges ---------------------------------------------
from finance.forms import ChargeForm
from finance.models import StudentCharge
from finance.services import statement


def _desc(r):
    """Statement line text for Excel: 'Discount — Bus' for discount lines, else the category."""
    d = str(r["desc"] or "")
    return f"{_('Discount')} — {d}" if r["kind"] == "discount" else d


def reminder_text(s, balance, school):
    """Ready-to-send WhatsApp / SMS text (no external API: the user copies it)."""
    from core.appearance import money
    return _("Dear %(g)s, the outstanding balance of %(s)s (%(c)s) is %(a)s %(cur)s. Thank you. %(school)s") % {
        "g": s.guardian_name, "s": s.full_name, "c": s.code, "a": money(balance), "cur": school.currency_symbol,
        "school": school.school_name}


@login_required
@permission_required("students.view_student", raise_exception=True)
def student_statement(request, pk):
    from core.models import SchoolSettings
    s = scoped_student(request, pk)
    rows, tot = statement(s)
    if request.GET.get("export") == "xlsx":
        from core.excel import tables_response
        return tables_response(f"statement_{s.code}.xlsx", [(f"{s.code} - {s.full_name}",
            [_("Date"), _("Description"), _("Reference"), _("Term"), _("Charges"), _("Discounts"), _("Receivables"), _("Balance")],
            [[r["date"], _desc(r), r["ref"], str(r["term"] or ""), r["charge"], r["discount"], r["payment"], r["balance"]] for r in rows]
            + [["", _("Total"), "", s.ledger_label, tot["charge"], tot["discount"], tot["payment"], tot["balance"]]])])
    siblings = (Student.objects.for_user(request.user).filter(guardian_phone=s.guardian_phone).exclude(pk=s.pk)
                .select_related("grade") if s.guardian_phone else Student.objects.none())
    sib_rows = student_balances(siblings.exclude(code=s.code))
    return render(request, "students/statement.html", {"ledgers": s.ledgers(),
        "s": s, "rows": rows, "tot": tot, "charge_form": ChargeForm(), "charges": s.charges.select_related("category"),
        "letter": request.GET.get("letter") == "1", "message": reminder_text(s, tot["balance"], SchoolSettings.load()),
        "siblings": sib_rows, "family_balance": tot["balance"] + sum((r["balance"] for r in sib_rows), Decimal("0"))})


@login_required
@permission_required("students.view_student", raise_exception=True)
def student_annual(request, pk):
    """Consolidated annual statement: every term ledger of this student number in the academic year + annual total."""
    from core.models import SchoolSettings
    from finance.services import annual_statement
    s = scoped_student(request, pk)
    years = list(AcademicYear.objects.all())
    y = AcademicYear.objects.filter(pk=request.GET.get("year") or 0).first() if (request.GET.get("year") or "").isdigit() else None
    y = y or (s.term.year if s.term_id else None) or s.academic_year or AcademicYear.current()
    data = annual_statement(s, y, Student.objects.for_user(request.user)) if y else {"ledgers": [], "tot": {}}
    if request.GET.get("export") == "xlsx":
        from core.excel import tables_response
        head = [_("Term ledger"), _("Date"), _("Description"), _("Reference"), _("Charges"), _("Discounts"), _("Receivables"), _("Balance")]
        body = []
        for l in data["ledgers"]:
            for r in l["rows"]:
                body.append([l["label"], r["date"], _desc(r), r["ref"], r["charge"], r["discount"], r["payment"], r["balance"]])
            body.append([l["label"], "", _("Ledger total"), "", l["tot"]["charge"], l["tot"]["discount"], l["tot"]["payment"], l["tot"]["balance"]])
        t = data["tot"]
        body.append(["", "", _("Annual total"), "", t.get("charge"), t.get("discount"), t.get("payment"), t.get("balance")])
        return tables_response(f"annual_statement_{s.code}.xlsx", [(f"{s.code} {y}", head, body)])
    return render(request, "students/annual_statement.html", {"s": s, "year": y, "years": years, "data": data,
                                                              "school": SchoolSettings.load()})


@login_required
@permission_required("students.view_student", raise_exception=True)
def bulk_statements(request):
    """Printable statements (or fees-due letters) for every filtered student; only students with a balance by default."""
    from core.models import SchoolSettings
    qs, _x = filtered_students(request)
<<<<<<< HEAD
    ids = [i for i in request.GET.getlist("ids") if i.isdigit()]
    if ids:
        qs = qs.filter(pk__in=ids)
    # a hand-picked student gets a statement even with no balance; a fees-due letter still needs one
    only_due = request.GET.get("all") != "1" and (not ids or request.GET.get("letter") == "1")
=======
    only_due = request.GET.get("all") != "1"
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    out = []
    for r in student_balances(qs[:1000]):
        if only_due and r["balance"] <= 0:
            continue
        rows, tot = statement(r["student"])
        out.append({"s": r["student"], "rows": rows, "tot": tot})
        if len(out) >= 300:
            break
    return render(request, "students/statements_bulk.html", {"items": out, "letter": request.GET.get("letter") == "1",
                                                             "school": SchoolSettings.load()})


@login_required
@permission_required("finance.add_studentcharge", raise_exception=True)
def charge_add(request, pk):
    s = scoped_student(request, pk)
    form = ChargeForm(request.POST)
    if request.method == "POST" and form.is_valid():
        err = locks.check(request.user, form.cleaned_data["date"])
        if err:
            messages.error(request, err)
        else:
            c = form.save(commit=False); c.student = s; c.save()
            messages.success(request, _("Charge added."))
    else:
        messages.error(request, _("Invalid charge."))
    return redirect(_back(request, "student_statement", pk))


@login_required
@permission_required("finance.delete_studentcharge", raise_exception=True)
def charge_delete(request, pk):
    c = get_object_or_404(StudentCharge.objects.for_user(request.user), pk=pk)
    if request.method == "POST":
        err = locks.check(request.user, c.date)
        if err:
            messages.error(request, err)
        else:
            c.delete(); messages.success(request, _("Deleted."))
    return redirect(_back(request, "student_statement", c.student_id))


@login_required
@permission_required("students.view_student", raise_exception=True)
def bus_review(request):
    from finance.services import bus_rows
    F = Filters(request)
    qs = F.apply_students(Student.objects.filter(status=Student.Status.ACTIVE, bus_enabled=True).select_related("grade", "term__year", "section"))
    numbers = strs(F.params, "bus_number")
    if numbers:
        qs = qs.filter(bus_number__in=numbers)
    rows = bus_rows(list(qs))
    Z = Decimal("0")

    def group(keyfn, labelfn):
        d = OrderedDict()
        for r in rows:
            k = keyfn(r)
            x = d.setdefault(k, {"label": labelfn(r), "count": 0, "fee": Z, "paid": Z, "remaining": Z, "late": 0, "key": k})
            x["count"] += 1; x["fee"] += r["fee"]; x["paid"] += r["paid"]; x["remaining"] += r["remaining"]
            x["late"] += 1 if r["remaining"] > 0 else 0
        return list(d.values())
    by_bus = sorted(group(lambda r: r["number"], lambda r: r["number"] or _("(no bus number)")), key=lambda x: x["label"])
    by_grade = group(lambda r: r["student"].grade_id, lambda r: str(r["student"].grade))
    overdue = sorted((r for r in rows if r["remaining"] > 0), key=lambda r: (-r["days"], -r["remaining"]))
    tot = {"count": len(rows), "fee": sum((r["fee"] for r in rows), Z), "paid": sum((r["paid"] for r in rows), Z),
           "remaining": sum((r["remaining"] for r in rows), Z), "late": len(overdue)}
    if request.GET.get("export") == "xlsx":
        from core.excel import tables_response
        H = [_("Count"), _("Bus fee"), _("Paid"), _("Remaining"), _("Students with balance")]
        return tables_response("bus_review.xlsx", [
            (_("By bus number"), [_("Bus number")] + H, [[x["label"], x["count"], x["fee"], x["paid"], x["remaining"], x["late"]] for x in by_bus]),
            (_("By grade level"), [_("Grade level")] + H, [[x["label"], x["count"], x["fee"], x["paid"], x["remaining"], x["late"]] for x in by_grade]),
            (_("Bus arrears"), [_("Student ID"), _("Full name"), _("Grade level"), _("Bus number"), _("Bus start date"), _("Days since start"), _("Bus fee"), _("Paid"), _("Remaining")],
             [[r["student"].code, r["student"].full_name, str(r["student"].grade), r["number"], r["start"], r["days"], r["fee"], r["paid"], r["remaining"]] for r in overdue])])
    ctx = {"by_bus": by_bus, "by_grade": by_grade, "overdue": overdue, "tot": tot, "F": F, "numbers": numbers, "qs": F.querystring()}
    ctx.update(filter_choices(request))
    return render(request, "students/bus_review.html", ctx)


# ---- Bulk update (+ undo) --------------------------------------------------------------------------------
# field -> (label, kind). kind: text | bool | money | date | fk:<Model> | choice
BULK_FIELDS = OrderedDict([
    ("grade", (_("Grade level"), "fk")), ("section", (_("Section"), "fk")), ("term", (_("Term"), "fk")),
    ("academic_year", (_("Academic year"), "fk")), ("status", (_("Status"), "choice")),
    ("bus_enabled", (_("Bus subscription"), "bool")), ("bus_number", (_("Bus number"), "text")),
    ("bus_fee", (_("Bus fee"), "money")), ("bus_start_date", (_("Bus start date"), "date")),
    ("base_tuition", (_("Base tuition fee"), "money")), ("discount", (_("Tuition discount"), "money")),
    ("bus_discount", (_("Bus discount"), "money")),
<<<<<<< HEAD
    ("enrollment_date", (_("Enrollment start date"), "date")), ("admission_date", (_("Admission date"), "date")),
=======
    ("enrollment_date", (_("Enrollment start date"), "date")),
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
])
BULK_FIELDS_UI = [(k, v[0], v[1]) for k, v in BULK_FIELDS.items()]
DEPENDENT = {"bus_enabled": ["bus_start_date", "bus_number"]}     # Student.save() changes these with the switch
UNDO_FIELDS = lambda f: [f] + DEPENDENT.get(f, [])


def _fk_choices(user, field):
    return {"grade": GradeLevel.objects.all(), "section": scope.sections_for(user, active_only=True),
            "term": AcademicTerm.objects.select_related("year"), "academic_year": AcademicYear.objects.all()}[field]


def _parse_value(user, field, raw):
    """-> (python value, display text) or raises ValueError."""
    kind = BULK_FIELDS[field][1]
    raw = (raw or "").strip()
    if kind == "fk":
        obj = _fk_choices(user, field).filter(pk=int(raw) if raw.isdigit() else 0).first()
        if not obj:
            raise ValueError(_("Choose a value."))
        return obj, str(obj)
    if kind == "choice":
        if raw not in Student.Status.values:
            raise ValueError(_("Choose a value."))
        return raw, str(Student.Status(raw).label)
    if kind == "bool":
        return raw == "1", _("Yes") if raw == "1" else _("No")
    if kind == "money":
        try:
            v = parse_decimal(raw)
        except InvalidOperation:
            v = None
        if v is None or v < 0:
            raise ValueError(_("Invalid amount."))
        return v, str(v)
    if kind == "date":
        try:
            v = date.fromisoformat(raw)
        except ValueError:
            raise ValueError(_("Choose a valid date."))
        return v, str(v)
    return raw[:20], raw[:20]


def _display(student, field):
    v = getattr(student, field)
    if field == "status":
        return student.get_status_display()
    if isinstance(v, bool):
        return _("Yes") if v else _("No")
    return "—" if v in (None, "") else str(v)


def _check_one(student, field, value):
    """Apply in memory and validate like the student form. -> error text or None."""
    setattr(student, field, value)
    if field == "term" and value and student.academic_year_id and value.year_id != student.academic_year_id:
        return _("The term does not belong to the student's academic year.")
    if field == "term" and value:
        from .forms import code_taken
        if code_taken(student.code, value, student):
            return _("This student number is already used in this term.")
    if field == "bus_enabled" and value and not student.bus_start_date:
<<<<<<< HEAD
        student.bus_start_date = student.fees_date
=======
        student.bus_start_date = student.enrollment_date
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
    try:
        student.clean()
    except ValidationError as e:
        return "; ".join(m for msgs in e.message_dict.values() for m in msgs)
    return None


def _bulk_targets(request):
    """Selected rows, or every row of the current filter when 'all filtered' is ticked - always inside the user's scope."""
    from django.http import QueryDict
    if request.POST.get("scope") == "all":
        fake = type("R", (), {})()
        fake.user, fake.GET = request.user, QueryDict(request.POST.get("filters", ""))
        qs, _x = filtered_students(fake)
    else:
        qs = Student.objects.for_user(request.user).filter(pk__in=qids(request.POST, "ids"))
    return qs.select_related("grade", "section", "term__year", "academic_year")


def _bulk_allowed(user):
    if not (user.has_perm("core.bulk_update_students") and user.has_perm("students.change_student")):
        raise PermissionDenied


@login_required
def bulk_preview(request):
    _bulk_allowed(request.user)
    if request.method != "POST":
        return redirect("student_list")
    field = request.POST.get("field", "")
    students = list(_bulk_targets(request))
    if not students:
        messages.error(request, _("Select at least one student."))
        return redirect("student_list")
    if field == "add_charge":
        if not request.user.has_perm("finance.add_studentcharge"):
            raise PermissionDenied
        cat = FeeCategory.objects.filter(kind="fee", is_active=True, system_code="", pk=request.POST.get("category") or 0).first()
        try:
            amt = parse_decimal(request.POST.get("amount"))
            d = date.fromisoformat(request.POST.get("date") or "")
        except (InvalidOperation, ValueError):
            amt, d = None, None
        if not cat or not amt or amt <= 0 or not d:
            messages.error(request, _("Choose a fee item, an amount above zero and a date."))
            return redirect(request.POST.get("back") or "student_list")
        err = locks.check(request.user, d)
        if err:
            messages.error(request, err); return redirect("student_list")
        request.session["bulk"] = {"field": field, "ids": [s.pk for s in students], "category": cat.pk, "amount": str(amt),
                                   "date": d.isoformat(), "description": request.POST.get("description", "")[:255]}
        return render(request, "students/bulk_preview.html", {"field": field, "count": len(students), "cat": cat, "amount": amt,
                                                              "date": d, "students": students[:50], "errors": []})
    if field not in BULK_FIELDS:
        messages.error(request, _("Choose the field to change."))
        return redirect("student_list")
    try:
        value, shown = _parse_value(request.user, field, request.POST.get("value"))
    except ValueError as e:
        messages.error(request, str(e))
        return redirect("student_list")
    changes, errors, ok_ids = Counter(), [], []
    for s in students:
        old = _display(s, field)
        err = _check_one(s, field, value)
        if err:
            errors.append((s, err))
        elif old != _display(s, field):
            changes[(old, _display(s, field))] += 1
            ok_ids.append(s.pk)
    request.session["bulk"] = {"field": field, "ids": ok_ids, "value": request.POST.get("value", "")}
    return render(request, "students/bulk_preview.html", {
        "field": field, "label": BULK_FIELDS[field][0], "shown": shown, "count": len(ok_ids), "selected": len(students),
        "changes": sorted(changes.items(), key=lambda kv: -kv[1]), "errors": errors[:100], "n_errors": len(errors),
        "unchanged": len(students) - len(ok_ids) - len(errors)})


@login_required
def bulk_apply(request):
    _bulk_allowed(request.user)
    data = request.session.pop("bulk", None)
    if request.method != "POST" or not data:
        messages.error(request, _("Nothing to apply. Start again from the Students screen."))
        return redirect("student_list")
    field = data["field"]
    students = list(Student.objects.for_user(request.user).filter(pk__in=data["ids"]))
    with transaction.atomic():
        if field == "add_charge":
            if not request.user.has_perm("finance.add_studentcharge"):
                raise PermissionDenied
            cat = get_object_or_404(FeeCategory, pk=data["category"])
            created = [StudentCharge.objects.create(student=s, category=cat, amount=Decimal(data["amount"]),
                                                    date=date.fromisoformat(data["date"]), description=data["description"])
                       for s in students]
            op = BulkOperation.objects.create(user=request.user, field=field, count=len(created),
                                              value_repr=f"{cat} {data['amount']}", changes={"charge_ids": [c.pk for c in created]})
        else:
            value, shown = _parse_value(request.user, field, data["value"])
            old, applied = {}, 0
            for s in students:
                snap = {f: _jsonable(getattr(s, f + "_id" if BULK_FIELDS.get(f, ("", ""))[1] == "fk" else f)) for f in UNDO_FIELDS(field)}
                if _check_one(s, field, value):
                    continue
                s.save()
                old[str(s.pk)] = snap
                applied += 1
            op = BulkOperation.objects.create(user=request.user, field=field, count=applied, value_repr=shown,
                                              changes={"old": old, "new": data["value"]})
        audit.log("bulk_update", op, {"field": field, "count": op.count, "value": op.value_repr}, model="students.BulkOperation")
    messages.success(request, _("%(n)s students updated. You can undo this operation from the Students screen.") % {"n": op.count})
    return redirect("student_list")


def _jsonable(v):
    if isinstance(v, (date, Decimal)):
        return str(v)
    return v


@login_required
def bulk_undo(request, pk):
    _bulk_allowed(request.user)
    op = get_object_or_404(BulkOperation, pk=pk, undone_at__isnull=True)
    if request.method != "POST":
        return redirect("student_list")
    if BulkOperation.objects.filter(undone_at__isnull=True, created_at__gt=op.created_at).exists():
        messages.error(request, _("Only the last bulk operation can be undone."))
        return redirect("student_list")
    restored, skipped = 0, 0
    with transaction.atomic():
        if op.field == "add_charge":
            qs = StudentCharge.objects.for_user(request.user).filter(pk__in=op.changes.get("charge_ids", []))
            restored = qs.count(); qs.delete()
            skipped = len(op.changes.get("charge_ids", [])) - restored
        else:
            olds = op.changes.get("old", {})
            for s in Student.objects.for_user(request.user).filter(pk__in=[int(k) for k in olds]):
                snap = olds[str(s.pk)]
                for f, v in snap.items():
                    kind = BULK_FIELDS.get(f, ("", "text"))[1]
                    attr = f + "_id" if kind == "fk" else f
                    if kind == "money" and v is not None:
                        v = Decimal(v)
                    elif kind == "date" or f in ("bus_start_date",):
                        v = date.fromisoformat(v) if v else None
                    setattr(s, attr, v)
                s.save()
                restored += 1
            skipped = len(olds) - restored
        op.undone_at, op.undone_by = timezone.now(), request.user
        op.save()
        audit.log("bulk_undo", op, {"field": op.field, "restored": restored}, model="students.BulkOperation")
    messages.success(request, _("Bulk operation undone: %(n)s students restored.") % {"n": restored}
                     + (" " + _("%(s)s outside your sections were left unchanged.") % {"s": skipped} if skipped else ""))
    return redirect("student_list")
