from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import render
from django.utils.translation import gettext as _

from core import scope
from core.excel import tables_response
from core.filters import Filters, ids
from core.models import AcademicYear, FeeCategory, GradeLevel, PaymentMethod
from finance.models import RevenueEntry
from . import services

KINDS = {"daily": "day", "monthly": "day", "yearly": "month"}


def _ctx(request, F, pc, **extra):
    """Choices + current selections for the shared report filter bar (reports/_filters.html)."""
    c = {"F": F, "pc": pc, "grades": GradeLevel.objects.all(), "years": AcademicYear.objects.all(),
         "sections": scope.sections_for(request.user), "d1": pc["d1"], "d2": pc["d2"],
         "rev_opts": FeeCategory.objects.exclude(kind=FeeCategory.Kind.EXPENSE), "sel_rev": ids(F.params, "revenue"),
         "methods": PaymentMethod.objects.all(), "sel_methods": ids(F.params, "method")}
    c.update(extra)
    return c


def _sec_label(F):
    if not F.sections:
        return ""
    return ", ".join(str(s) for s in scope.sections_for(F.user).filter(pk__in=F.sections))


@login_required
def summary_report(request, kind):
    if kind not in KINDS:
        raise Http404
    if not request.user.has_perm(f"reports.view_report_{kind}"):
        raise PermissionDenied
    if not request.user.has_perm("core.view_financial_results"):
        raise PermissionDenied
    F = Filters(request)
    pc = services.period_ctx(kind, F.params)
    d1, d2, value = pc["d1"], pc["d2"], pc["value"]
    group = "none" if kind == "daily" else KINDS[kind]
    allocs = services.report_allocations(F, pc, services.report_students(F, pc, terms=False), d1, d2)
    other = RevenueEntry.objects.filter(cashbox__in=scope.cashboxes_for(request.user))
    data = services.summary(d1, d2, "", "", group, allocs=allocs, other_revenues=other)
    if request.GET.get("export") == "xlsx":
        sheets = [(_("Summary"), [_("From"), _("To"), _("Section"), _("Receipts"), _("Student fees"), _("Other revenues")],
                                 [[d1, d2, _sec_label(F) or _("All"), data["count"], data["total"], data["other_total"]]]),
                  (_("By category"), [_("Category"), _("Amount")], [[str(c), a] for c, a in data["by_cat"]]),
                  (_("Other revenue sources"), [_("Source"), _("Amount")],
                         [[(r["source__name_en"] if request.LANGUAGE_CODE.startswith("en") else r["source__name"])
                           or r["source__name"], r["t"]] for r in data["other_by_source"]]),
                  (_("By payment method"), [_("Payment method"), _("Amount")], [[str(m), a] for m, a in data["by_method"]])]
        if data["series"]:
            sheets.append((_("Breakdown"), [_("Period"), _("Receipts"), _("Amount")],
                           [[v.strftime("%Y-%m") if kind == "yearly" else v, n, t] for v, t, n in data["series"]]))
        if kind != "yearly":
            sheets.append((_("Receipts"), [_("Date"), _("Receipt"), _("Student ID"), _("Student"), _("Section"), _("Grade level"), _("Payment method"), _("Amount")],
                           [[x.date, f"{x.receipt_book.book_number}/{x.receipt_no}", x.student.code, x.student.full_name, str(x.student.section),
                             str(x.student.grade), str(x.method), x.sel_total] for x in data["payments"]]))
        return tables_response(f"{kind}_report.xlsx", sheets)
    return render(request, "reports/summary.html", _ctx(request, F, pc, kind=kind, value=value, data=data, show_list=kind != "yearly",
                                                        sec_label=_sec_label(F)))


@login_required
@permission_required("reports.view_report_arrears", raise_exception=True)
def arrears_report(request):
    if not request.user.has_perm("core.view_financial_results"):
        raise PermissionDenied
    F = Filters(request)
    pc = services.period_ctx("yearly", F.params)
    rows, tot = services.arrears(students=services.report_students(F, pc))
    sel_age = F.params.getlist("age")
    if sel_age:
        rows = [r for r in rows if r.get("bucket") in sel_age]
    total = sum((r["balance"] for r in rows), services.ZERO)
    if request.GET.get("export") == "xlsx":
        return tables_response("arrears_report.xlsx", [(_("Arrears"),
            [_("Student ID"), _("Student"), _("Section"), _("Grade level"), _("Guardian phone"), _("Expected"), _("Paid"), _("Remaining"),
             _("Last receivable"), _("Days"), _("Ageing")],
            [[r["student"].code, r["student"].full_name, str(r["student"].section), str(r["student"].grade), r["student"].guardian_phone, r["expected"],
              r["paid"], r["balance"], r["last_payment"] or "", r["days"], r.get("bucket", "")] for r in rows]
            + [["", _("Total"), "", "", "", "", "", total, "", "", ""]]),
            (_("Ageing"), [_("Days"), _("Students"), _("Amount")], [[b["label"], b["count"], b["amount"]] for b in tot["buckets"]])])
    return render(request, "reports/arrears.html", _ctx(request, F, pc, rows=rows, total=total, tot=tot, sel_age=sel_age,
                                                        age_opts=[(b["label"], b["label"]) for b in tot["buckets"]], sec_label=_sec_label(F)))


@login_required
@permission_required("reports.view_report_grades", raise_exception=True)
def grade_summary_report(request):
    if not request.user.has_perm("core.view_financial_results"):
        raise PermissionDenied
    F = Filters(request)
    pc = services.period_ctx("yearly", F.params)
    studs = services.report_students(F, pc)
    by_section = request.GET.get("by") == "section" and not scope.access(request.user)["hide_section"]
    rows, tot = services.grade_summary(students=studs, by_section=by_section)
    allocs = services.report_allocations(F, pc, services.report_students(F, pc, terms=False), pc["d1"], pc["d2"])
    data = services.summary(pc["d1"], pc["d2"], "", "", "none", allocs=allocs)
    if request.GET.get("export") == "xlsx":
        head = ([_("Section")] if by_section else []) + [_("Grade level"), _("Students"), _("Bus"), _("Expected"), _("Discounts"), _("Collected"), _("Remaining"), _("Collection rate %")]
        body = [([str(r["section"])] if by_section else []) + [str(r["grade"]), r["students"], r["bus"], r["expected"], r["discount"], r["paid"], r["balance"], round(r["rate"], 1)] for r in rows]
        body.append(([""] if by_section else []) + [_("Total"), tot["students"], tot["bus"], tot["expected"], tot["discount"], tot["paid"], tot["balance"], round(tot["rate"], 1)])
        return tables_response("grade_summary.xlsx", [(_("Grade summary"), head, body)])
    return render(request, "reports/grades.html", _ctx(request, F, pc, rows=rows, tot=tot, data=data, by_section=by_section, sec_label=_sec_label(F)))


@login_required
@permission_required("reports.view_report_financial", raise_exception=True)
def financial_report(request, kind):
    if kind not in ("monthly", "yearly"):
        raise Http404
    if not request.user.has_perm("core.view_financial_results"):
        raise PermissionDenied
    F = Filters(request)
    pc = services.period_ctx(kind, F.params)
    d1, d2, value = pc["d1"], pc["d2"], pc["value"]
    allocs = services.report_allocations(F, pc, services.report_students(F, pc, terms=False), d1, d2)
    exps = services.report_expenses(F, d1, d2)
    other = RevenueEntry.objects.filter(cashbox__in=scope.cashboxes_for(request.user))
    data = services.financial(d1, d2, "day" if kind == "monthly" else "month", allocs=allocs, exps=exps,
                              other_revenues=other)
    rv = data["by_revenue"]
    if request.GET.get("export") == "xlsx":
        fmt = (lambda k: k) if kind == "monthly" else (lambda k: k.strftime("%Y-%m"))
        sheets = [
            (_("Summary"), [_("From"), _("To"), _("Section"), _("Total collected"), _("Total expenses"), _("Net result"), _("Receipts")],
             [[d1, d2, _sec_label(F) or _("All"), data["income"], data["expenses"], data["net"], data["receipts"]]]),
            (_("Revenue vs expenses"), [_("Revenue item"), _("Collected"), _("Linked expenses"), _("Net"), _("Margin %")],
             [[str(r["item"]), r["income"], r["expenses"], r["net"], round(r["margin"], 1) if r["margin"] is not None else ""] for r in rv["rows"]]
             + [[str(r["item"]), r["income"], r["expenses"], r["net"], round(r["margin"], 1)] for r in rv["other_rows"]]
             + [[_("Expenses not linked to a revenue item"), "", rv["unlinked"], -rv["unlinked"], ""],
                [_("Grand total"), rv["income"], rv["expenses"], rv["net"], round(rv["margin"], 1) if rv["margin"] is not None else ""]]),
            (_("Day") if kind == "monthly" else _("Month"), [_("Period"), _("Receipts"), _("Total collected"), _("Total expenses"), _("Net result")],
             [[fmt(r["key"]), r["receipts"], r["income"], r["expenses"], r["net"]] for r in data["rows"]]
             + [[_("Total"), data["receipts"], data["income"], data["expenses"], data["net"]]]),
            (_("Income by category"), [_("Category"), _("Amount")], [[str(c), a] for c, a in data["income_by_cat"]]),
            (_("Other revenues by source"), [_("Source"), _("Amount")], [[str(c), a] for c, a in data["other_income_by_source"]]),
            (_("Expenses by category"), [_("Category"), _("Amount")], [[str(c), a] for c, a in data["expense_by_cat"]])]
        if data["budget"]:
            sheets.append((_("Budget vs actual"), [_("Expense category"), _("Budget"), _("Actual"), _("Variance"), _("Used %")],
                           [[str(b["category"]), b["budget"], b["actual"], b["variance"], round(b["used"], 1)] for b in data["budget"]]))
        return tables_response(f"income_expenses_{kind}.xlsx", sheets)
    return render(request, "reports/financial.html", _ctx(request, F, pc, kind=kind, value=value, data=data, rv=rv,
                                                          sec_label=_sec_label(F), general=F.params.get("general") == "1"))
